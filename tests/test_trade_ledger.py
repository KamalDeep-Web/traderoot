from __future__ import annotations

from datetime import datetime, timedelta

import math

from traderoot.research.trade_ledger import TradeLedger


def test_open_trade_creates_position() -> None:
    ledger = TradeLedger(initial_capital=100000.0)
    now = datetime.utcnow()
    ledger.open_trade("AAA", price=100.0, qty=1.0, side="LONG", timestamp=now)
    assert "AAA" in ledger.open_positions
    pos = ledger.open_positions["AAA"]
    assert pos.qty == 1.0
    assert pos.avg_price == 100.0


def test_close_trade_calculates_pnl_and_updates_cash() -> None:
    ledger = TradeLedger(initial_capital=100000.0)
    now = datetime.utcnow()
    ledger.open_trade("BBB", price=50.0, qty=2.0, side="LONG", timestamp=now)
    # unrealized until closed
    ledger.close_trade("BBB", price=55.0, timestamp=now + timedelta(minutes=1))
    # pnl = (55 - 50) * 2 = 10
    assert math.isclose(ledger.trades[-1].pnl, 10.0, rel_tol=1e-9)
    assert math.isclose(ledger.cash, 100000.0 + 10.0, rel_tol=1e-9)


def test_equity_curve_updates_with_unrealized_pnl() -> None:
    ledger = TradeLedger(initial_capital=50000.0)
    now = datetime.utcnow()
    ledger.open_trade("CCC", price=200.0, qty=0.5, side="LONG", timestamp=now)
    # price moves up to 210 -> unrealized pnl = (210-200)*0.5 = 5
    ledger.update_equity(timestamp=now, market_prices={"CCC": 210.0})
    assert len(ledger.equity_curve) == 1
    assert math.isclose(ledger.equity_curve[-1], 50000.0 + 5.0, rel_tol=1e-9)


def test_sharpe_ratio_returns_float() -> None:
    ledger = TradeLedger(initial_capital=100000.0)
    now = datetime.utcnow()
    # create small series of equity points
    ledger.equity_curve = [100000.0, 100100.0, 100050.0, 100200.0]
    ledger.timestamps = [now + timedelta(days=i) for i in range(len(ledger.equity_curve))]
    s = ledger.sharpe_ratio(periods=252)
    assert isinstance(s, float)


def test_max_drawdown_is_negative_when_drop_occurs() -> None:
    ledger = TradeLedger(initial_capital=100000.0)
    # equity increases then falls
    ledger.equity_curve = [100000.0, 110000.0, 90000.0]
    mdd = ledger.max_drawdown()
    assert isinstance(mdd, float)
    assert mdd < 0.0
