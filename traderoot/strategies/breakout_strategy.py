from __future__ import annotations

from typing import Any, Dict, Optional

from traderoot.strategies.base_strategy import BaseStrategy


class Strategy(BaseStrategy):
    """Simple breakout strategy placeholder. Implemented as example.

    This strategy emits no orders by default; intended to be extended.
    """

    def on_market_data(self, event: Any) -> Optional[Dict[str, Any]]:
        # placeholder: no-op
        return None
