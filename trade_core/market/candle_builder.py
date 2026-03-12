from __future__ import annotations

from dataclasses import dataclass
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Any


@dataclass
class Candle:
    """Represents an OHLCV candle for a timeframe period.

    Attributes:
        open: opening price
        high: highest price during period
        low: lowest price during period
        close: closing price
        volume: accumulated volume
        timestamp: period start (UTC-aware or naive treated as UTC)
    """

    open: float
    high: float
    low: float
    close: float
    volume: float
    timestamp: datetime


logger = logging.getLogger(__name__)


class CandleBuilder:
    """Aggregates incoming ticks into OHLCV candles.

    Usage:
        builder = CandleBuilder(timedelta(minutes=1))
        maybe_candle = builder.receive_tick(tick)
        if maybe_candle is not None:
            # candle closed
    """

    def __init__(self, timeframe: timedelta | None = None, *, timeframe_seconds: int | None = None, force_close_after_ticks: int | None = None) -> None:
        # allow construction by timedelta or by seconds for convenience in demos/tests
        if timeframe_seconds is not None:
            if timeframe_seconds <= 0:
                raise ValueError("timeframe_seconds must be positive")
            from datetime import timedelta as _td

            self.timeframe = _td(seconds=int(timeframe_seconds))
        elif timeframe is not None:
            if timeframe.total_seconds() <= 0:
                raise ValueError("timeframe must be positive")
            self.timeframe = timeframe
        else:
            raise ValueError("Either timeframe or timeframe_seconds must be provided")
        # per-symbol current state
        self._current: Dict[str, Dict[str, Any]] = {}
        # option to force-close a candle after N ticks (useful for replay)
        self.force_close_after_ticks = int(force_close_after_ticks) if force_close_after_ticks is not None else None
        # global tick counter for the builder (useful when timestamps don't advance)
        self.tick_count = 0

    def _to_utc(self, dt: datetime) -> datetime:
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    def _period_start(self, dt: datetime) -> datetime:
        """Return the period start (UTC) for a given datetime aligned to timeframe."""
        dt_utc = self._to_utc(dt)
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        seconds = int((dt_utc - epoch).total_seconds())
        period_seconds = int(self.timeframe.total_seconds())
        start_seconds = (seconds // period_seconds) * period_seconds
        return epoch + timedelta(seconds=start_seconds)

    def receive_tick(self, tick: Dict[str, Any]) -> Optional[Candle]:
        """Process a single tick and return a completed Candle when the timeframe closes.

        Tick format example:
            {"symbol":"BTCUSDT", "price":50000.0, "volume":0.1, "timestamp": datetime}

        Returns:
            Candle when a previous period completes, otherwise None.
        """
        symbol = tick.get("symbol")
        price = float(tick.get("price", 0.0))
        volume = float(tick.get("volume", 0.0))

        # coerce timestamp to datetime
        ts_raw = tick.get("timestamp")
        if isinstance(ts_raw, datetime):
            ts = ts_raw
        else:
            try:
                if isinstance(ts_raw, (int, float)):
                    ts = datetime.fromtimestamp(float(ts_raw), tz=timezone.utc)
                else:
                    ts = datetime.fromisoformat(str(ts_raw))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
            except Exception:
                ts = datetime.now(timezone.utc)

        # diagnostics: timestamp and elapsed seconds into period
        try:
            period_start = self._period_start(ts)
            elapsed = (self._to_utc(ts) - self._to_utc(period_start)).total_seconds()
            logger.debug("Tick ts: %s (type=%s)", ts, type(ts))
            logger.debug("Candle diagnostics for %s: period_start=%s timeframe_s=%s elapsed_s=%s", symbol, period_start, int(self.timeframe.total_seconds()), elapsed)
        except Exception:
            logger.exception("Failed to compute candle diagnostics")
        # increment global tick counter for each received tick
        try:
            self.tick_count = int(getattr(self, "tick_count", 0)) + 1
        except Exception:
            self.tick_count = getattr(self, "tick_count", 0) + 1

        state = self._current.get(symbol)

        # Temporary stdout diagnostics for first ~20 ticks to ensure
        # candle timing info is always visible during debugging (non-verbose)
        try:
            _dbg_cnt = getattr(self, "_debug_tick_count", 0)
            if _dbg_cnt < 20:
                # determine whether this tick will close the current candle
                if state is None:
                    should_close = False
                    current_start_display = None
                else:
                    current_start = state.get("period_start")
                    current_start_display = current_start
                    if period_start > current_start:
                        should_close = True
                    elif period_start == current_start:
                        if self.force_close_after_ticks is not None:
                            ticks_after = state.get("tick_count", 0) + 1
                            should_close = ticks_after >= self.force_close_after_ticks
                        else:
                            should_close = False
                    else:
                        should_close = False

                print(
                    "[CANDLE DEBUG]",
                    "tick_ts=", ts,
                    "candle_start=", current_start_display,
                    "elapsed=", elapsed,
                    "close=", should_close,
                )
                self._debug_tick_count = _dbg_cnt + 1
        except Exception:
            # never raise from debug printing
            pass
        if state is None:
            # start a new candle for this symbol
            self._current[symbol] = {
                "period_start": period_start,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": volume,
                "tick_count": 1,
            }
            logger.debug("Candle opened for %s at %s (period_start=%s)", symbol, price, period_start)
            return None

        current_start: datetime = state["period_start"]
        if period_start == current_start:
            # update current candle
            state["high"] = max(state["high"], price)
            state["low"] = min(state["low"], price)
            state["close"] = price
            state["volume"] += volume
            state["tick_count"] = state.get("tick_count", 0) + 1

            logger.debug("Candle updated for %s: close=%s high=%s low=%s vol=%s ticks=%s", symbol, state["close"], state["high"], state["low"], state["volume"], state["tick_count"])

            # forced close based on tick count (useful when replay timestamps don't advance)
            forced_by_state = self.force_close_after_ticks is not None and state.get("tick_count", 0) >= self.force_close_after_ticks
            forced_by_global = self.force_close_after_ticks is not None and getattr(self, "tick_count", 0) >= self.force_close_after_ticks
            if forced_by_state or forced_by_global:
                logger.debug("Force-closing candle for %s after %d ticks", symbol, state["tick_count"])
                closed = Candle(
                    open=state["open"],
                    high=state["high"],
                    low=state["low"],
                    close=state["close"],
                    volume=state["volume"],
                    timestamp=current_start,
                )
                try:
                    setattr(closed, "symbol", symbol)
                except Exception:
                    pass
                # advance period by one timeframe for new candle
                new_start = current_start + self.timeframe
                self._current[symbol] = {
                    "period_start": new_start,
                    "open": price,
                    "high": price,
                    "low": price,
                    "close": price,
                    "volume": volume,
                    "tick_count": 1,
                }
                logger.debug("Candle opened for %s at forced new period %s", symbol, new_start)
                logger.debug("Candle closed for %s period_start=%s tick_count=%d", symbol, current_start, state["tick_count"])
                # reset global tick counter after forcing a close
                try:
                    self.tick_count = 0
                except Exception:
                    pass
                return closed

            return None

        if period_start > current_start:
            # close previous candle and start a new one with this tick
            closed = Candle(
                open=state["open"],
                high=state["high"],
                low=state["low"],
                close=state["close"],
                volume=state["volume"],
                timestamp=current_start,
            )
            try:
                setattr(closed, "symbol", symbol)
            except Exception:
                pass

            logger.debug("Candle closed for %s period_start=%s tick_count=%d", symbol, current_start, state.get("tick_count", 0))

            # start new current candle
            self._current[symbol] = {
                "period_start": period_start,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": volume,
                "tick_count": 1,
            }
            logger.debug("Candle opened for %s at %s (new period_start=%s)", symbol, price, period_start)
            # reset global tick counter when a new period starts
            try:
                self.tick_count = 0
            except Exception:
                pass
            return closed

        # older tick than current period -> ignore
        return None
