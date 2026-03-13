from __future__ import annotations

from typing import Any, Dict, Optional


def clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def score_order(order: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> int:
    """Compute a 0-100 score for a suggested trade using available indicators.

    Expected keys in `order` (optional): 'adx', 'atr', 'ema_fast', 'ema_slow',
    'volume_spike', 'breakout_strength', 'multi_tf_alignment' (0..1),
    'volatility_proxy' (higher -> more volatile).
    """
    score = 50.0

    adx = float(order.get("adx") or 0.0)
    if adx >= 25:
        score += 10.0
    elif adx >= 20:
        score += 5.0
    else:
        score -= 5.0

    # Momentum via EMA alignment
    efa = order.get("ema_fast")
    esa = order.get("ema_slow")
    try:
        if efa is not None and esa is not None:
            efa = float(efa)
            esa = float(esa)
            if efa > esa:
                score += 8.0
            else:
                score -= 6.0
    except Exception:
        pass

    # Volume spike
    if bool(order.get("volume_spike", False)):
        score += 8.0

    # Breakout strength
    try:
        bs = float(order.get("breakout_strength") or 0.0)
        score += max(-10.0, min(15.0, bs * 10.0))
    except Exception:
        pass

    # Multi-timeframe alignment bonus (0..1 expected)
    try:
        mta = float(order.get("multi_tf_alignment") or 0.0)
        score += (mta - 0.5) * 20.0
    except Exception:
        pass

    # Volatility adjustments: prefer moderate vols
    try:
        vol = float(order.get("volatility_proxy") or 0.0)
        if vol > 0:
            if vol < 0.5:
                score += 6.0
            elif vol > 2.0:
                score -= 6.0
    except Exception:
        pass

    # ATR based prudence: very large ATR reduces score
    try:
        atr = float(order.get("atr") or 0.0)
        if atr > 0:
            if atr > 5.0:
                score -= 8.0
            elif atr < 0.5:
                score += 4.0
    except Exception:
        pass

    # Sanity bounds
    s = int(clamp(round(score), 0, 100))
    return s
