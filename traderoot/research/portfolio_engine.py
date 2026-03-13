from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Tuple

import numpy as np

from traderoot.research.trade_ledger import TradeLedger


class PortfolioEngine:
    """Run multiple strategies and aggregate their PnL into a portfolio ledger.

    strategies: list of tuples (strategy_instance, ledger_class)
    allocation: dict mapping strategy_name -> fraction (sums to 1)
    """

    def __init__(self, strategies: List[Any], allocation: Dict[str, float], ledger_class: type = TradeLedger, total_capital: float = 100000.0) -> None:
        self.strategies = strategies
        self.allocation = allocation
        self.ledger_class = ledger_class
        self.total_capital = float(total_capital)

    def run(self, data: Iterable[Dict[str, Any]]) -> TradeLedger:
        bars = list(data)
        # create per-strategy ledgers with allocated capital
        ledgers: Dict[str, TradeLedger] = {}
        for name in self.allocation.keys():
            cap = float(self.allocation.get(name, 0.0)) * self.total_capital
            ledgers[name] = self.ledger_class(initial_capital=cap)

        # instantiate strategy instances if provided as classes
        strat_instances: Dict[str, Any] = {}
        for s in self.strategies:
            # s may be (name, strategy_class) or (name, strategy_instance)
            name = s[0]
            cls_or_inst = s[1]
            if callable(cls_or_inst):
                strat_instances[name] = cls_or_inst()
            else:
                strat_instances[name] = cls_or_inst

        # run through bars, call each strategy and update corresponding ledger
        for bar in bars:
            ts = bar.get("timestamp") or datetime.utcnow()
            for name, strat in strat_instances.items():
                try:
                    orders = strat.on_bar(bar)
                except Exception:
                    orders = None

                if orders:
                    for o in orders:
                        sym = o.get("symbol")
                        side = (o.get("side") or "LONG").upper()
                        qty = float(o.get("qty", 1.0))
                        price = float(o.get("price", bar.get("price", 0.0)))
                        ledger = ledgers.get(name)
                        if ledger is None:
                            continue
                        if side == "LONG":
                            if sym in ledger.open_positions:
                                ledger.close_trade(sym, price, ts)
                                ledger.open_trade(sym, price, qty, "LONG", ts)
                            else:
                                ledger.open_trade(sym, price, qty, "LONG", ts)
                        else:
                            if sym in ledger.open_positions:
                                ledger.close_trade(sym, price, ts)
                            else:
                                ledger.open_trade(sym, price, qty, "SHORT", ts)

                # update ledger equity for this bar using the bar price
                try:
                    ledgers[name].update_equity(timestamp=ts, market_prices={bar.get("symbol"): bar.get("price")})
                except Exception:
                    pass

        # aggregate ledgers into portfolio ledger
        portfolio = TradeLedger(initial_capital=self.total_capital)
        # build aggregated equity curve by summing ledgers' equity at each index
        # first align timestamps by index (simplified)
        # find max length
        curves = [l.equity_curve for l in ledgers.values()]
        max_len = max((len(c) for c in curves), default=0)
        for i in range(max_len):
            total_eq = 0.0
            for name, l in ledgers.items():
                if i < len(l.equity_curve):
                    total_eq += float(l.equity_curve[i])
                else:
                    # use last available equity
                    total_eq += float(l.equity_curve[-1]) if l.equity_curve else 0.0
            portfolio.equity_curve.append(total_eq)
            # timestamps: take the timestamp of the first ledger that has it
            ts = None
            for l in ledgers.values():
                if i < len(l.timestamps):
                    ts = l.timestamps[i]
                    break
            portfolio.timestamps.append(ts)

        return portfolio
