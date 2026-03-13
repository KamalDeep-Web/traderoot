from __future__ import annotations

from typing import Dict, Any


class PortfolioAllocator:
    """Manage capital allocations per strategy and scale orders to fit allocations.

    - allocate(strategy_name, weight): weight is a fraction between 0 and 1
    - get_allocation(strategy_name): returns weight (0..1)
    - adjust_order_size(strategy_name, order): returns a copy of order with scaled qty
    """

    def __init__(self, total_capital: float) -> None:
        self.total_capital = float(total_capital)
        self.weights: Dict[str, float] = {}

    def allocate(self, strategy_name: str, weight: float) -> None:
        try:
            w = float(weight)
        except Exception:
            raise ValueError("weight must be numeric")
        if w < 0.0:
            raise ValueError("weight must be non-negative")
        # check total weight won't exceed 1.0
        total = sum(self.weights.values()) - self.weights.get(strategy_name, 0.0) + w
        if total > 1.0 + 1e-12:
            raise ValueError("total allocation exceeds 100%")
        self.weights[strategy_name] = w

    def get_allocation(self, strategy_name: str) -> float:
        return float(self.weights.get(strategy_name, 0.0))

    def get_allocated_capital(self, strategy_name: str) -> float:
        return self.get_allocation(strategy_name) * self.total_capital

    def adjust_order_size(self, strategy_name: str, order: Dict[str, Any]) -> Dict[str, Any]:
        """Scale order quantity so that order value <= allocated capital.

        Expects order to contain `price` and either `qty` or `quantity`.
        Returns a new order dict (shallow copy) with updated `qty` and `quantity`.
        """
        alloc = self.get_allocated_capital(strategy_name)
        if alloc <= 0.0:
            # no allocation -> zero size
            new_qty = 0.0
        else:
            price = float(order.get("price", 0.0) or 0.0)
            qty = float(order.get("qty", order.get("quantity", 0.0)) or 0.0)
            if price <= 0.0 or qty == 0.0:
                new_qty = qty
            else:
                value = price * qty
                if value <= alloc:
                    new_qty = qty
                else:
                    # scale down to fit allocation
                    try:
                        new_qty = int(alloc // price)
                    except Exception:
                        new_qty = 0
        new_order = dict(order)
        # keep both keys in sync
        try:
            new_order["qty"] = float(new_qty)
            new_order["quantity"] = float(new_qty)
        except Exception:
            new_order["qty"] = new_qty
            new_order["quantity"] = new_qty
        return new_order
