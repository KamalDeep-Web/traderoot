from __future__ import annotations

import threading
from typing import Optional

try:
    from prometheus_client import start_http_server
except Exception:
    start_http_server = None  # type: ignore


_thread: Optional[threading.Thread] = None


def start_exporter(port: int = 8000, host: str = "0.0.0.0") -> None:
    if start_http_server is None:
        return
    # start_http_server is non-blocking and launches a background thread
    try:
        start_http_server(port, addr=host)
    except Exception:
        return
