from __future__ import annotations

import datetime
import json
import asyncio

from pathlib import Path
from traderoot.events.event_bus import EventBus
from traderoot.events.events import OrderEvent, FillEvent, RiskRejectEvent
from traderoot.monitor.trade_logger import TradeLogger


def make_order(symbol: str, qty: float, price: float):
    return {"symbol": symbol, "qty": qty, "price": price}


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def make_reject(symbol: str, reason: str) -> RiskRejectEvent:
    return RiskRejectEvent(order={"symbol": symbol}, reason=reason)


def test_trade_logger_writes_jsonl(tmp_path: Path):
    log_path = tmp_path / "trades.jsonl"
    bus = EventBus()
    t = TradeLogger(path=log_path, fmt="jsonl")
    t.register(bus)

    async def _run():
        bus.start()
        # publish an OrderEvent
        bus.publish(OrderEvent(order=make_order("TST", 1, 100)))
        # publish a FillEvent
        bus.publish(make_fill("TST", 1, 100))
        # publish a RiskRejectEvent
        bus.publish(make_reject("TST", "test_reason"))
        await asyncio.sleep(0.02)
        await bus.stop()

    asyncio.run(_run())

    assert log_path.exists()
    lines = [l for l in log_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 3

    objs = [json.loads(l) for l in lines]
    types = [o.get("_type") for o in objs]
    assert "OrderEvent" in types or "dict" in types
    assert "FillEvent" in types
    assert "RiskRejectEvent" in types
