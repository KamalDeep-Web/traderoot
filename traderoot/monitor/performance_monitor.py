from __future__ import annotations

from typing import Any, List
import time
import numpy as np


class PerformanceMonitor:
    """Track portfolio equity and performance metrics.

    - update_fill(fill_event): apply fill cash impact to equity curve
    - get_equity(): returns latest equity
    - get_drawdown(): returns max drawdown (as negative fraction)
    - equity_curve: list of equity points
    """

    def __init__(self, initial_equity: float = 0.0) -> None:
        self.equity_series: List[float] = []
        self.initial_equity = float(initial_equity)

    def record_equity(self, equity: float) -> None:
        self.equity_series.append(float(equity))

    def update_fill(self, fill_event: Any) -> None:
        """Update equity series based on a FillEvent-like object.

        For demo purposes we treat the cash impact of a fill as `-quantity * price`.
        This mirrors the simple approach used in PortfolioMonitor.
        """
        try:
            qty = float(getattr(fill_event, "quantity", 0.0) or 0.0)
            price = float(getattr(fill_event, "price", 0.0) or 0.0)
        except Exception:
            return

        try:
            pnl = -qty * price
            last = self.equity_series[-1] if self.equity_series else float(self.initial_equity)
            new_equity = last + pnl
            # no debug prints in production
            self.record_equity(new_equity)
        except Exception:
            return

    def get_equity(self) -> float:
        return float(self.equity_series[-1]) if self.equity_series else float(self.initial_equity)

    def get_drawdown(self) -> float:
        if not self.equity_series:
            return 0.0
        arr = np.array(self.equity_series, dtype=float)
        peak = np.maximum.accumulate(arr)
        with np.errstate(divide='ignore', invalid='ignore'):
            dd = (arr - peak) / peak
        return float(np.nanmin(dd))
