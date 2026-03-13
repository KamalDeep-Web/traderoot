"""Execution adapter shim for trade_core.

Phase-A adapter: provide a thin wrapper that exposes an execution API
while delegating to existing login helpers (`shared_lib.smartapi_login`)
and leaving real order flows unimplemented (non-breaking).
"""
from typing import Tuple, Optional, Dict, Any
try:
    from loguru import logger
except Exception:
    import logging
    logger = logging.getLogger("execution_adapter")

try:
    from shared_lib.smartapi_login import auto_login
except Exception:
    auto_login = None


def auto_login_wrapper() -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    """Perform auto-login via shared helper if available. Returns (smart_api, session).

    This does not perform any trading actions; it only obtains a session object.
    """
    if auto_login is None:
        logger.debug('auto_login helper not available')
        return None, None
    try:
        smart_api, session = auto_login()
        return smart_api, session
    except Exception as e:
        logger.warning('auto_login_wrapper failed: {}', e)
        return None, None


def place_order_placeholder(order: Dict[str, Any]) -> Dict[str, Any]:
    """Non-destructive placeholder for order placement used by adapters/tests.

    Returns a stubbed response to indicate the interface.
    """
    logger.debug('place_order_placeholder called: {}', order)
    return {'status': 'stub', 'order_id': None, 'detail': 'no-op in adapter'}


__all__ = ['auto_login_wrapper', 'place_order_placeholder']
