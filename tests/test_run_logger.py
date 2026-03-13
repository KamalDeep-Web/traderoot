from __future__ import annotations

import json
from pathlib import Path
from traderoot.monitor.run_logger import RunLogger


def test_run_logger_write_and_update(tmp_path: Path):
    p = tmp_path / "run.json"
    rl = RunLogger(path=p)
    cfg = {"foo": "bar"}
    rl.start_run(cfg)
    assert p.exists()
    data = json.loads(p.read_text(encoding="utf-8"))
    assert "start_ts" in data
    assert data.get("config") == cfg

    summary = {"result": "ok"}
    rl.end_run(summary)
    data2 = json.loads(p.read_text(encoding="utf-8"))
    assert "end_ts" in data2
    assert data2.get("summary") == summary


def test_live_engine_creates_run_log(tmp_path: Path):
    # run a very small engine that will create the default run log
    from traderoot.live.live_engine import LiveEngine
    from traderoot.events.events import FillEvent
    import datetime
    import asyncio

    class DummyStream:
        def __init__(self, fills):
            self.fills = fills
            self._bars = []

        async def start_stream(self, event_bus=None, interval=0.0, max_steps=None):
            for f in self.fills:
                event_bus.publish(f)
                await asyncio.sleep(0.0)

    fills = [FillEvent(order_id="o", symbol="T", quantity=1, price=1.0, timestamp=datetime.datetime.utcnow())]
    stream = DummyStream(fills)
    engine = LiveEngine(market_stream=stream)

    asyncio.run(engine.run(max_steps=1))

    # default path used by LiveEngine
    p = Path("./logs/run.json")
    assert p.exists()
    # cleanup
    try:
        p.unlink()
    except Exception:
        pass
