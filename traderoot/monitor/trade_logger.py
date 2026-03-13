from __future__ import annotations

from typing import Any, Dict, Optional
import json
import csv
from pathlib import Path
from datetime import datetime


class TradeLogger:
    """Simple event logger for orders, fills and risk rejects.

    Supports JSONL (default) or CSV. Use `register(event_bus)` to subscribe
    to the EventBus or call `log_event(event)` directly.
    """

    def __init__(self, path: str | Path, fmt: str = "jsonl") -> None:
        self.path = Path(path)
        self.fmt = fmt.lower()
        # ensure parent exists
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        # prepare CSV header state
        self._csv_initialized = False

    def _event_to_dict(self, event: Any) -> Dict[str, Any]:
        d: Dict[str, Any] = {"_type": type(event).__name__, "_ts": datetime.utcnow().isoformat()}
        # dataclass-like objects: convert attributes
        try:
            for k, v in getattr(event, "__dict__", {}).items():
                d[k] = v
        except Exception:
            pass
        # fallback: try to iterate fields
        try:
            for attr in dir(event):
                if attr.startswith("_"):
                    continue
                if attr in d:
                    continue
                try:
                    val = getattr(event, attr)
                except Exception:
                    continue
                if callable(val):
                    continue
                d[attr] = val
        except Exception:
            pass
        return d

    def log_event(self, event: Any) -> None:
        d = self._event_to_dict(event)
        if self.fmt == "csv":
            self._write_csv(d)
        else:
            self._write_jsonl(d)

    def _write_jsonl(self, d: Dict[str, Any]) -> None:
        try:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(d, default=str, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _write_csv(self, d: Dict[str, Any]) -> None:
        try:
            # ensure header
            write_header = not self.path.exists() or not self._csv_initialized
            with self.path.open("a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(d.keys()))
                if write_header:
                    writer.writeheader()
                    self._csv_initialized = True
                writer.writerow(d)
        except Exception:
            pass

    def register(self, event_bus: Any) -> None:
        """Subscribe to OrderEvent, FillEvent, RiskRejectEvent on given EventBus."""
        """Subscribe to OrderEvent, FillEvent, RiskRejectEvent, TradeSuggestionEvent on given EventBus."""
        try:
            from traderoot.events.events import OrderEvent, FillEvent, RiskRejectEvent
            from traderoot.events.events import TradeSuggestionEvent, MissedTradeEvent

            def _on_order(ev: OrderEvent) -> None:
                try:
                    self.log_event(ev.order if hasattr(ev, "order") else ev)
                except Exception:
                    pass

            def _on_fill(ev: FillEvent) -> None:
                try:
                    self.log_event(ev)
                except Exception:
                    pass

            def _on_reject(ev: RiskRejectEvent) -> None:
                try:
                    self.log_event(ev)
                except Exception:
                    pass

            def _on_suggestion(ev: TradeSuggestionEvent) -> None:
                try:
                    self.log_event(ev)
                except Exception:
                    pass

            def _on_missed(ev: MissedTradeEvent) -> None:
                try:
                    self.log_event(ev)
                except Exception:
                    pass

            event_bus.subscribe(OrderEvent, _on_order)
            event_bus.subscribe(FillEvent, _on_fill)
            event_bus.subscribe(RiskRejectEvent, _on_reject)
            event_bus.subscribe(TradeSuggestionEvent, _on_suggestion)
            event_bus.subscribe(MissedTradeEvent, _on_missed)
            try:
                print(f"[TradeLogger] subscribed handlers: OrderEvent->_on_order, FillEvent->_on_fill, RiskRejectEvent->_on_reject, TradeSuggestionEvent->_on_suggestion, MissedTradeEvent->_on_missed")
            except Exception:
                pass
        except Exception:
            pass
