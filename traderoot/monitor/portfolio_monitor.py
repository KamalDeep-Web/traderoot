from __future__ import annotations

from typing import Dict, Any, Optional
import numpy as np


class PortfolioMonitor:
    """Track live portfolio metrics such as equity, drawdown and exposure."""

    def __init__(self) -> None:
        self.equity_series: list[float] = []

    def record_equity(self, equity: float) -> None:
        self.equity_series.append(float(equity))

    def current_equity(self) -> float:
        return float(self.equity_series[-1]) if self.equity_series else 0.0

    def max_drawdown(self) -> float:
        if not self.equity_series:
            return 0.0
        arr = np.array(self.equity_series, dtype=float)
        peak = np.maximum.accumulate(arr)
        with np.errstate(divide='ignore', invalid='ignore'):
            dd = (arr - peak) / peak
        return float(np.nanmin(dd))

    def daily_pnl(self) -> float:
        if len(self.equity_series) < 2:
            return 0.0
        return float(self.equity_series[-1] - self.equity_series[-2])

    def register(self, event_bus: Any, ledger: Any | None = None) -> None:
        """Subscribe to FillEvent to update positions and equity."""
        from traderoot.events.events import FillEvent

        def _on_fill(event: FillEvent) -> None:
            # update equity series with simple PnL application
            # for demo purposes, treat fill price * quantity as cash impact
            try:
                print(f"[PortfolioMonitor] fill received: {event.symbol} qty={event.quantity} price={event.price}")
            except Exception:
                pass
            pnl = -float(event.quantity) * float(event.price)
            last = self.equity_series[-1] if self.equity_series else 0.0
            self.record_equity(last + pnl)
            # also update ledger if provided
            try:
                if ledger is not None:
                    # update ledger equity with the reported fill price
                    try:
                        ledger.update_equity(timestamp=event.timestamp, market_prices={event.symbol: float(event.price)})
                    except Exception:
                        pass
            except Exception:
                pass

        event_bus.subscribe(FillEvent, _on_fill)
