from __future__ import annotations

from traderoot.brokers.broker_adapter import BrokerAdapter
from traderoot.brokers.alpaca_broker import AlpacaBroker
from typing import Any, Dict, List


class FakeAlpacaClient:
    def __init__(self):
        self.orders = {}

    def submit_order(self, **kwargs) -> Dict[str, Any]:
        oid = f"o{len(self.orders)+1}"
        order = {"id": oid, **kwargs}
        self.orders[oid] = order
        # mimic Alpaca response object with _raw
        class R:
            def __init__(self, raw):
                self._raw = raw

            def __repr__(self):
                return f"R({raw})"

        return R(order)

    def cancel_order(self, order_id: str) -> str:
        if order_id in self.orders:
            del self.orders[order_id]
            return "canceled"
        raise KeyError("not found")

    def list_positions(self) -> List[Dict[str, Any]]:
        return [{"symbol": "TST", "qty": "1"}]

    def get_account(self) -> Dict[str, Any]:
        return {"account": "demo", "cash": "10000"}


def test_base_class_raises():
    b = BrokerAdapter()
    try:
        b.submit_order({})
        assert False, "expected NotImplementedError"
    except NotImplementedError:
        pass


def test_alpaca_adapter_with_fake_client():
    client = FakeAlpacaClient()
    a = AlpacaBroker(client=client)
    res = a.submit_order({"symbol": "TST", "qty": 1, "side": "buy", "type": "market"})
    assert isinstance(res, dict)
    # submit_order should have generated id
    assert any(k in res for k in ("id", "raw")) or "raw" in res

    # list positions
    pos = a.get_positions()
    assert isinstance(pos, list)
    assert pos[0]["symbol"] == "TST"

    acc = a.get_account()
    assert acc.get("account") == "demo"

    # cancel order
    # extract id from res
    oid = res.get("id") or (res.get("raw") and list(client.orders.keys())[0])
    cancel = a.cancel_order(oid)
    assert "status" in cancel or "error" not in cancel
