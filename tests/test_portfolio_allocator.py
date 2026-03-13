import pytest
from traderoot.portfolio.portfolio_allocator import PortfolioAllocator


def test_allocate_and_get_allocation():
    a = PortfolioAllocator(1000)
    a.allocate("s1", 0.1)
    assert pytest.approx(a.get_allocation("s1")) == 0.1
    assert pytest.approx(a.get_allocated_capital("s1")) == 100.0


def test_order_scaling_within_alloc():
    a = PortfolioAllocator(1000)
    a.allocate("s1", 0.2)  # alloc 200
    order = {"symbol": "A", "price": 10.0, "quantity": 15, "qty": 15}
    new = a.adjust_order_size("s1", order)
    assert new["quantity"] == 15.0


def test_order_scaling_exceeds_alloc():
    a = PortfolioAllocator(1000)
    a.allocate("s1", 0.05)  # alloc 50
    order = {"symbol": "A", "price": 10.0, "quantity": 20, "qty": 20}
    new = a.adjust_order_size("s1", order)
    # scaled down to int(50 // 10) == 5
    assert new["quantity"] == 5.0


def test_multiple_strategy_allocations():
    a = PortfolioAllocator(1000)
    a.allocate("s1", 0.6)
    a.allocate("s2", 0.4)
    with pytest.raises(ValueError):
        a.allocate("s3", 0.1)
