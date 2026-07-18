from __future__ import annotations

from .base import BaseStrategy
from .indicators import rsi
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal


class OctoBotStyleDCA(BaseStrategy):
    """
    OctoBot-style conservative DCA entry behavior.

    It opens only when price pulls back and RSI confirms oversold/weak momentum.
    """

    mode = StrategyMode.OCTOBOT_DCA

    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        if len(snapshot.candles) < 30:
            return self.reject(snapshot, "DCA için yeterli mum verisi yok.")

        spread = self.spread_percent(snapshot)
        if spread is None or spread > self.max_spread_percent:
            return self.reject(snapshot, "DCA için spread yüksek.", {"spread_percent": spread})

        closes = self.closes(snapshot.candles)
        current_rsi = rsi(closes, 14)

        if current_rsi is None:
            return self.reject(snapshot, "RSI hesaplanamadı.")

        recent_high = max(closes[-20:])
        pullback = ((recent_high - closes[-1]) / recent_high) * 100 if recent_high else 0

        if current_rsi <= 38 and pullback >= 1.0:
            entry = snapshot.last_price
            return StrategyDecision(
                symbol=snapshot.symbol,
                strategy=self.mode,
                signal=StrategySignal.BUY,
                confidence=72.0,
                reason="OctoBot tarzı DCA alım şartı oluştu.",
                entry_price=entry,
                take_profit=entry * 1.0075,
                stop_loss=entry * 0.985,
                order_amount_usd=self.order_amount_usd,
                diagnostics={"rsi": current_rsi, "pullback_percent": pullback, "dca_steps": 3},
            )

        return self.reject(
            snapshot,
            "DCA şartı oluşmadı.",
            {"rsi": current_rsi, "pullback_percent": pullback},
        )
