import sys
import json
from loguru import logger

sys.path.insert(0, r'D:/P. Dict/Mrket/Trade')

# Run non-destructive system health checks

def main():
    results = {}

    # 1. SystemGuard integrity check (non-updating)
    try:
        from core.system_guard import SystemGuard
        mismatches = SystemGuard.check_file_integrity()
        results['file_integrity_mismatches'] = list(mismatches.keys())
    except Exception as e:
        results['system_guard_error'] = str(e)

    # 2. trade_core imports
    imports_ok = []
    import_errors = {}
    adapters = [
        'trade_core.data_feed.feed_adapter',
        'trade_core.execution.execution_adapter',
        'trade_core.portfolio.portfolio_adapter',
        'trade_core.risk.risk_adapter',
        'trade_core.signals.signal_adapter',
    ]
    for a in adapters:
        try:
            __import__(a)
            imports_ok.append(a)
        except Exception as e:
            import_errors[a] = str(e)

    results['trade_core_imports_ok'] = imports_ok
    results['trade_core_import_errors'] = import_errors

    # 3. Adapter creation (do not start any network)
    adapter_status = {}
    try:
        from trade_core.data_feed.feed_adapter import create_orchestrator
        orch = create_orchestrator()
        adapter_status['orchestrator_created'] = orch is not None
    except Exception as e:
        adapter_status['orchestrator_error'] = str(e)

    try:
        from trade_core.execution.execution_adapter import auto_login_wrapper
        sa, sess = auto_login_wrapper()
        adapter_status['execution_login_available'] = sa is not None
    except Exception as e:
        adapter_status['execution_error'] = str(e)

    results['adapter_status'] = adapter_status

    # 4. Snapshot manager availability
    try:
        from core.snapshot_manager import list_snapshots, create_snapshot
        results['snapshot_api'] = True
    except Exception as e:
        results['snapshot_api_error'] = str(e)

    print('\nSYSTEM_HEALTH_CHECK_REPORT\n')
    print(json.dumps(results, indent=2))

    # Exit code: 0 if no import errors and system guard returned no fatal errors
    if import_errors or results.get('system_guard_error'):
        print('\nSYSTEM_HEALTH_CHECK: FAILED')
        raise SystemExit(2)
    print('\nSYSTEM_HEALTH_CHECK: OK')


if __name__ == '__main__':
    main()
