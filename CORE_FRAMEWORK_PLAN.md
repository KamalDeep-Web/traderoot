# Core Framework Plan — `trade_core`

Goal: extract shared infrastructure and trading primitives into a small, well-defined framework package `trade_core/` that is independent of specific brokers and strategies.

## Proposed top-level layout

trade_core/
  - data_feed/         # feed adapters + websocket clients + feed normalizers
  - persistence/       # time-series storage (candles), snapshots, checkpoints
  - strategies/        # lightweight strategy API + lifecycle
  - execution/         # execution adapters (smartapi adapter + interfaces)
  - portfolio/         # positions, pnl, allocations
  - risk/              # rules, limits, checks
  - signals/           # common signal helpers
  - utils/             # shared utilities (time, metrics, serialization)


## Mapping of existing modules to trade_core

- `engine/data_layer/instrument_resolver.py` -> move into `trade_core/data_feed/` as `instrument_registry.py` (broker-agnostic registry loader)
- `engine/feed_orchestrator.py` -> split: connection & subscription logic into `trade_core/data_feed/orchestrator.py`, leaving project-level orchestration in `projects/` entry points
- `engine/data_layer/feed_manager.py` -> `trade_core/data_feed/feed_manager.py` (standard tick handler interface)
- `brain/project_brain.py` and `brain/memory_manager.py` -> `trade_core/persistence/` (move memory helpers and provide abstract storage interface)
- `core/*` safety modules -> remain in `core/` but depend on `trade_core.utils` for common helpers
- `scripts/build_code_index.py` -> `trade_core/utils/code_index.py` (optional)


## API Contracts / Interfaces

Design minimal interfaces to reduce coupling:

- Feed client interface:
  - connect(), subscribe(token_list), on_tick(callback)

- Execution adapter interface:
  - place_order(order), modify_order(id, params), cancel_order(id), get_order_status(id)

- Strategy lifecycle:
  - initialize(context), on_tick(tick), on_candle(candle), on_order_update(order)

- Persistence interface:
  - save_state(key, obj), load_state(key), append_timeseries(series_name, record)


## Migration Approach (Phased)

1. Create `trade_core/` package with pure interfaces and adapters that wrap existing code (no removals).
2. Update imports in `engine/` to use `trade_core` adapters (adapter pattern) — keep old modules as facades.
3. Gradually move logic files (resolver, feed_manager, memory_manager) into `trade_core/` and add tests.
4. Add CI checks to ensure backward compatibility.


### Adapter Approach — Phase A Implementation

To make migration non-breaking, Phase A introduces adapter shims under
`trade_core/` that import and delegate to existing modules. These adapters
provide the future `trade_core` API surface while leaving current paths
(`engine/`, `brain/`, etc.) intact. This allows incremental refactoring:

- Add `trade_core/data_feed/feed_adapter.py` which wraps `engine.feed_orchestrator`.
- Add `trade_core/persistence/*` wrappers that call into `brain.project_brain`.
- Applications and scripts can `import trade_core.data_feed` immediately; the
  underlying implementation remains the original engine until moved.

Migration steps for adapters:

1. Scaffold `trade_core` packages and adapters (non-breaking).
2. Update internal services to import from `trade_core` where convenient.
3. Gradually move implementation into `trade_core` modules and replace
   adapters with direct implementations once validated.

This Phase-A adapter approach is implemented in the repository: see
`trade_core/data_feed/feed_adapter.py` which exposes `create_orchestrator`
and `start_feed()` wrappers that delegate to `engine.feed_orchestrator`.



## Backward Compatibility

Keep facades in their current locations that import and call into `trade_core` during a transition period. Provide deprecation warnings and a compatibility shim for external scripts.


## Testing & Acceptance

- Unit tests for feed adapter, execution adapter (mocked), persistence layer, and strategy lifecycles.
- Integration smoke test: start pipeline with a small subset of tokens in sandbox mode, ensure no live orders.
