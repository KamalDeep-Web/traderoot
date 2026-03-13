from __future__ import annotations

from typing import Any, Dict
from datetime import datetime
import threading

from traderoot.events.events import TradeSuggestionEvent, MarketDataEvent, MissedTradeEvent


class SuggestionMonitor:
    """Tracks outstanding TradeSuggestionEvent objects and marks missed trades.

    Simple monitor: stores suggestions and invalidates them when market
    conditions move away from the intended entry before a manual execution.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # key -> suggestion meta
        self._suggestions: Dict[str, Dict[str, Any]] = {}
        self._counter = 0

    def register(self, event_bus: Any) -> None:
        self._bus = event_bus

        def _on_suggestion(ev: TradeSuggestionEvent) -> None:
            try:
                # use suggestion_id if present, else fallback to generated key
                sid = getattr(ev, "suggestion_id", None) or f"sug-{int(self._counter)}-{ev.symbol}-{int(datetime.utcnow().timestamp())}"
                self._counter += 1
                meta = {"suggestion_id": sid, "suggestion": ev, "created": datetime.utcnow(), "seen_ticks": 0}
                with self._lock:
                    self._suggestions[sid] = meta
            except Exception:
                pass

        def _on_market(ev: MarketDataEvent) -> None:
            try:
                price = float(ev.price)
                now = datetime.utcnow()
                to_remove = []
                with self._lock:
                    for k, meta in list(self._suggestions.items()):
                        sug: TradeSuggestionEvent = meta.get("suggestion")
                        if sug is None:
                            to_remove.append(k)
                            continue
                        # expired by valid_until
                        vu = getattr(sug, "valid_until", None)
                        if vu is not None:
                            try:
                                if now > vu:
                                    # mark missed and update suggestion state
                                    try:
                                        setattr(sug, "suggestion_state", "MISSED")
                                    except Exception:
                                        pass
                                    evt = MissedTradeEvent(symbol=sug.symbol, entry_price=sug.entry_price, reason="expired", strategy_name=sug.strategy_name, suggestion_id=getattr(sug, "suggestion_id", None), suggestion_state="MISSED")
                                    try:
                                        self._bus.publish(evt)
                                        # also publish updated suggestion for logging/UI
                                        self._bus.publish(sug)
                                    except Exception:
                                        pass
                                    to_remove.append(k)
                                    continue
                            except Exception:
                                pass
                        # simple price-based invalidation: price moves away > buffer
                        try:
                            entry = float(sug.entry_price)
                            stop = getattr(sug, "stop_loss", None)
                            # buffer: use ATR proxy if available else 0.5% of entry
                            src = getattr(sug, "_source_order", {}) or {}
                            atr = float(src.get("atr") or src.get("volatility_proxy") or 0.0)
                            if not atr or atr <= 0:
                                buffer = max(0.0001, entry * 0.005)
                            else:
                                buffer = max(0.0001, atr * 0.5)
                            side = (sug.side or "BUY").upper()
                            if side == "BUY":
                                # if market price reaches entry -> TRIGGERED
                                if price >= entry:
                                    try:
                                        setattr(sug, "suggestion_state", "TRIGGERED")
                                    except Exception:
                                        pass
                                    try:
                                        self._bus.publish(sug)
                                    except Exception:
                                        pass
                                    to_remove.append(k)
                                    continue
                                # if market price drops below entry - (buffer * 2) before entry triggered -> missed
                                if price < (entry - (buffer * 2)):
                                    try:
                                        setattr(sug, "suggestion_state", "MISSED")
                                    except Exception:
                                        pass
                                    evt = MissedTradeEvent(symbol=sug.symbol, entry_price=sug.entry_price, reason="price_moved_away", strategy_name=sug.strategy_name, suggestion_id=getattr(sug, "suggestion_id", None), suggestion_state="MISSED")
                                    try:
                                        self._bus.publish(evt)
                                    except Exception:
                                        pass
                                    to_remove.append(k)
                                    continue
                            else:
                                # SELL side: triggered when price <= entry
                                if price <= entry:
                                    try:
                                        setattr(sug, "suggestion_state", "TRIGGERED")
                                    except Exception:
                                        pass
                                    try:
                                        self._bus.publish(sug)
                                    except Exception:
                                        pass
                                    to_remove.append(k)
                                    continue
                                if price > (entry + (buffer * 2)):
                                    try:
                                        setattr(sug, "suggestion_state", "MISSED")
                                    except Exception:
                                        pass
                                    evt = MissedTradeEvent(symbol=sug.symbol, entry_price=sug.entry_price, reason="price_moved_away", strategy_name=sug.strategy_name, suggestion_id=getattr(sug, "suggestion_id", None), suggestion_state="MISSED")
                                    try:
                                        self._bus.publish(evt)
                                    except Exception:
                                        pass
                                    to_remove.append(k)
                                    continue
                        except Exception:
                            pass
                        meta["seen_ticks"] = meta.get("seen_ticks", 0) + 1
                        # optional: if seen_ticks grows large (e.g., > 500) remove stale
                        if meta.get("seen_ticks", 0) > 10000:
                            to_remove.append(k)
                # cleanup
                with self._lock:
                    for k in to_remove:
                        try:
                            del self._suggestions[k]
                        except Exception:
                            pass
            except Exception:
                pass

        event_bus.subscribe(TradeSuggestionEvent, _on_suggestion)
        event_bus.subscribe(MarketDataEvent, _on_market)
*** End Patch