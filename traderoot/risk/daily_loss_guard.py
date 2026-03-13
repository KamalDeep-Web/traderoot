"""DailyLossGuard tracks cumulative PnL and indicates if daily loss limit exceeded."""
from __future__ import annotations

from datetime import date


class DailyLossGuard:
    def __init__(self, max_daily_loss: float | None = None) -> None:
        self.max_daily_loss = float(max_daily_loss) if max_daily_loss is not None else None
        self._current_date = date.today()
        self._daily_pnl = 0.0

    def update(self, pnl: float) -> None:
        """Add pnl (can be negative) to today's cumulative PnL."""
        if date.today() != self._current_date:
            self._current_date = date.today()
            self._daily_pnl = 0.0
        try:
            self._daily_pnl += float(pnl)
        except Exception:
            pass

    def exceeded(self) -> bool:
        """Return True if cumulative loss exceeds configured limit."""
        if self.max_daily_loss is None:
            return False
        # max_daily_loss is positive threshold for loss
        return (-self._daily_pnl) >= float(self.max_daily_loss)

    def get_daily_pnl(self) -> float:
        return float(self._daily_pnl)
