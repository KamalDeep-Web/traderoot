from __future__ import annotations

from traderoot.risk.risk_engine import RiskEngine
from traderoot.risk.position_limits import PositionLimits


def test_risk_engine_rejects_large_order():
    limits = PositionLimits(max_position_size=10)
    re = RiskEngine(limits=limits)
    order = {"symbol": "X", "quantity": 20.0, "side": "BUY"}
    ok = re.validate(order, portfolio_equity=10000.0)
    assert ok is False

def test_risk_engine_accepts_small_order():
    limits = PositionLimits(max_position_size=10)
    re = RiskEngine(limits=limits)
    order = {"symbol": "X", "quantity": 5.0, "side": "BUY"}
    ok = re.validate(order, portfolio_equity=10000.0)
    assert ok is True
