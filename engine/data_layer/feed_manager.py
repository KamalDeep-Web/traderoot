"""Feed manager: receives normalized ticks from the feed orchestrator.

This is a minimal implementation used by the orchestrator. Replace
`process_tick` with your production logic (persistence, aggregation,
strategy hooks, etc.).
"""
from loguru import logger


def process_tick(token: str, tick_data: dict):
    """Handle an incoming tick.

    Args:
        token: symbol token as string
        tick_data: dict containing timestamp, ltp, volume and raw payload
    """
    # Minimal behavior: log and return True
    logger.info(f"process_tick token={token} ltp={tick_data.get('ltp')} volume={tick_data.get('volume')}")
    return True
