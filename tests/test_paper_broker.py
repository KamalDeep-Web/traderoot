from __future__ import annotations

from traderoot.brokers.paper_broker import PaperBroker


def test_paper_broker_fill_and_positions():
    pb = PaperBroker(starting_cash=1000.0)
    order = {"order_id": "1", "symbol": "AAA", "quantity": 2.0, "price": 10.0, "side": "BUY"}
    resp = pb.submit_order(order)
    assert resp.get("status") == "filled"
    pos = pb.get_positions()
    assert pos.get("AAA") == 2.0
    assert isinstance(pb.get_account_equity(), float)
