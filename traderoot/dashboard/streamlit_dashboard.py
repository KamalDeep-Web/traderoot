from __future__ import annotations

import json
import threading
import time
import queue
from typing import Dict, List, Any

import streamlit as st

from traderoot.config.config_loader import load_config


def _tail_file(path: str, out_q: "queue.Queue[dict]") -> None:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            # go to end
            fh.seek(0, 2)
            while True:
                line = fh.readline()
                if not line:
                    time.sleep(0.5)
                    continue
                try:
                    rec = json.loads(line)
                    out_q.put(rec)
                except Exception:
                    continue
    except Exception:
        return


def _ensure_background_tailer(path: str) -> "queue.Queue[dict]":
    # decide whether to use websocket bridge or file tailing based on config
    cfg = load_config()
    try:
        ws_cfg = getattr(getattr(cfg, "dashboard", None), "websocket", None)
        use_ws = bool(getattr(ws_cfg, "enabled", False)) if ws_cfg is not None else False
        ws_host = getattr(ws_cfg, "host", "localhost") if ws_cfg is not None else "localhost"
        ws_port = int(getattr(ws_cfg, "port", 8765)) if ws_cfg is not None else 8765
    except Exception:
        use_ws = False
        ws_host = "localhost"
        ws_port = 8765

    if "_dashboard_q" not in st.session_state:
        st.session_state._dashboard_q = queue.Queue()
        # outgoing queue for commands to dashboard bridge
        st.session_state._dashboard_out_q = queue.Queue()

        if use_ws:
            # start websocket client in background thread
            try:
                import websockets
                def _ws_client_loop(uri: str, in_q: "queue.Queue[dict]", out_q: "queue.Queue[dict]"):
                    import asyncio

                    async def _run():
                        try:
                            async with websockets.connect(uri) as ws:
                                # spawn receiver and sender coroutines
                                async def _recv():
                                    async for msg in ws:
                                        try:
                                            rec = json.loads(msg)
                                            in_q.put(rec)
                                        except Exception:
                                            continue

                                async def _send():
                                    # periodically check out_q for messages to send
                                    while True:
                                        try:
                                            cmd = out_q.get_nowait()
                                        except Exception:
                                            await asyncio.sleep(0.2)
                                            continue
                                        try:
                                            await ws.send(json.dumps(cmd, default=str, ensure_ascii=False))
                                        except Exception:
                                            pass

                                await asyncio.gather(_recv(), _send())
                        except Exception:
                            return

                    loop = asyncio.new_event_loop()
                    try:
                        loop.run_until_complete(_run())
                    finally:
                        try:
                            loop.close()
                        except Exception:
                            pass

                uri = f"ws://{ws_host}:{ws_port}"
                t = threading.Thread(target=_ws_client_loop, args=(uri, st.session_state._dashboard_q, st.session_state._dashboard_out_q), daemon=True)
                t.start()
            except Exception:
                # fallback to file tailing
                t = threading.Thread(target=_tail_file, args=(path, st.session_state._dashboard_q), daemon=True)
                t.start()
        else:
            t = threading.Thread(target=_tail_file, args=(path, st.session_state._dashboard_q), daemon=True)
            t.start()

    return st.session_state._dashboard_q


