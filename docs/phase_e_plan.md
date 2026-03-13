# PHASE-E — Live Trading Infrastructure

## Objective

Implement a production-capable live trading stack to run strategies in real-time,
connect to brokers, and enforce risk controls.

## Modules to implement

1 Market Data Feed
   - websocket feeds
   - historical data loader

2 Live Strategy Engine
   - real-time bar handling
   - strategy execution loop

3 Risk Engine
   - max position sizing
   - stop-loss rules
   - exposure limits

4 Order Router
   - order creation
   - broker routing

5 Broker Connectors
   - paper broker
   - real broker API

6 Portfolio Monitor
   - real-time equity
   - risk metrics

## Roadmap

- Add `traderoot/live/`, `traderoot/risk/`, `traderoot/brokers/`, `traderoot/data_feed/` placeholders.
- Implement `live_engine.py` with event loop integration and low-latency handling.
- Implement broker adapters starting with a `paper_broker` for safe testing.
- Integrate risk engine hooks into the order routing path.
