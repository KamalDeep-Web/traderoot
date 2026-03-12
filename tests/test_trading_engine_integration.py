from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from trade_core.market.candle_builder import CandleBuilder
from trade_core.signals.signal_engine import SignalEngine
from trade_core.portfolio.portfolio_manager import PortfolioManager
from trade_core.risk.risk_manager import RiskManager
from trade_core.engine.trading_engine import TradingEngine


class RecordingStrategy:
    def __init__(self):
        self.last_candle = None
        self.last_signal = None

    def generate(self, candle):
        self.last_candle = candle
        # BUY when price increased
        if candle.close > candle.open:
            self.last_signal = "BUY"
            return "BUY"
        if candle.close < candle.open:
            self.last_signal = "SELL"
            return "SELL"
        self.last_signal = "HOLD"
        return "HOLD"


class FakeExecutionAdapter:
    def __init__(self):
        self.calls = []

    def place_order_placeholder(self, order):
        self.calls.append(order)
        return {"status": "stub", "order_id": 1}


def test_trading_engine_integration(monkeypatch):
    # setup components
    timeframe = timedelta(minutes=1)
    builder = CandleBuilder(timeframe)
    strategy = RecordingStrategy()
    engine_sig = SignalEngine(strategy)
    portfolio = PortfolioManager(starting_cash=10000.0)
    risk = RiskManager(max_position_size=100, allow_short=False)

    # create engine with a default order size of 2
    engine = TradingEngine(
        candle_builder=builder,
        signal_engine=engine_sig,
        risk_manager=risk,
        portfolio=portfolio,
        default_order_quantity=2.0,
    )

    # mock execution adapter in the trading_engine module
    import trade_core.engine.trading_engine as te_mod

    fake_exec = FakeExecutionAdapter()
    monkeypatch.setattr(te_mod, "execution_adapter", fake_exec)

    # record risk authorize calls by wrapping the method
    called = {"risk": False}

    orig_authorize = risk.authorize

    def wrapped_authorize(signal, symbol, proposed_quantity, price, portfolio_obj):
        called["risk"] = True
        return orig_authorize(signal, symbol, proposed_quantity, price, portfolio_obj)

    monkeypatch.setattr(risk, "authorize", wrapped_authorize)

    # simulate ticks: two ticks in same minute, third tick in next minute to close candle
    base = datetime(2026, 3, 12, 1, 0, 10)
    ticks = [
        {"symbol": "INTG", "price": 100.0, "volume": 1.0, "timestamp": base},
        {"symbol": "INTG", "price": 101.0, "volume": 1.0, "timestamp": base + timedelta(seconds=10)},
        {"symbol": "INTG", "price": 102.0, "volume": 1.0, "timestamp": base + timedelta(seconds=70)},
    ]

    # feed ticks into engine
    for t in ticks:
        engine.receive_tick(t)

    # assertions
    # 1) candle was produced and strategy invoked
    assert strategy.last_candle is not None
    assert strategy.last_signal == "BUY"

    # 2) risk manager was called
    assert called["risk"] is True

    # 3) execution adapter was called once
    assert len(fake_exec.calls) == 1
    order = fake_exec.calls[0]
    assert order["symbol"] == "INTG"
    assert order["quantity"] == pytest.approx(2.0)

    # 4) portfolio updated
    assert portfolio.get_position_size("INTG") == pytest.approx(2.0)
