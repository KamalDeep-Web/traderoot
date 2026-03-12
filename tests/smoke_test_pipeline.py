from __future__ import annotations

from datetime import datetime, timedelta

from trade_core.market.candle_builder import CandleBuilder
from trade_core.signals.signal_engine import SignalEngine, Strategy
from trade_core.portfolio.portfolio_manager import PortfolioManager
from trade_core.risk.risk_manager import RiskManager


class SimpleStrategy:
    """A minimal strategy used for smoke tests.

    - BUY when close > open
    - SELL when close < open
    - HOLD otherwise
    """

    def generate(self, candle):
        if candle.close > candle.open:
            return "BUY"
        if candle.close < candle.open:
            return "SELL"
        return "HOLD"


def test_smoke_pipeline() -> None:
    # build a 1-minute candle from three ticks
    builder = CandleBuilder(timedelta(minutes=1))
    base = datetime(2026, 3, 12, 0, 0, 10)

    ticks = [
        {"symbol": "TEST", "price": 100.0, "volume": 1.0, "timestamp": base},
        {"symbol": "TEST", "price": 101.0, "volume": 2.0, "timestamp": base + timedelta(seconds=20)},
        # this tick is in the next minute and should close the previous candle
        {"symbol": "TEST", "price": 102.0, "volume": 1.0, "timestamp": base + timedelta(seconds=65)},
    ]

    closed_candle = None
    for t in ticks:
        c = builder.receive_tick(t)
        if c is not None:
            closed_candle = c

    assert closed_candle is not None, "Expected a closed candle"
    assert closed_candle.open == 100.0
    assert closed_candle.high == 101.0
    assert closed_candle.low == 100.0
    assert closed_candle.close == 101.0
    assert closed_candle.volume == 3.0

    # signal generation
    engine = SignalEngine(SimpleStrategy())
    sig = engine.on_candle(closed_candle)
    assert sig == "BUY"

    # simple risk + portfolio flow
    portfolio = PortfolioManager(starting_cash=1000.0)
    risk = RiskManager(max_position_size=10, allow_short=False)

    symbol = "TEST"
    proposed_qty = 2.0
    price = closed_candle.close

    ok = risk.authorize(sig, symbol, proposed_qty, price, portfolio)
    assert ok, "RiskManager rejected a reasonable trade"

    # simulate fill
    portfolio.update_on_fill(symbol, proposed_qty, price)
    assert portfolio.get_position_size(symbol) == proposed_qty
    assert portfolio.available_cash == 1000.0 - (proposed_qty * price)
