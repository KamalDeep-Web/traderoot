"""Risk adapter shim for trade_core.

Exposes simple risk-check hooks that leverage the SystemGuard where possible.
Phase-A keeps checks non-destructive and advisory.
"""
from typing import Dict, Any, Optional
from loguru import logger

try:
    from core.system_guard import SystemGuard
except Exception:
    SystemGuard = None


def run_basic_risk_checks() -> Dict[str, Any]:
    """Run lightweight risk checks and return a summary dict.

    This function must be safe to run in CI and not alter system state.
    """
    summary = {'status': 'unknown', 'issues': []}
    try:
        if SystemGuard is None:
            summary['status'] = 'guard-missing'
            return summary
        mismatches = SystemGuard.check_file_integrity()
        if mismatches:
            summary['status'] = 'warnings'
            summary['issues'].append({'file_integrity_mismatches': list(mismatches.keys())})
        else:
            summary['status'] = 'ok'
        return summary
    except Exception as e:
        logger.warning('run_basic_risk_checks failed: {}', e)
        summary['status'] = 'error'
        summary['error'] = str(e)
        return summary


__all__ = ['run_basic_risk_checks']
