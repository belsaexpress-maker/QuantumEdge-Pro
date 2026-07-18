from __future__ import annotations

from .base import BaseStrategy
from .indicators import atr
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal


class JesseStyleBreakout(BaseStrategy):
    """
    Jesse-style breakout behavior.

    It waits for range breakout with volume confirmation and ATR-based risk.
    """

    mode = StrategyMode.JESSE_BREAKOUT

    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        if len(snapshot.candles) < 50:
            return self.reject(snapshot, "Breakout için yeterli mum verisi yok.")

        spread = self.spread_percent(snapshot)
        if spread is None or spread > self.max_spread_percent:
            return self.reject(snapshot, "Breakout için spread yüksek.", {"spread_percent": spread})

        highs = self.highs(snapshot.candles)
        lows = self.lows(snapshot.candles)
        closes = self.closes(snapshot.candles)
        volumes = self.volumes(snapshot.candles)

        resistance = max(highs[-21:-1])
        support = min(lows[-21:-1])
        avg_volume = sum(volumes[-21:-1]) / 20
        last_volume = volumes[-1]
        current_atr = atr(highs, lows, closes, 14)

        if current_atr is None:
            return self.reject(snapshot, "ATR hesaplanamadı.")

        price = snapshot.last_price
        volume_confirmed = last_volume > avg_volume * 1.35

        if price > resistance and volume_confirmed:
            return StrategyDecision(
                symbol=snapshot.symbol,
                strategy=self.mode,
                signal=StrategySignal.BUY,
                confidence=80.0,
                reason="Jesse tarzı hacim onaylı breakout sinyali.",
                entry_price=price,
                take_profit=price + (current_atr * 2.0),
                stop_loss=max(support, price - (current_atr * 1.2)),
                order_amount_usd=self.order_amount_usd,
                diagnostics={
                    "resistance": resistance,
                    "support": support,
                    "atr": current_atr,
                    "last_volume": last_volume,
                    "avg_volume": avg_volume,
                    "volume_confirmed": volume_confirmed,
                },
            )

        return self.reject(
            snapshot,
            "Breakout şartı oluşmadı.",
            {
                "price": price,
                "resistance": resistance,
                "support": support,
                "last_volume": last_volume,
                "avg_volume": avg_volume,
            },
        )
