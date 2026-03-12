"""EMA crossover strategy implementation.

Produces BUY when short EMA crosses above long EMA, SELL when it crosses below,
otherwise HOLD.
"""
from __future__ import annotations

from typing import Dict, Any
from collections import defaultdict

from trade_core.signals.strategy_base import Strategy


class EMACrossStrategy(Strategy):
    """EMA crossover strategy maintaining per-symbol EMA state.

    Parameters:
        short_window: int
        long_window: int
    """

    def __init__(self, short_window: int = 10, long_window: int = 50) -> None:
        if short_window <= 0 or long_window <= 0:
            raise ValueError("window sizes must be positive")
        if short_window >= long_window:
            raise ValueError("short_window must be less than long_window")
        self.short_window = int(short_window)
        self.long_window = int(long_window)

        # per-symbol state: {'short': float, 'long': float, 'prev_short': float, 'prev_long': float}
        self._state: Dict[str, Dict[str, float]] = defaultdict(dict)

    def _alpha(self, window: int) -> float:
        return 2.0 / (window + 1)

    def generate(self, candle: Any) -> str:
        symbol = getattr(candle, 'symbol', None) or candle.get('symbol') if isinstance(candle, dict) else None
        price = getattr(candle, 'close', None) or candle.get('close') if isinstance(candle, dict) else None
        if symbol is None or price is None:
            return "HOLD"

        st = self._state[symbol]

        # previous values
        prev_short = st.get('short')
        prev_long = st.get('long')

        # compute updated EMAs
        if prev_short is None:
            short = float(price)
        else:
            short = (price - prev_short) * self._alpha(self.short_window) + prev_short

        if prev_long is None:
            long = float(price)
        else:
            long = (price - prev_long) * self._alpha(self.long_window) + prev_long

        # update state
        st['prev_short'] = prev_short if prev_short is not None else short
        st['prev_long'] = prev_long if prev_long is not None else long
        st['short'] = short
        st['long'] = long

        # determine crossover
        ps = st.get('prev_short')
        pl = st.get('prev_long')
        cs = st.get('short')
        cl = st.get('long')

        # if no previous cross info, HOLD
        if ps is None or pl is None:
            return "HOLD"

        # cross up
        if ps <= pl and cs > cl:
            return "BUY"

        # cross down
        if ps >= pl and cs < cl:
            return "SELL"

        return "HOLD"
