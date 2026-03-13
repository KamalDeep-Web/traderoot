from __future__ import annotations

from typing import Any, Dict, Optional, List, Tuple
from collections import deque, defaultdict
from datetime import datetime, time as dtime, timedelta
import math

from traderoot.strategies.base_strategy import BaseStrategy


class Strategy(BaseStrategy):
    """VWAP Momentum Strategy.

    Emits SignalEvent(s) via `generate_signal()`; does not place orders.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config=config)
        self.ema_fast_n = int(self.config.get("ema_fast", 5))
        self.ema_slow_n = int(self.config.get("ema_slow", 20))
        self.volume_spike_multiplier = float(self.config.get("volume_spike_multiplier", 2.0))
        self.target_pct = float(self.config.get("target_pct", 0.30))
        self.stop_loss_pct = float(self.config.get("stop_loss_pct", 0.15))
        self.time_exit = self.config.get("time_exit", "15:10")
        # multi-timeframe settings
        self.timeframes = [1, 5, 15, 30]  # minutes
        self.candles: Dict[int, Dict[str, deque]] = {tf: {} for tf in self.timeframes}
        self.candle_history_len = int(self.config.get("candle_history_len", 200))
        self.adx_period = int(self.config.get("adx_period", 14))
        self.atr_period = int(self.config.get("atr_period", 14))
        self.orb_minutes = int(self.config.get("orb_minutes", 15))
        self.adx_threshold = float(self.config.get("adx_threshold", 20.0))
        self.atr_multiplier = float(self.config.get("atr_multiplier", 1.5))
        self.reward_multiplier = float(self.config.get("reward_multiplier", 2.0))

        # internal state per symbol
        self._prices: Dict[str, deque] = {}
        self._vols: Dict[str, deque] = {}
        self._vwap_num: Dict[str, float] = {}
        self._vwap_den: Dict[str, float] = {}
        self._ema_fast: Dict[str, Optional[float]] = {}
        self._ema_slow: Dict[str, Optional[float]] = {}
        self._open_trades: Dict[str, Dict[str, Any]] = {}
        # opening range per symbol (track first N minutes of session)
        self._opening_range: Dict[str, Dict[str, float]] = {}

    def _update_indicators(self, symbol: str, price: float, volume: Optional[float]) -> None:
        # volume fallback
        vol = float(volume) if volume is not None else 1.0

        # VWAP numerator/denominator
        self._vwap_num[symbol] = self._vwap_num.get(symbol, 0.0) + price * vol
        self._vwap_den[symbol] = self._vwap_den.get(symbol, 0.0) + vol

        # simple EMA update
        # fast EMA
        prev_f = self._ema_fast.get(symbol)
        alpha_f = 2.0 / (self.ema_fast_n + 1.0)
        self._ema_fast[symbol] = price if prev_f is None else (price * alpha_f + prev_f * (1 - alpha_f))
        # slow EMA
        prev_s = self._ema_slow.get(symbol)
        alpha_s = 2.0 / (self.ema_slow_n + 1.0)
        self._ema_slow[symbol] = price if prev_s is None else (price * alpha_s + prev_s * (1 - alpha_s))

        # rolling volumes for spike detection
        dqv = self._vols.get(symbol)
        if dqv is None:
            dqv = deque(maxlen=50)
            self._vols[symbol] = dqv
        dqv.append(vol)

    def _get_vwap(self, symbol: str) -> Optional[float]:
        den = self._vwap_den.get(symbol, 0.0)
        if den <= 0.0:
            return None
        return self._vwap_num.get(symbol, 0.0) / den

    # --- multi-timeframe candle aggregation and indicators ---
    def _floor_dt(self, dt: datetime, minutes: int) -> datetime:
        # floor dt to timeframe start
        discard = (dt.minute % minutes)
        floored = dt.replace(second=0, microsecond=0) - timedelta(minutes=discard)
        return floored

    def _add_tick_to_candles(self, symbol: str, price: float, volume: float, ts: datetime) -> None:
        for tf in self.timeframes:
            cset = self.candles.get(tf)
            if cset is None:
                cset = {}
                self.candles[tf] = cset
            dq = cset.get(symbol)
            period_start = self._floor_dt(ts, tf)
            if dq is None:
                dq = deque(maxlen=self.candle_history_len)
                cset[symbol] = dq
            # if last candle matches period_start, update it, else append
            if dq and dq[-1][0] == period_start:
                o, h, l, c, v = dq[-1]
                h = max(h, price)
                l = min(l, price)
                c = price
                v = v + volume
                dq[-1] = (o, h, l, c, v)
            else:
                # new candle
                dq.append((period_start, price, price, price, price, volume) if False else (period_start, price, price, price, price, volume))

    def _get_close_series(self, symbol: str, tf: int) -> List[float]:
        dq = self.candles.get(tf, {}).get(symbol)
        if not dq:
            return []
        # each candle tuple may be (period_start, open, high, low, close, volume)
        return [t[4] if len(t) > 4 else t[3] for t in dq]

    def _compute_atr(self, symbol: str, tf: int, period: int = None) -> Optional[float]:
        if period is None:
            period = self.atr_period
        dq = self.candles.get(tf, {}).get(symbol)
        if not dq or len(dq) < period + 1:
            return None
        trs = []
        prev_close = None
        # interpret candles as (start, o, h, l, c, v) or (start, o, h, l, c)
        for t in list(dq)[-period - 1:]:
            if len(t) >= 5:
                o = t[1]
                h = t[2]
                l = t[3]
                c = t[4]
            else:
                continue
            if prev_close is None:
                prev_close = c
                continue
            tr = max(h - l, abs(h - prev_close), abs(l - prev_close))
            trs.append(tr)
            prev_close = c
        if not trs:
            return None
        return sum(trs[-period:]) / len(trs[-period:])

    def _simple_adx(self, symbol: str, tf: int, period: int = None) -> Optional[float]:
        # lightweight ADX approximation using +DM/-DM smoothed
        if period is None:
            period = self.adx_period
        dq = self.candles.get(tf, {}).get(symbol)
        if not dq or len(dq) < period + 2:
            return None
        plus_dm = []
        minus_dm = []
        trs = []
        prev = None
        for t in list(dq)[-period - 1:]:
            if len(t) >= 5:
                h = t[2]
                l = t[3]
                c = t[4]
            else:
                continue
            if prev is None:
                prev = (h, l, c)
                continue
            ph, pl, pc = prev
            up = h - ph
            down = pl - l
            pdm = up if up > down and up > 0 else 0.0
            mdm = down if down > up and down > 0 else 0.0
            tr = max(h - l, abs(h - pc), abs(l - pc))
            plus_dm.append(pdm)
            minus_dm.append(mdm)
            trs.append(tr)
            prev = (h, l, c)
        if not trs:
            return None
        # smooth simple average
        atr = sum(trs[-period:]) / len(trs[-period:])
        if atr == 0:
            return None
        p_di = 100.0 * (sum(plus_dm[-period:]) / atr) / period
        m_di = 100.0 * (sum(minus_dm[-period:]) / atr) / period
        dx = abs(p_di - m_di) / (p_di + m_di + 1e-9) * 100.0
        # ADX as smoothed DX
        return float(dx)

    def _volume_spike_tf(self, symbol: str, tf: int, current_vol: float) -> bool:
        dq = self.candles.get(tf, {}).get(symbol)
        if not dq or len(dq) < 5:
            return False
        vols = [t[5] if len(t) > 5 else 0.0 for t in dq]
        avg = sum(vols[-20:]) / len(vols[-20:])
        return current_vol > avg * self.volume_spike_multiplier

    def _compute_pivots(self, symbol: str) -> Optional[Dict[str, float]]:
        # compute daily pivot using 30m candles (approx previous session)
        dq = self.candles.get(30, {}).get(symbol)
        if not dq or len(dq) < 3:
            return None
        # use last closed candle as 'previous' reference
        last = dq[-1]
        if len(last) < 5:
            return None
        close = last[4]
        highs = [t[2] for t in dq[-10:]]
        lows = [t[3] for t in dq[-10:]]
        high = max(highs) if highs else last[2]
        low = min(lows) if lows else last[3]
        pivot = (high + low + close) / 3.0
        r1 = 2 * pivot - low
        s1 = 2 * pivot - high
        r2 = pivot + (high - low)
        s2 = pivot - (high - low)
        r3 = high + 2 * (pivot - low)
        s3 = low - 2 * (high - pivot)
        return {"pivot": pivot, "R1": r1, "R2": r2, "R3": r3, "S1": s1, "S2": s2, "S3": s3}

    def _volume_spike(self, symbol: str, current_vol: float) -> bool:
        dqv = self._vols.get(symbol, None)
        if not dqv or len(dqv) < 5:
            return False
        avg = sum(dqv) / len(dqv)
        return current_vol > avg * self.volume_spike_multiplier

    def on_market_data(self, event: Any) -> Optional[Dict[str, Any]]:
        # event expected to have .symbol, .price, optional .volume
        symbol = getattr(event, "symbol", None)
        price = getattr(event, "price", None)
        vol = getattr(event, "volume", None) if hasattr(event, "volume") else None
        if symbol is None or price is None:
            return None
        # update basic indicators (VWAP, tick EMAs)
        self._update_indicators(symbol, float(price), vol)
        vwap = self._get_vwap(symbol)

        # update multi-timeframe candles
        cur_vol = float(vol) if vol is not None else 1.0
        now = getattr(event, "timestamp", datetime.utcnow())
        if not isinstance(now, datetime):
            now = datetime.utcnow()
        try:
            self._add_tick_to_candles(symbol, float(price), cur_vol, now)
        except Exception:
            pass

        # compute indicator confirmations across timeframes
        confirmations = 0
        reasons: List[str] = []

        # 1m trigger: price vs vwap or EMA crossover
        ema5 = self._ema_fast.get(symbol)
        ema20 = self._ema_slow.get(symbol)
        tf1_trigger = False
        if vwap is not None and ema5 is not None and ema20 is not None:
            if price > vwap and ema5 > ema20 and self._volume_spike(symbol, cur_vol):
                tf1_trigger = True
            if price < vwap and ema5 < ema20 and self._volume_spike(symbol, cur_vol):
                tf1_trigger = True
        if tf1_trigger:
            confirmations += 1
            reasons.append("1m_trigger")

        # 5m momentum confirmation
        tf5_ema_fast = None
        tf5_ema_slow = None
        closes5 = self._get_close_series(symbol, 5)
        if len(closes5) >= max(self.ema_fast_n, self.ema_slow_n):
            # simple EMA on closes
            def simple_ema(series: List[float], n: int) -> float:
                alpha = 2.0 / (n + 1)
                prev = series[0]
                for v in series[1:]:
                    prev = v * alpha + prev * (1 - alpha)
                return prev

            tf5_ema_fast = simple_ema(closes5[-min(len(closes5), max(5, self.ema_fast_n)):], self.ema_fast_n)
            tf5_ema_slow = simple_ema(closes5[-min(len(closes5), max(20, self.ema_slow_n)):], self.ema_slow_n)
            if tf5_ema_fast is not None and tf5_ema_slow is not None and tf5_ema_fast > tf5_ema_slow:
                confirmations += 1
                reasons.append("5m_momentum")

        # 15m trend direction
        closes15 = self._get_close_series(symbol, 15)
        if len(closes15) >= max(self.ema_fast_n, self.ema_slow_n):
            tf15_ema_fast = simple_ema(closes15[-min(len(closes15), max(5, self.ema_fast_n)):], self.ema_fast_n)
            tf15_ema_slow = simple_ema(closes15[-min(len(closes15), max(20, self.ema_slow_n)):], self.ema_slow_n)
            if tf15_ema_fast is not None and tf15_ema_slow is not None and tf15_ema_fast > tf15_ema_slow:
                confirmations += 1
                reasons.append("15m_trend")

        # 30m macro ADX bias
        adx30 = self._simple_adx(symbol, 30)
        if adx30 is not None and adx30 >= self.adx_threshold:
            confirmations += 1
            reasons.append("30m_adx")

        # opening range breakout (first orb_minutes of session)
        try:
            day = now.date()
            or_key = f"{symbol}_{day.isoformat()}"
            orb = self._opening_range.get(or_key)
            # build opening range from 1m candles first orb_minutes
            if orb is None:
                # attempt to compute from 1m candles
                c1 = self.candles.get(1, {}).get(symbol, None)
                if c1 and len(c1) >= self.orb_minutes:
                    first_n = list(c1)[: self.orb_minutes]
                    highs = [t[2] for t in first_n]
                    lows = [t[3] for t in first_n]
                    self._opening_range[or_key] = {"high": max(highs), "low": min(lows)}
                    orb = self._opening_range.get(or_key)
            if orb is not None:
                if price > orb.get("high"):
                    confirmations += 1
                    reasons.append("orb_breakout_high")
                if price < orb.get("low"):
                    confirmations += 1
                    reasons.append("orb_breakout_low")
        except Exception:
            pass

        # require at least 3 confirmations (configurable) for suggestion
        min_conf = int(self.config.get("min_confirmations", 3))
        if confirmations < min_conf:
            return None

        # compute ATR for stop distance prefer 5m then 15m
        atr = self._compute_atr(symbol, 5) or self._compute_atr(symbol, 15) or 0.0
        # simple volatility proxy (use 30m ATR as VIX-like signal)
        long_atr = self._compute_atr(symbol, 30) or atr or 0.0
        vol_index = 1.0
        try:
            if atr and atr > 0:
                vol_index = long_atr / (atr + 1e-9)
        except Exception:
            vol_index = 1.0
        # clamp and normalize vol factor so stops/targets adjust sensibly
        vol_factor = max(0.5, min(2.0, vol_index))
        if atr is None:
            atr = 0.0

        # compute entry only; all stop/target/risk calculations are handled by RiskManager
        side = "BUY"
        if vwap is not None and price < vwap:
            side = "SELL"
        entry_price = float(price)

        # minimal strategy signal payload — RiskManager will enrich with SL/TP/RR/confidence
        signal = {
            "symbol": symbol,
            "side": side,
            "entry_price": entry_price,
            "strategy_name": "vwap_momentum",
            "timestamp": now,
        }

        # emit minimal signal and return it
        self.generate_signal(signal)
        return signal
