"""trade_core package: shared trading framework scaffolding.

Phase-A provides adapter shims that wrap existing project modules
to enable a gradual migration to `trade_core` without breaking
current behavior.
"""

__all__ = [
    'data_feed',
    'strategy_engine',
    'execution',
    'portfolio',
    'risk',
    'signals',
]
