import sys
sys.path.insert(0, r'D:/P. Dict/Mrket/Trade')

print('Testing trade_core import paths...')

errors = []
try:
    from trade_core.data_feed import feed_adapter
    print('import: trade_core.data_feed.feed_adapter OK')
except Exception as e:
    errors.append(('trade_core.data_feed.feed_adapter', str(e)))

try:
    from trade_core.strategy_engine import __name__ as _
    print('import: trade_core.strategy_engine OK')
except Exception as e:
    errors.append(('trade_core.strategy_engine', str(e)))

try:
    from trade_core.execution import __name__ as _
    print('import: trade_core.execution OK')
except Exception as e:
    errors.append(('trade_core.execution', str(e)))

try:
    # instantiate adapter orchestrator but do not start websocket
    adapter = feed_adapter.create_orchestrator()
    print('adapter.orchestrator present:', adapter is not None)
except Exception as e:
    errors.append(('create_orchestrator', str(e)))

if errors:
    print('\nIMPORT_ERRORS:')
    for name, msg in errors:
        print('-', name, msg)
    raise SystemExit(2)

print('\nAll trade_core import checks passed.')
