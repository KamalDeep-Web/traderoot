from __future__ import annotations

import os
import json
import threading
from dataclasses import is_dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Dict, Generator, Iterable, Optional

from traderoot.config.config_loader import load_config
from traderoot.config.settings import EventStoreSettings
from traderoot.events import events as events_mod
import logging


def _serialize_payload(ev: Any) -> Any:
    # dataclasses -> dict, handle datetime
    if is_dataclass(ev):
        d = asdict(ev)
    else:
        try:
            d = dict(ev)
        except Exception:
            # fallback: try __dict__ then repr
            d = getattr(ev, "__dict__", None) or repr(ev)

    # convert datetimes inside payload to isoformat where present
    def _conv(v):
        if isinstance(v, datetime):
            return v.astimezone(timezone.utc).isoformat()
        return v

    if isinstance(d, dict):
        return {k: _conv(v) for k, v in d.items()}
    return d


class EventStore:
    """Append-only JSONL event store.

    Each line is a JSON object with fields: event_id, event_type, timestamp, payload
    """

    def __init__(self, settings: Optional[EventStoreSettings] = None) -> None:
        cfg = settings or load_config().event_store
        self.enabled = bool(cfg.enabled)
        self.path = cfg.path or "data/events.log"
        self._lock = threading.Lock()
        # ensure directory exists
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        except Exception:
            pass

    def append(self, event: Any) -> None:
        if not self.enabled:
            return
        # build record
        try:
            eid = getattr(event, "_trace_id", None) or getattr(event, "event_id", None) or None
        except Exception:
            eid = None
        rec = {
            "event_id": eid,
            "event_type": type(event).__name__,
            "timestamp": None,
            "payload": _serialize_payload(event),
        }
        # record timestamp if available
        ts = None
        try:
            ts = getattr(event, "timestamp", None) or getattr(event, "ts", None)
            if isinstance(ts, datetime):
                rec["timestamp"] = ts.astimezone(timezone.utc).isoformat()
            elif isinstance(ts, str):
                rec["timestamp"] = ts
            else:
                rec["timestamp"] = datetime.now(timezone.utc).isoformat()
        except Exception:
            rec["timestamp"] = datetime.now(timezone.utc).isoformat()

        line = json.dumps(rec, default=str, ensure_ascii=False)
        logger = logging.getLogger("traderoot.event_store")
        try:
            with self._lock:
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
        except Exception as e:
            # Log the I/O error so operators see persistence failures, but
            # do not raise to avoid crashing the engine in production.
            try:
                logger.error("EventStore write failure: %s", e)
            except Exception:
                pass
            return

    def replay(self) -> Generator[Any, None, None]:
        """Yield reconstructed event dataclass instances from the store.

        Yields dataclass event objects where possible, otherwise yields raw payload dicts.
        """
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    etype = rec.get("event_type")
                    payload = rec.get("payload")
                    ts = rec.get("timestamp")
                    # try to construct dataclass from events module
                    cls = getattr(events_mod, etype, None)
                    if cls is not None:
                        try:
                            # if payload contains timestamp string, inject parsed datetime where field exists
                            if isinstance(payload, dict) and "timestamp" in payload and isinstance(payload["timestamp"], str):
                                try:
                                    from datetime import datetime

                                    payload["timestamp"] = datetime.fromisoformat(payload["timestamp"])
                                except Exception:
                                    pass
                            ev = cls(**payload) if isinstance(payload, dict) else cls(payload)
                            # restore trace id if present
                            if rec.get("event_id") is not None:
                                try:
                                    setattr(ev, "_trace_id", rec.get("event_id"))
                                except Exception:
                                    pass
                            yield ev
                            continue
                        except Exception:
                            pass
                    # fallback: yield dict-like record
                    yield {"event_id": rec.get("event_id"), "event_type": etype, "timestamp": ts, "payload": payload}
        except Exception:
            return

    def load_range(self, start: Optional[datetime] = None, end: Optional[datetime] = None) -> Iterable[Any]:
        """Yield events whose timestamp falls between start and end (inclusive)."""
        from datetime import datetime

        for r in self.replay():
            try:
                ts = None
                if hasattr(r, "timestamp"):
                    ts = getattr(r, "timestamp")
                elif isinstance(r, dict):
                    ts = r.get("timestamp")
                if isinstance(ts, str):
                    try:
                        ts = datetime.fromisoformat(ts)
                    except Exception:
                        ts = None
                if start is not None and ts is not None and ts < start:
                    continue
                if end is not None and ts is not None and ts > end:
                    continue
            except Exception:
                pass
            yield r


_GLOBAL: Optional[EventStore] = None


def get_event_store(settings: Optional[EventStoreSettings] = None) -> EventStore:
    global _GLOBAL
    if _GLOBAL is None:
        _GLOBAL = EventStore(settings=settings)
    return _GLOBAL
