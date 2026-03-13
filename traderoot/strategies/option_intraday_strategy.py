from __future__ import annotations

from typing import Any, Dict, Optional

from traderoot.strategies.base_strategy import BaseStrategy


class Strategy(BaseStrategy):
    """Option intraday strategy placeholder.

    This file provides a scaffold for option-aware intraday strategies.
    """

    def on_market_data(self, event: Any) -> Optional[Dict[str, Any]]:
        # placeholder implementation
        return None
