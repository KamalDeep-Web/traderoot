from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from traderoot.models.trade import Trade
from traderoot.models.position import Position


class TradeLedger:
    """Ledger for recording trades, positions, equity curve and performance.

    The ledger keeps simple cash accounting: realized PnL is applied to `cash`
    when trades are closed. Unrealized PnL is computed on demand for the
    equity curve.
    """

    def __init__(self, initial_capital: float = 100000.0) -> None:
        self.initial_capital: float = float(initial_capital)
        self.cash: float = float(initial_capital)
        self.trades: List[Trade] = []
        self.open_positions: Dict[str, Position] = {}
        self.equity_curve: List[float] = []
        self.timestamps: List[datetime] = []

    def open_trade(self, symbol: str, price: float, qty: float, side: str, timestamp: datetime) -> None:
        """Open a new trade and position.

        Raises ValueError if a position for `symbol` already exists.
        """
        sym = symbol
        if sym in self.open_positions:
            raise ValueError(f"Position already open for symbol: {sym}")

        side_u = side.upper()
        pos = Position(symbol=sym, qty=float(qty), avg_price=float(price), side=side_u)
        self.open_positions[sym] = pos

        trade = Trade(symbol=sym, entry_time=timestamp, exit_time=None, entry_price=float(price), exit_price=None, qty=float(qty), side=side_u)
        self.trades.append(trade)

    def close_trade(self, symbol: str, price: float, timestamp: datetime) -> None:
        """Close the latest open trade for `symbol` and realize PnL to cash."""
        sym = symbol
        if sym not in self.open_positions:
            raise ValueError(f"No open position for symbol: {sym}")

        pos = self.open_positions[sym]

        # find latest open trade for symbol
        open_trade: Optional[Trade] = None
        for t in reversed(self.trades):
            if t.symbol == sym and t.is_open():
                open_trade = t
                break

        if open_trade is None:
            raise ValueError(f"No open trade found for symbol: {sym}")

        # compute pnl
        if open_trade.side.upper() == "LONG":
            pnl = (float(price) - float(open_trade.entry_price)) * float(open_trade.qty)
        else:
            pnl = (float(open_trade.entry_price) - float(price)) * float(open_trade.qty)

        open_trade.exit_time = timestamp
        open_trade.exit_price = float(price)
        open_trade.pnl = float(pnl)

        # remove position and realize pnl
        try:
            del self.open_positions[sym]
        except Exception:
            self.open_positions.pop(sym, None)

        self.cash += float(pnl)

    def update_equity(self, timestamp: datetime, market_prices: Dict[str, float]) -> None:
        """Compute current equity (cash + unrealized) and append to curve."""
        equity = float(self.cash)
        for sym, pos in list(self.open_positions.items()):
            price = market_prices.get(sym)
            if price is None:
                # if market price missing, use avg_price as neutral (unrealized 0)
                continue
            equity += float(pos.unrealized_pnl(float(price)))

        self.equity_curve.append(float(equity))
        self.timestamps.append(timestamp)

    def returns(self) -> np.ndarray:
        """Return period returns as numpy array of floats."""
        if len(self.equity_curve) < 2:
            return np.array([], dtype=float)
        arr = np.array(self.equity_curve, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.diff(arr) / arr[:-1]
        return r

    def sharpe_ratio(self, periods: int = 252) -> float:
        """Compute annualized Sharpe ratio using simple returns.

        Returns 0.0 if insufficient data or zero volatility.
        """
        r = self.returns()
        if r.size == 0:
            return 0.0
        mean = float(np.mean(r))
        std = float(np.std(r, ddof=0))
        if std == 0.0:
            return 0.0
        return float(np.sqrt(float(periods)) * mean / std)

    def max_drawdown(self) -> float:
        """Compute maximum drawdown (most negative drawdown) as fraction (negative value)."""
        if len(self.equity_curve) == 0:
            return 0.0
        arr = np.array(self.equity_curve, dtype=float)
        peak = np.maximum.accumulate(arr)
        # avoid division by zero on initial zero-peaks
        with np.errstate(divide="ignore", invalid="ignore"):
            drawdown = (arr - peak) / peak
        if drawdown.size == 0:
            return 0.0
        return float(np.nanmin(drawdown))

    def summary(self) -> Dict[str, float]:
        """Return a summary of performance metrics.

        Keys: initial_capital, final_equity, total_return, sharpe_ratio, max_drawdown, num_trades
        """
        final_equity = float(self.equity_curve[-1]) if len(self.equity_curve) > 0 else float(self.cash)
        total_return = (final_equity - float(self.initial_capital)) / float(self.initial_capital)
        return {
            "initial_capital": float(self.initial_capital),
            "final_equity": final_equity,
            "total_return": float(total_return),
            "sharpe_ratio": float(self.sharpe_ratio()),
            "max_drawdown": float(self.max_drawdown()),
            "num_trades": int(len(self.trades)),
        }
