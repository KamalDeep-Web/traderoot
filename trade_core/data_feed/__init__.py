"""Data feed adapters and interfaces for trade_core.

This package contains adapter shims that call into existing
`engine.feed_orchestrator` functions so the system remains
backward compatible while migration proceeds.
"""

from .feed_adapter import create_orchestrator, start_feed

__all__ = ['create_orchestrator', 'start_feed']