def run_streamlit() -> None:
    cfg = load_config()
    path = getattr(cfg, "event_store", None)
    ev_path = None
    try:
        ev_path = cfg.event_store.path
    except Exception:
        ev_path = "data/events.log"
    # fallback to trade logger if event store does not exist
    try:
        import os

        if not os.path.exists(ev_path):
            alt = "logs/trades.jsonl"
            if os.path.exists(alt):
                ev_path = alt
    except Exception:
        pass

    st.set_page_config(page_title="Traderoot Live Dashboard", layout="wide")
    st.title("Traderoot — Live Dashboard")

    q = _ensure_background_tailer(ev_path)

    # initialize session state structures
    if "prices" not in st.session_state:
        st.session_state.prices: Dict[str, List[float]] = {}
    if "signals" not in st.session_state:
        st.session_state.signals: List[dict] = []
    if "orders" not in st.session_state:
        st.session_state.orders: List[dict] = []
    if "fills" not in st.session_state:
        st.session_state.fills: List[dict] = []
    if "suggestions" not in st.session_state:
        st.session_state.suggestions: List[dict] = []
    if "missed_trades" not in st.session_state:
        st.session_state.missed_trades: List[dict] = []
    if "positions" not in st.session_state:
        st.session_state.positions: Dict[str, float] = {}
    if "cash" not in st.session_state:
        st.session_state.cash: float = 100000.0

    # drain available events
    while not q.empty():
        rec = q.get_nowait()
        # support multiple serialization formats: {"event_type":..., "payload":...}
        # and legacy trade logger JSONL which uses "_type" and fields at top-level
        etype = rec.get("event_type") or rec.get("_type")
        payload = rec.get("payload") or rec
        ts = rec.get("timestamp") or rec.get("_ts")
        if etype == "MarketDataEvent":
            symbol = payload.get("symbol") if isinstance(payload, dict) else None
            price = payload.get("price") if isinstance(payload, dict) else None
            if symbol and price is not None:
                st.session_state.prices.setdefault(symbol, []).append(float(price))
        elif etype == "SignalEvent":
            st.session_state.signals.insert(0, {"timestamp": ts, "payload": payload})
            # keep recent
            st.session_state.signals = st.session_state.signals[:50]
        elif etype == "OrderEvent":
            st.session_state.orders.insert(0, {"timestamp": ts, "payload": payload})
            st.session_state.orders = st.session_state.orders[:100]
        elif etype == "FillEvent":
            st.session_state.fills.insert(0, {"timestamp": ts, "payload": payload})
            st.session_state.fills = st.session_state.fills[:200]
            # update positions/cash naive: assume filled quantity and price
            try:
                p = payload if isinstance(payload, dict) else {}
                sym = p.get("symbol")
                qty = float(p.get("quantity", p.get("filled_qty", 0.0)))
                price = float(p.get("price", p.get("fill_price", 0.0)))
                side = p.get("side", "BUY")
                if side and sym:
                    # BUY increases position, SELL decreases
                    pos = st.session_state.positions.get(sym, 0.0)
                    if side.upper() == "BUY":
                        pos += qty
                        st.session_state.cash -= qty * price
                    else:
                        pos -= qty
                        st.session_state.cash += qty * price
                    st.session_state.positions[sym] = pos
            except Exception:
                pass
        else:
            # capture TradeSuggestionEvent (from websocket bridge or event store)
            if etype == "TradeSuggestionEvent":
                # normalize fields
                try:
                    s = {
                        "timestamp": ts,
                        "symbol": payload.get("symbol"),
                        "side": payload.get("side"),
                        "entry_price": payload.get("entry_price"),
                        "stop_loss": payload.get("stop_loss"),
                        "target_price": payload.get("target_price"),
                        "risk_reward_ratio": payload.get("risk_reward_ratio"),
                        "strategy_confidence": payload.get("strategy_confidence"),
                        "valid_until": payload.get("valid_until"),
                        "strategy_name": payload.get("strategy_name"),
                        "raw": payload,
                    }
                    st.session_state.suggestions.insert(0, s)
                    st.session_state.suggestions = st.session_state.suggestions[:200]
                except Exception:
                    pass
            elif etype == "MissedTradeEvent":
                try:
                    m = {
                        "timestamp": ts,
                        "symbol": payload.get("symbol"),
                        "entry_price": payload.get("entry_price"),
                        "reason": payload.get("reason"),
                        "strategy_name": payload.get("strategy_name"),
                        "raw": payload,
                    }
                    st.session_state.missed_trades.insert(0, m)
                    st.session_state.missed_trades = st.session_state.missed_trades[:200]
                except Exception:
                    pass
            else:
                # generic events can be ignored or added to a stream
            pass

    # Layout
    price_col, signals_col = st.columns([3, 1])

    with price_col:
        st.subheader("Live Price Chart")
        # show first symbol's prices
        if st.session_state.prices:
            sym = next(iter(st.session_state.prices.keys()))
            st.line_chart(st.session_state.prices[sym])
        else:
            st.info("Waiting for MarketDataEvent...")

    with signals_col:
        st.subheader("Latest Signals")
        st.table(st.session_state.signals[:10])

    # Trade Suggestions Panel
    with signals_col:
        st.subheader("Trade Suggestions")
        if st.session_state.suggestions:
            # render table with execute buttons
            for i, s in enumerate(st.session_state.suggestions[:50]):
                cols = st.columns([1, 1, 1, 1, 1, 1, 1, 1])
                try:
                    cols[0].write(s.get("symbol"))
                    cols[1].write(s.get("side"))
                    cols[2].write(s.get("entry_price"))
                    cols[3].write(s.get("stop_loss"))
                    cols[4].write(s.get("target_price"))
                    cols[5].write(s.get("risk_reward_ratio"))
                    conf = s.get("strategy_confidence") or 0.0
                    # color by confidence
                    color = "black"
                    try:
                        c = float(conf)
                        if c >= 0.8:
                            color = "green"
                        elif c >= 0.65:
                            color = "orange"
                        else:
                            color = "red"
                    except Exception:
                        pass
                    cols[6].markdown(f"<span style='color:{color}'> {conf:.2f} </span>", unsafe_allow_html=True)
                    cols[7].write(s.get("strategy_name"))
                    # execute button
                    exec_key = f"exec_{i}"
                    if cols[7].button("Execute", key=exec_key):
                        # build order payload
                        order = {
                            "symbol": s.get("symbol"),
                            "side": s.get("side"),
                            "quantity": s.get("raw", {}).get("quantity", 1),
                            "price": s.get("entry_price"),
                            "stop_loss": s.get("stop_loss"),
                            "target_price": s.get("target_price"),
                            "strategy": s.get("strategy_name"),
                            "origin": "manual_user",
                        }
                        # send execute command via websocket out queue when available
                        try:
                            st.session_state._dashboard_out_q.put({"action": "execute_order", "order": order})
                            st.success(f"Execute request sent for {s.get('symbol')} {s.get('side')}")
                        except Exception:
                            st.error("Unable to send execute request (no websocket)")
                except Exception:
                    continue
        else:
            st.info("No trade suggestions yet")

    orders_col, fills_col = st.columns(2)
    with orders_col:
        st.subheader("Orders")
        st.table(st.session_state.orders[:20])

    with fills_col:
        st.subheader("Fills / Trades")
        st.table(st.session_state.fills[:20])

    st.subheader("Portfolio")
    st.write({"cash": st.session_state.cash, "positions": st.session_state.positions})

    st.subheader("Event Stream (recent)")
    # show a small stream of latest events (mix signals/orders/fills)
    stream_preview = []
    for s in st.session_state.signals[:10]:
        stream_preview.append({"event": "SignalEvent", "ts": s.get("timestamp"), "payload": s.get("payload")})
    for f in st.session_state.fills[:10]:
        stream_preview.append({"event": "FillEvent", "ts": f.get("timestamp"), "payload": f.get("payload")})
    for o in st.session_state.orders[:10]:
        stream_preview.append({"event": "OrderEvent", "ts": o.get("timestamp"), "payload": o.get("payload")})

    st.table(stream_preview[:50])

    st.caption(f"Tailing event store: {ev_path}")

    # Missed Trades Panel
    st.subheader("Missed Trades")
    if st.session_state.missed_trades:
        st.table(st.session_state.missed_trades[:50])
    else:
        st.info("No missed trades detected yet")

    # Generated Files Explorer
    st.subheader("Generated Files Explorer")
    base_dirs = ["logs", "data", "config", "reports"]
    files = []
    import os

    for d in base_dirs:
        p = os.path.join(os.getcwd(), d)
        if os.path.exists(p) and os.path.isdir(p):
            for fname in os.listdir(p):
                fp = os.path.join(p, fname)
                files.append({"dir": d, "name": fname, "path": fp})

    if files:
        sel = st.selectbox("Select file to preview", [f"{f['dir']}/{f['name']}" for f in files])
        chosen = next((f for f in files if f"{f['dir']}/{f['name']}" == sel), None)
        if chosen:
            try:
                with open(chosen["path"], "r", encoding="utf-8") as fh:
                    content = fh.read()
            except Exception:
                content = "(unable to read file)"
            st.download_button("Download file", data=content, file_name=chosen["name"])
            st.text_area("Preview", value=content[:10000], height=300)
    else:
        st.info("No generated files found in logs/, data/, config/, reports/")
