"""Portfolio adapter shim for trade_core.

Provides lightweight accessors into the ProjectBrain memory for portfolio
information (read-only during Phase-A).
"""
from typing import Any, Dict, Optional
from loguru import logger

try:
    from brain.project_brain import ProjectBrain
except Exception:
    ProjectBrain = None


def get_portfolio_snapshot() -> Optional[Dict[str, Any]]:
    """Return portfolio snapshot stored in project brain, if available."""
    if ProjectBrain is None:
        logger.debug('ProjectBrain not available')
        return None
    try:
        pb = ProjectBrain()
        brain = pb.load_project_brain() or {}
        return brain.get('modules', {}).get('portfolio', {})
    except Exception as e:
        logger.warning('get_portfolio_snapshot failed: {}', e)
        return None


__all__ = ['get_portfolio_snapshot']
