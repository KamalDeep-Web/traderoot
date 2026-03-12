"""Simple deterministic latency model for backtesting.

Provides configurable latency generation using fixed or uniform distributions.
Deterministic behavior is achieved by seeding a PRNG from the order id.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, Any
from random import Random
from datetime import datetime, timezone, timedelta


@dataclass
class LatencyConfig:
    """Latency model configuration.

    latency_ms: base latency in milliseconds
    jitter_ms: additional jitter (uniform +/- jitter_ms)
    distribution: 'fixed' or 'uniform'
    seed: optional seed to make runs reproducible
    """

    latency_ms: int = 50
    jitter_ms: int = 10
    distribution: str = "uniform"
    seed: Optional[int] = None


class LatencyModel:
    """Deterministic latency model producing a delay in milliseconds.

    Usage:
        lm = LatencyModel(cfg)
        delay_ms = lm.apply_latency(order)

    The returned value is an integer number of milliseconds representing
    the simulated delay between order submission and execution.
    """

    def __init__(self, config: Optional[LatencyConfig] = None) -> None:
        self.config = config or LatencyConfig()

    def _seed_from_order(self, order: Dict[str, Any]) -> int:
        oid = order.get("order_id")
        if self.config.seed is not None:
            return int(self.config.seed)
        if isinstance(oid, str) and len(oid) >= 8:
            try:
                return int(oid[:8], 16)
            except Exception:
                return 0
        return 0

    def apply_latency(self, order: Dict[str, Any]) -> int:
        """Return latency in milliseconds for the provided order.

        Deterministic based on order id.
        """
        seed = self._seed_from_order(order)
        rng = Random(seed)

        base = int(self.config.latency_ms)
        jitter = int(self.config.jitter_ms)

        if self.config.distribution == "fixed" or jitter <= 0:
            return base

        # uniform jitter between -jitter and +jitter
        delta = rng.uniform(-jitter, jitter)
        return max(0, int(round(base + delta)))

    def execution_timestamp(self, order: Dict[str, Any], submit_time: Optional[datetime] = None) -> datetime:
        """Return execution timestamp = submit_time + latency."""
        submit_time = submit_time or datetime.now(timezone.utc)
        ms = self.apply_latency(order)
        return submit_time + timedelta(milliseconds=ms)
