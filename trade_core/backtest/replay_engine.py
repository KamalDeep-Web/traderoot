"""Historical replay / backtesting engine for TradeRoot.

Replays CSV market data by publishing `TICK_EVENT` to the EventBus.
Supports real-time, accelerated, and step modes.
"""
from __future__ import annotations

import csv
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from trade_core.core.event_bus import get_event_bus, TICK_EVENT, SIGNAL_EVENT, ORDER_EVENT, FILL_EVENT

logger = logging.getLogger(__name__)


class ReplayEngine:
    """Replay historical ticks from CSV through the EventBus.

    Modes:
        - "real_time": sleep according to timestamps
        - "accelerated": sleep scaled by `speed` (>1 faster)
        - "step": wait for explicit `step()` calls to advance

    API:
        run(csv_file) -> starts playback in background thread
        step() -> advance one record when in step mode
        stop() -> stop playback
    """

    def __init__(
        self,
        event_bus=None,
        mode: str = "real_time",
        speed: float = 1.0,
        portfolio: Optional[Any] = None,
        ledger: Optional[Any] = None,
        debug: bool = False,
        max_ticks: Optional[int] = None,
    ) -> None:
        self.bus = event_bus or get_event_bus()
        if mode not in ("real_time", "accelerated", "step"):
            raise ValueError("mode must be one of 'real_time','accelerated','step'")
        self.mode = mode
        self.speed = float(speed) if speed > 0 else 1.0
        self.portfolio = portfolio
        # optional TradeLedger for research/equity tracking
        self.ledger = ledger

        self._records: List[Dict[str, Any]] = []
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._step_event = threading.Event()
        self._lock = threading.Lock()

        # counters
        self._counters = {"ticks": 0, "signals": 0, "orders": 0, "fills": 0}
        # debug control
        self.debug = bool(debug)
        self._max_ticks = int(max_ticks) if max_ticks is not None else None

        # subscribe to events to update counters
        try:
            self.bus.subscribe(SIGNAL_EVENT, self._on_signal)
            self.bus.subscribe(ORDER_EVENT, self._on_order)
            self.bus.subscribe(FILL_EVENT, self._on_fill)
        except Exception:
            logger.exception("Failed to subscribe to event bus events")

    # --- CSV loading ---
    def _parse_timestamp(self, raw: str) -> datetime:
        """Parse timestamp from CSV value into a timezone-aware datetime (UTC).

        Accepts integer epoch (seconds or milliseconds) or ISO8601 strings.
        """
        if raw is None:
            return datetime.now(timezone.utc)
        raw = str(raw).strip()
        # try integer
        try:
            iv = int(raw)
            # heuristic: > 1e12 assume milliseconds
            if iv > 1_000_000_000_000:
                return datetime.fromtimestamp(iv / 1000.0, tz=timezone.utc)
            if iv > 1_000_000_000:
                return datetime.fromtimestamp(iv / 1000.0, tz=timezone.utc)
            return datetime.fromtimestamp(iv, tz=timezone.utc)
        except Exception:
            pass

        # try float
        try:
            fv = float(raw)
            if fv > 1e12:
                return datetime.fromtimestamp(fv / 1000.0, tz=timezone.utc)
            if fv > 1e9:
                return datetime.fromtimestamp(fv / 1000.0, tz=timezone.utc)
            return datetime.fromtimestamp(fv, tz=timezone.utc)
        except Exception:
            pass

        # try ISO format
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
            return dt
        except Exception:
            pass

        # fallback: now
        return datetime.now(timezone.utc)

    def load_csv(self, csv_file: str) -> None:
        """Load CSV file into memory. CSV must have columns: timestamp,symbol,price,volume"""
        recs: List[Dict[str, Any]] = []
        with open(csv_file, "r", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                ts = self._parse_timestamp(row.get("timestamp") or row.get("time") or row.get("datetime"))
                symbol = row.get("symbol") or row.get("instrument") or ""
                try:
                    price = float(row.get("price") or row.get("ltp") or 0.0)
                except Exception:
                    price = 0.0
                try:
                    volume = float(row.get("volume") or row.get("qty") or 0.0)
                except Exception:
                    volume = 0.0

                recs.append({"timestamp": ts, "symbol": symbol, "price": price, "volume": volume, "raw": row})

        # sort by timestamp
        recs.sort(key=lambda r: r["timestamp"])
        with self._lock:
            self._records = recs
        logger.info("Loaded %d records from %s", len(recs), csv_file)
        # debug stdout for immediate verification when debugging replay
        try:
            if getattr(self, "debug", False):
                print("[REPLAY DEBUG] records_loaded =", len(recs), flush=True)
                logger.info("[REPLAY DEBUG] records_loaded = %d", len(recs))
                if len(recs) > 0:
                    # show a compact first record (avoid huge raw payload)
                    fr = recs[0].copy()
                    if "raw" in fr:
                        fr["raw"] = {k: fr["raw"].get(k) for k in list(fr["raw"].keys())[:4]} if isinstance(fr["raw"], dict) else fr["raw"]
                    print("[REPLAY DEBUG] first_record =", fr, flush=True)
                    logger.info("[REPLAY DEBUG] first_record = %s", fr)
        except Exception:
            pass

    # --- event handlers ---
    def _on_signal(self, data: Any) -> None:
        with self._lock:
            self._counters["signals"] += 1

    def _on_order(self, data: Any) -> None:
        with self._lock:
            self._counters["orders"] += 1

    def _on_fill(self, data: Any) -> None:
        with self._lock:
            self._counters["fills"] += 1

    # --- playback control ---
    def run(self, csv_file: str, background: bool = True) -> None:
        """Load `csv_file` and start playback. If `background` is False, run in current thread."""
        self.load_csv(csv_file)
        self._stop_event.clear()
        if background:
            t = threading.Thread(target=self._playback_loop, daemon=True)
            t.start()
            self._thread = t
        else:
            self._playback_loop()

    def stop(self) -> None:
        self._stop_event.set()
        # wake step if waiting
        self._step_event.set()

    def step(self) -> None:
        """Advance one record when in step mode."""
        self._step_event.set()

    def _playback_loop(self) -> None:
        recs = []
        with self._lock:
            recs = list(self._records)

        if not recs:
            logger.warning("No records to replay")
            return

        prev_ts: Optional[datetime] = None
        for r in recs:
            if self._stop_event.is_set():
                break

            ts = r["timestamp"]
            if prev_ts is not None and self.mode in ("real_time", "accelerated"):
                delta = (ts - prev_ts).total_seconds()
                sleep_for = max(0.0, delta / (self.speed if self.mode == "accelerated" else 1.0))
                if sleep_for > 0:
                    # allow early exit while sleeping
                    end = time.time() + sleep_for
                    while time.time() < end:
                        if self._stop_event.is_set():
                            break
                        time.sleep(min(0.1, end - time.time()))

            # In step mode, wait for step() if needed
            if self.mode == "step":
                # If a max_ticks cap is provided in debug mode, allow auto-stepping
                # so short debug runs do not block indefinitely. Otherwise, wait
                # for an explicit `step()` call.
                try:
                    auto_step = (self.debug and self._max_ticks is not None)
                except Exception:
                    auto_step = False

                if not auto_step:
                    # clear event then wait for external step()
                    self._step_event.clear()
                    self._step_event.wait()
                    if self._stop_event.is_set():
                        break

            # publish tick event
            tick = {"symbol": r["symbol"], "price": r["price"], "volume": r["volume"], "timestamp": r["timestamp"], "raw": r.get("raw")}
            # debug: print tick before publishing (limit to first ~20)
            if self.debug:
                try:
                    _cnt = getattr(self, "_debug_tick_count", 0)
                    if _cnt < 20:
                        recsh = {"symbol": r["symbol"], "price": r["price"], "timestamp": r["timestamp"]}
                        print("[REPLAY DEBUG] publishing tick:", recsh, flush=True)
                        logger.info("[REPLAY DEBUG] publishing tick: %s", recsh)
                        self._debug_tick_count = _cnt + 1
                except Exception:
                    pass
            try:
                self.bus.publish(TICK_EVENT, tick)
            except Exception:
                logger.exception("Failed to publish TICK_EVENT for %s", r)

            # update attached ledger (if any) with latest market price
            try:
                if getattr(self, "ledger", None) is not None:
                    # supply a simple market_prices mapping for the single tick
                    try:
                        self.ledger.update_equity(timestamp=ts, market_prices={r["symbol"]: r["price"]})
                    except Exception:
                        # ledger errors must not break replay
                        logger.exception("Ledger update_equity failed for %s", r.get("symbol"))
            except Exception:
                # defensive: ignore all ledger-related exceptions
                pass

            # debug publish
            logger.debug("Published tick: %s", tick)

            with self._lock:
                self._counters["ticks"] += 1

            # enforce max ticks cap when debugging
            if self._max_ticks is not None and self._counters["ticks"] >= self._max_ticks:
                if self.debug:
                    print(f"Reached max_ticks={self._max_ticks}, stopping replay")
                break

            # if running in step mode, wait for user input when debug is enabled
            # Skip the interactive prompt when a max_ticks cap is provided so
            # short debug runs can execute automatically.
            if self.mode == "step" and self.debug and not self._max_ticks:
                try:
                    inp = input("Press Enter to advance tick, or 'q' then Enter to quit: ")
                    if inp.strip().lower() == "q":
                        break
                except Exception:
                    # non-interactive environment -> continue
                    pass

            prev_ts = ts

            # log progress
            if self._counters["ticks"] % 1000 == 0:
                self._log_metrics()

        # final log
        self._log_metrics()

    def _log_metrics(self) -> None:
        with self._lock:
            ticks = self._counters["ticks"]
            signals = self._counters["signals"]
            orders = self._counters["orders"]
            fills = self._counters["fills"]

        pv = None
        try:
            if self.portfolio is not None and hasattr(self.portfolio, "portfolio_snapshot"):
                snap = self.portfolio.portfolio_snapshot()
                pv = snap.get("cash")
        except Exception:
            logger.exception("Failed to read portfolio value")

        logger.info("REPLAY METRICS ticks=%d signals=%d orders=%d fills=%d portfolio_cash=%s", ticks, signals, orders, fills, pv)

    def replay_events(self, event_store=None) -> None:
        """Replay events from an EventStore by publishing them to the engine EventBus."""
        try:
            if event_store is None:
                try:
                    from traderoot.events.event_store import get_event_store

                    event_store = get_event_store()
                except Exception:
                    logger.warning("EventStore not available for replay")
                    return

            for ev in event_store.replay():
                try:
                    # publish dataclass or dict-like events back to the bus
                    self.bus.publish(ev)
                except Exception:
                    logger.exception("Failed to publish replayed event %s", getattr(ev, "_trace_id", None))
        except Exception:
            logger.exception("replay_events failed")
