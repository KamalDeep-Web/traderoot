from __future__ import annotations

import datetime
import pytest

from traderoot.portfolio.live_position_manager import LivePositionManager
from traderoot.events.events import FillEvent


def make_fill(symbol: str, quantity: float, price: float) -> FillEvent:
    return FillEvent(order_id="o", symbol=symbol, quantity=quantity, price=price, timestamp=datetime.datetime.utcnow())


def test_initial_position_empty():
    m = LivePositionManager()
    p = m.get_position("TST")
    assert p["quantity"] == 0.0
    assert p["avg_price"] == 0.0
    assert p["realized_pnl"] == 0.0
    assert p["unrealized_pnl"] == 0.0


def test_buy_updates_position():
    m = LivePositionManager()
    f = make_fill("TST", 10.0, 100.0)
    m.update_fill(f)
    p = m.get_position("TST")
    assert p["quantity"] == pytest.approx(10.0)
    assert p["avg_price"] == pytest.approx(100.0)
    assert p["realized_pnl"] == pytest.approx(0.0)
    assert p["unrealized_pnl"] == pytest.approx(0.0)


def test_weighted_average_and_partial_close():
    m = LivePositionManager()
    m.update_fill(make_fill("TST", 10.0, 100.0))
    m.update_fill(make_fill("TST", 5.0, 110.0))
    p = m.get_position("TST")
    assert p["quantity"] == pytest.approx(15.0)
    assert p["avg_price"] == pytest.approx((10 * 100 + 5 * 110) / 15)

    # sell 8 at 120 -> realize pnl on 8 and leave 7 open
    m.update_fill(make_fill("TST", -8.0, 120.0))
    p2 = m.get_position("TST")
    assert p2["quantity"] == pytest.approx(7.0)
    # realized pnl should be positive
    assert p2["realized_pnl"] > 0
    assert p2["unrealized_pnl"] > 0


def test_flip_position():
    m = LivePositionManager()
    m.update_fill(make_fill("TST", 7.0, 100.0))
    # sell 10 at 90 -> close 7 (realize loss) and open short 3 at 90
    m.update_fill(make_fill("TST", -10.0, 90.0))
    p = m.get_position("TST")
    assert p["quantity"] == pytest.approx(-3.0)
    assert p["avg_price"] == pytest.approx(90.0)
    # realized pnl should reflect the loss on the closed 7 shares
    assert p["realized_pnl"] < 0
    assert p["unrealized_pnl"] == pytest.approx(0.0)
