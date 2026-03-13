from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List


@dataclass
class ExperimentResult:
    """Container for a single experiment's results.

    Fields:
        strategy_name: Name of the strategy class used.
        parameters: Parameter dictionary used for the run.
        metrics: Dictionary of computed metrics (sharpe, drawdown, etc.).
        equity_curve: List of equity values over time.
        timestamp: When the experiment completed.
    """

    strategy_name: str
    parameters: Dict[str, Any]
    metrics: Dict[str, Any]
    equity_curve: List[float]
    timestamp: datetime
