"""Placeholder for future FastAPI-based dashboard implementation.

This module is a stub that outlines how to expose a REST + WebSocket
API for dashboards and clients. The `websocket_bridge` above can be
used as a temporary broadcaster; this module will later host a proper
FastAPI app with routes and WebSocket endpoints.
"""

from __future__ import annotations

def create_app():
    # placeholder function to return a FastAPI app in future
    try:
        from fastapi import FastAPI

        app = FastAPI()

        @app.get("/health")
        def _health():
            return {"status": "ok"}

        return app
    except Exception:
        raise RuntimeError("fastapi not installed")


if __name__ == "__main__":
    app = create_app()
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8501)
