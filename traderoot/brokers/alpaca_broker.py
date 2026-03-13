from __future__ import annotations

from typing import Any, Dict, List, Optional

from traderoot.brokers.broker_adapter import BrokerAdapter


class AlpacaBroker(BrokerAdapter):
    """Adapter for Alpaca REST API.

    Accepts an optional `client` for dependency injection/testing. If `client`
    is not provided, attempts to import `alpaca_trade_api.REST` lazily.
    """

    def __init__(self, api_key: Optional[str] = None, secret: Optional[str] = None, base_url: Optional[str] = None, client: Optional[Any] = None) -> None:
        self.client = client
        self._owns_client = False
        if self.client is None:
            try:
                import alpaca_trade_api as tradeapi  # type: ignore

                self.client = tradeapi.REST(api_key, secret, base_url)
                self._owns_client = True
            except Exception:
                # Lazy import failed; leave client None and raise on use
                self.client = None

    def _ensure_client(self):
        if self.client is None:
            raise RuntimeError("Alpaca client not initialized; provide credentials or inject a client")

    def submit_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        """Submit an order dict to Alpaca and return a normalized dict."""
        self._ensure_client()
        # map fields expected by Alpaca REST `submit_order`
        resp = self.client.submit_order(**order)
        # try to convert response to dict-like
        try:
            return dict(resp._raw) if hasattr(resp, "_raw") else dict(resp)
        except Exception:
            # fallback: return repr
            return {"raw": str(resp)}

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        self._ensure_client()
        try:
            resp = self.client.cancel_order(order_id)
            return {"order_id": order_id, "status": "canceled", "raw": str(resp)}
        except Exception as exc:
            return {"order_id": order_id, "error": str(exc)}

    def get_positions(self) -> List[Dict[str, Any]]:
        self._ensure_client()
        resp = self.client.list_positions()
        out: List[Dict[str, Any]] = []
        for p in resp:
            try:
                out.append(dict(p._raw) if hasattr(p, "_raw") else dict(p))
            except Exception:
                out.append({"raw": str(p)})
        return out

    def get_account(self) -> Dict[str, Any]:
        self._ensure_client()
        acc = self.client.get_account()
        try:
            return dict(acc._raw) if hasattr(acc, "_raw") else dict(acc)
        except Exception:
            return {"raw": str(acc)}
