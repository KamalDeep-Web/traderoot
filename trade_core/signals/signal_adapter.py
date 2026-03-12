"""Signal adapter shim for trade_core.

Provides lightweight signal helpers and an adapter entrypoint for later
integration with a full signal registry.
"""
from typing import Dict, Any, List


def simple_moving_average(prices: List[float], window: int) -> List[float]:
    if window <= 0:
        raise ValueError('window must be > 0')
    if len(prices) < window:
        return []
    outs = []
    s = sum(prices[:window])
    outs.append(s / window)
    for i in range(window, len(prices)):
        s += prices[i] - prices[i - window]
        outs.append(s / window)
    return outs


__all__ = ['simple_moving_average']
