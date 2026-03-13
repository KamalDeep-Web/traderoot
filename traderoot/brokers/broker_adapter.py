from __future__ import annotations

from typing import Any, Dict, List


class BrokerAdapter:
    """Base class for broker adapters. Subclasses should implement the
    transport-specific details (REST/Websocket) and normalize responses to
    simple Python dicts/lists.
    """

    def submit_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError()

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        raise NotImplementedError()

    def get_positions(self) -> List[Dict[str, Any]]:
        raise NotImplementedError()

    def get_account(self) -> Dict[str, Any]:
        raise NotImplementedError()
