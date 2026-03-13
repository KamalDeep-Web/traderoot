from __future__ import annotations

from typing import Any, Dict
from pathlib import Path
import json
from datetime import datetime


class RunLogger:
    """Simple JSON run/session logger.

    - start_run(config): record start metadata
    - end_run(summary): record end metadata and append session summary
    """

    def __init__(self, path: str | Path = "./logs/run.json") -> None:
        self.path = Path(path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        self._started = False

    def _write_json(self, data: Dict[str, Any]) -> None:
        try:
            with self.path.open("w", encoding="utf-8") as f:
                json.dump(data, f, default=str, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def start_run(self, config: Dict[str, Any]) -> None:
        try:
            payload = {"start_ts": datetime.utcnow().isoformat(), "config": config}
            self._write_json(payload)
            self._started = True
        except Exception:
            pass

    def end_run(self, summary: Dict[str, Any]) -> None:
        try:
            if not self._started:
                # still write summary with only end_ts
                payload = {"end_ts": datetime.utcnow().isoformat(), "summary": summary}
            else:
                try:
                    # attempt to read existing and merge
                    existing = {}
                    try:
                        with self.path.open("r", encoding="utf-8") as f:
                            existing = json.load(f)
                    except Exception:
                        existing = {}
                    existing["end_ts"] = datetime.utcnow().isoformat()
                    existing["summary"] = summary
                    payload = existing
                except Exception:
                    payload = {"end_ts": datetime.utcnow().isoformat(), "summary": summary}

            self._write_json(payload)
            self._started = False
        except Exception:
            pass
