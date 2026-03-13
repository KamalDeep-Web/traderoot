"""Optional websocket bridge to broadcast events to external dashboards.

This module provides a basic WebSocket server that can broadcast appended
events from the event store to connected clients. It's provided as an
upgrade path for real-time integration with dashboards that run in a
separate process.

Usage (simple): run this module as an asyncio program to start a ws server
that will tail the configured event store and broadcast JSON records.
"""

from __future__ import annotations

import asyncio
import json
from typing import Set, Callable, Any
import time

try:
    import websockets
except Exception:
    websockets = None

from traderoot.config.config_loader import load_config
from dataclasses import is_dataclass, asdict


def _serialize_event(ev: Any) -> dict:
    # similar to EventStore serialization but lightweight
    payload = None
    try:
        if is_dataclass(ev):
            payload = asdict(ev)
        else:
            try:
                payload = dict(ev)
            except Exception:
                payload = getattr(ev, "__dict__", repr(ev))
    except Exception:
        payload = repr(ev)
    rec = {
        "event_type": type(ev).__name__,
        "event_id": getattr(ev, "_trace_id", getattr(ev, "event_id", None)),
        "timestamp": getattr(ev, "timestamp", None),
        "payload": payload,
    }
    return rec


class WebSocketBridge:
    """Broadcast selected EventBus events to WebSocket clients.

    Usage:
        bridge = WebSocketBridge(event_bus, host, port)
        await bridge.start()
        ...
        await bridge.stop()
    """

    def __init__(self, event_bus: Any, host: str = "0.0.0.0", port: int = 8765) -> None:
        if websockets is None:
            raise RuntimeError("websockets package required for WebSocketBridge")
        self.event_bus = event_bus
        self.host = host
        self.port = port
        self._ws_set: Set[websockets.WebSocketServerProtocol] = set()
        self._queue: asyncio.Queue = asyncio.Queue()
        self._server = None
        self._tasks: list[asyncio.Task] = []
        self._sub_handlers: list[tuple] = []
        # throttling params
        self._last_broadcast_time = 0.0
        self._update_interval = float(getattr(load_config(), "websocket", {}).get("update_interval", 0.5) if hasattr(load_config(), '__dict__') else 0.5)

    async def _ws_handler(self, websocket, path):
        self._ws_set.add(websocket)
        try:
            async for msg in websocket:
                # accept incoming commands from dashboard clients
                try:
                    data = json.loads(msg)
                    action = data.get("action")
                    if action == "execute_order":
                        order = data.get("order") or {}
                        try:
                            from traderoot.events.events import OrderEvent
                            # mark as manual origin so router recognizes
                            evt = OrderEvent(order=order, approved=bool(order.get("approved", True)), origin=order.get("origin", "manual_user"))
                            try:
                                self.event_bus.publish(evt)
                            except Exception:
                                pass
                        except Exception:
                            pass
                except Exception:
                    # ignore non-json messages
                    pass
        finally:
            self._ws_set.discard(websocket)

    async def _broadcast_loop(self) -> None:
        while True:
            msg = await self._queue.get()
            if msg is None:
                break
            text = json.dumps(msg, default=str, ensure_ascii=False)
            webs = list(self._ws_set)
            if not webs:
                continue
            coros = [ws.send(text) for ws in webs]
            try:
                await asyncio.gather(*coros, return_exceptions=True)
            except Exception:
                pass

    async def _on_event(self, event: Any) -> None:
        try:
            # Critical events should always be sent: TradeSuggestionEvent, MissedTradeEvent, OrderEvent (manual)
            etype = type(event).__name__
            rec = _serialize_event(event)
            now = time.time()
            critical = etype in ("TradeSuggestionEvent", "MissedTradeEvent", "OrderEvent", "FillEvent")
            if not critical:
                # throttle non-critical updates (market ticks etc.)
                if now - self._last_broadcast_time < self._update_interval:
                    return
                self._last_broadcast_time = now
            await self._queue.put(rec)
        except Exception:
            pass

    async def start(self) -> None:
        # subscribe to EventBus for selected event types
        try:
            from traderoot.events.events import MarketDataEvent, SignalEvent, OrderEvent, FillEvent, TradeSuggestionEvent, MissedTradeEvent
            ev_types = [MarketDataEvent, SignalEvent, OrderEvent, FillEvent, TradeSuggestionEvent, MissedTradeEvent]
        except Exception:
            ev_types = []

        for et in ev_types:
            try:
                # subscribe with coroutine handler
                self.event_bus.subscribe(et, self._on_event)
                self._sub_handlers.append((et, self._on_event))
            except Exception:
                pass

        # start websocket server and broadcaster
        self._server = await websockets.serve(self._ws_handler, self.host, self.port)
        self._tasks.append(asyncio.create_task(self._broadcast_loop()))

    async def stop(self) -> None:
        # unsubscribe
        try:
            for et, h in self._sub_handlers:
                try:
                    self.event_bus.unsubscribe(et, h)
                except Exception:
                    pass
            self._sub_handlers.clear()
        except Exception:
            pass

        # stop broadcast loop
        try:
            await self._queue.put(None)
        except Exception:
            pass

        # cancel tasks
        for t in list(self._tasks):
            try:
                t.cancel()
            except Exception:
                pass
        self._tasks.clear()

        # close server
        try:
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
        except Exception:
            pass


def run_bridge_forever(host: str = "0.0.0.0", port: int = 8765) -> None:
    cfg = load_config()
    try:
        eb = None
        # try to find a running EventBus singleton
        try:
            from traderoot.events.event_bus import EventBus
            eb = EventBus()
        except Exception:
            eb = None
        if eb is None:
            raise RuntimeError("EventBus not available")

        bridge = WebSocketBridge(eb, host=host, port=port)

        async def _main():
            await bridge.start()
            # wait forever
            await asyncio.Future()

        asyncio.run(_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run_bridge_forever()
