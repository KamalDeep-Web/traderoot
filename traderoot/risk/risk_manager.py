"""RiskManager that subscribes to SignalEvent and enforces simple rules.

If an order violates rules it publishes `RiskRejectEvent`, otherwise it
publishes `OrderEvent` so downstream OrderRouter handles execution.
"""
from __future__ import annotations

from typing import Any, Dict, Optional
from datetime import date, datetime
import logging

from traderoot.events.events import SignalEvent, OrderEvent, RiskRejectEvent
from traderoot.risk.position_limits import PositionLimits
from traderoot.risk.daily_loss_guard import DailyLossGuard
from traderoot.config.config_loader import load_config


class RiskManager:
    def __init__(self, settings: Any | None = None) -> None:
        cfg = settings or load_config()
        r = getattr(cfg, "risk", None)
        self.max_position_size = float(getattr(r, "max_position_size", None)) if r is not None and getattr(r, "max_position_size", None) is not None else None
        self.max_trades_per_day = int(getattr(r, "max_trades_per_day", 0)) if r is not None else 0
        self.max_capital_exposure = float(getattr(r, "max_capital_exposure", None)) if r is not None and getattr(r, "max_capital_exposure", None) is not None else None
        self.max_daily_loss = float(getattr(r, "max_daily_loss", None)) if r is not None and getattr(r, "max_daily_loss", None) is not None else None

        self.limits = PositionLimits(max_position_size=self.max_position_size, max_portfolio_exposure=self.max_capital_exposure)
        self.daily_guard = DailyLossGuard(max_daily_loss=self.max_daily_loss)

        # tracking trades per day
        self._trades_today_date = date.today()
        self._trades_today = 0

        # optional callables to obtain state
        self.get_position = None
        self.get_portfolio_equity = None
        self.event_bus = None
        self._last_equity: Optional[float] = None
        self._logger = logging.getLogger("traderoot.risk")
        try:
            self._logger.info("RiskManager config", extra={"max_trades_per_day": self.max_trades_per_day, "max_position_size": self.max_position_size, "max_capital_exposure": self.max_capital_exposure, "max_daily_loss": self.max_daily_loss})
        except Exception:
            pass

    def _reset_daily_counters_if_needed(self) -> None:
        if date.today() != self._trades_today_date:
            self._trades_today_date = date.today()
            self._trades_today = 0

    def _reject(self, order: Dict[str, Any], reason: str) -> None:
        try:
            evt = RiskRejectEvent(order=order, reason=reason, symbol=order.get("symbol"), strategy=order.get("strategy"), timestamp=datetime.utcnow())
            try:
                self._logger.warning("trade rejected", extra={"symbol": evt.symbol, "strategy": evt.strategy, "reason": reason})
            except Exception:
                pass
            self.event_bus.publish(evt)
        except Exception:
            pass

    def _accept(self, order: Dict[str, Any]) -> None:
        try:
            try:
                self._logger.info("signal approved", extra={"symbol": order.get("symbol"), "strategy": order.get("strategy")})
            except Exception:
                pass
            # Instead of automatically publishing an OrderEvent, publish a
            # TradeSuggestionEvent so operators review/confirm trades manually.
            try:
                from traderoot.events.events import TradeSuggestionEvent
                # scoring engine
                try:
                    from traderoot.strategies.trade_scoring_engine import score_order
                except Exception:
                    score_order = None

                ts = None
                try:
                    # attempt to extract a canonical entry price
                    ts = float(order.get("price", order.get("limit_price", 0.0)) or 0.0)
                except Exception:
                    ts = 0.0

                # compute ATR-based stop if missing
                stop = order.get("stop_loss")
                try:
                    if stop is None:
                        atr = float(order.get("atr") or 0.0)
                        mul = float(order.get("atr_multiplier") or 1.5)
                        if atr and ts:
                            if str(order.get("side", "BUY")).upper() == "BUY":
                                stop = float(ts) - (atr * mul)
                            else:
                                stop = float(ts) + (atr * mul)
                except Exception:
                    stop = order.get("stop_loss")

                # compute target if missing using adaptive reward multiplier
                target = order.get("target_price")
                rr = order.get("risk_reward_ratio")
                try:
                    if target is None:
                        # determine reward multiplier based on volatility proxy
                        vol = float(order.get("volatility_proxy") or order.get("volatility", 0.0) or 0.0)
                        if vol <= 0:
                            reward = float(order.get("reward_multiplier") or 2.0)
                        else:
                            # high volatility -> smaller reward, low volatility -> larger reward
                            reward = 2.0 if vol < 1.0 else 1.6
                        # fallback ensure >=1.5
                        if reward < 1.5:
                            reward = 1.5
                        if stop is not None and ts:
                            risk_dist = abs(float(ts) - float(stop))
                            if str(order.get("side", "BUY")).upper() == "BUY":
                                target = float(ts) + (risk_dist * reward)
                            else:
                                target = float(ts) - (risk_dist * reward)
                            rr = reward
                except Exception:
                    target = order.get("target_price")

                # compute final risk_reward_ratio if still missing
                try:
                    if rr is None and stop is not None and target is not None and ts is not None:
                        risk = abs(float(ts) - float(stop))
                        reward = abs(float(target) - float(ts))
                        rr = (reward / risk) if risk > 0 else None
                except Exception:
                    rr = order.get("risk_reward_ratio")

                # Ensure stop/target/rr exist even when ATR not available
                try:
                    if stop is None and ts:
                        # use percentage buffer if ATR missing
                        pct = float(order.get("default_stop_pct", 0.005))
                        if str(order.get("side", "BUY")).upper() == "BUY":
                            stop = float(ts) - (abs(float(ts)) * pct)
                        else:
                            stop = float(ts) + (abs(float(ts)) * pct)
                    if target is None and stop is not None and ts:
                        # use rr if available else default 2.0
                        reward_multiplier = float(rr or order.get("reward_multiplier") or 2.0)
                        risk_dist = abs(float(ts) - float(stop))
                        if str(order.get("side", "BUY")).upper() == "BUY":
                            target = float(ts) + (risk_dist * reward_multiplier)
                        else:
                            target = float(ts) - (risk_dist * reward_multiplier)
                        rr = reward_multiplier
                except Exception:
                    pass

                # compute score/confidence
                conf = order.get("strategy_confidence")
                try:
                    if conf is None and score_order is not None:
                        sc = score_order(order)
                        conf = float(sc) / 100.0
                except Exception:
                    conf = order.get("strategy_confidence")

                # compute conditional valid_until: derive a time window from volatility/atr
                valid_until = order.get("valid_until")
                try:
                    from datetime import datetime, timedelta

                    if valid_until is None:
                        atr = float(order.get("atr") or 0.0)
                        # base minutes: smaller ATR -> longer validity, larger ATR -> shorter
                        if atr and atr > 0:
                            mins = max(5, int(60 / (atr if atr > 0 else 1)))
                            # clamp
                            mins = min(240, max(5, mins))
                        else:
                            mins = 30
                        valid_until = datetime.utcnow() + timedelta(minutes=mins)
                except Exception:
                    valid_until = order.get("valid_until")

                suggestion = TradeSuggestionEvent(
                    symbol=order.get("symbol"),
                    side=order.get("side", "BUY"),
                    entry_price=ts,
                    quantity=float(order.get("quantity", order.get("qty", 0.0)) or 0.0),
                    stop_loss=stop,
                    target_price=target,
                    strategy_name=order.get("strategy") or "unknown",
                    risk_reward_ratio=rr,
                    strategy_confidence=conf,
                    valid_until=valid_until,
                )
                # attach raw order for downstream monitors
                try:
                    setattr(suggestion, "_source_order", order)
                except Exception:
                    pass
                self.event_bus.publish(suggestion)
            except Exception:
                # if suggestion publish fails, fall back to publishing a non-approved OrderEvent
                try:
                    self.event_bus.publish(OrderEvent(order=order))
                except Exception:
                    pass
            self._trades_today += 1
        except Exception:
            pass

    def validate_order(self, order: Dict[str, Any]) -> bool:
        # check trade count
        self._reset_daily_counters_if_needed()
        if self.max_trades_per_day and self._trades_today >= self.max_trades_per_day:
            return False

        # check position limits using PositionLimits
        current = 0.0
        if self.get_position is not None:
            try:
                pos = self.get_position(order.get("symbol"))
                # adapt if position returns dict
                if isinstance(pos, dict):
                    current = float(pos.get("quantity", pos.get("qty", 0.0)) or 0.0)
                else:
                    current = float(pos or 0.0)
            except Exception:
                current = 0.0

        qty = float(order.get("quantity", order.get("qty", 0.0)) or 0.0)
        proposed_signed = qty if order.get("side", "BUY").upper() == "BUY" else -qty

        # portfolio equity (if available)
        portfolio_equity = None
        if self.get_portfolio_equity is not None:
            try:
                portfolio_equity = float(self.get_portfolio_equity())
            except Exception:
                portfolio_equity = None

        # first, check PositionLimits
        ok = self.limits.check_order(current_position=current, proposed_qty=proposed_signed, portfolio_equity=portfolio_equity)
        if not ok:
            return False

        # check explicit max_capital_exposure (treat as absolute notional if value > 1)
        try:
            if self.max_capital_exposure is not None:
                price = float(order.get("price", 0.0) or 0.0)
                notional = abs(proposed_signed) * price
                # if configured as fraction (<=1), interpret as exposure fraction of equity
                if self.max_capital_exposure <= 1.0 and portfolio_equity:
                    if portfolio_equity <= 0:
                        return False
                    exposure = notional / float(portfolio_equity)
                    if exposure > float(self.max_capital_exposure):
                        return False
                else:
                    if notional > float(self.max_capital_exposure):
                        return False
        except Exception:
            pass

        # check daily loss guard
        try:
            if self.daily_guard is not None and self.daily_guard.exceeded():
                return False
        except Exception:
            pass

        return True

    def register(self, event_bus: Any) -> None:
        """Subscribe to `SignalEvent` and enforce rules."""
        self.event_bus = event_bus

        def _on_signal(ev: SignalEvent) -> None:
            for o in getattr(ev, "orders", []) or []:
                order = dict(o)
                # normalize fields
                if "qty" in order and "quantity" not in order:
                    order["quantity"] = order.get("qty")
                if "side" not in order:
                    order["side"] = "BUY"

                # check daily trades
                self._reset_daily_counters_if_needed()
                try:
                    self._logger.debug("daily counters", extra={"trades_today": self._trades_today, "max_trades_per_day": self.max_trades_per_day})
                except Exception:
                    pass
                if self.max_trades_per_day and self._trades_today >= self.max_trades_per_day:
                    self._reject(order, "max_trades_per_day_exceeded")
                    continue

                # check via validate_order
                if not self.validate_order(order):
                    self._reject(order, "limit_violation")
                    continue

                # accept order
                self._accept(order)

        event_bus.subscribe(SignalEvent, _on_signal)
        # subscribe to FillEvent to update daily PnL via portfolio equity delta
        try:
            from traderoot.events.events import FillEvent

            def _on_fill(fe: FillEvent) -> None:
                try:
                    if self.get_portfolio_equity is not None:
                        try:
                            eq = float(self.get_portfolio_equity())
                        except Exception:
                            eq = None
                        if eq is not None:
                            if self._last_equity is None:
                                self._last_equity = eq
                                return
                            pnl = eq - self._last_equity
                            try:
                                self.daily_guard.update(pnl)
                            except Exception:
                                pass
                            self._last_equity = eq
                except Exception:
                    pass

            event_bus.subscribe(FillEvent, _on_fill)
        except Exception:
            pass
