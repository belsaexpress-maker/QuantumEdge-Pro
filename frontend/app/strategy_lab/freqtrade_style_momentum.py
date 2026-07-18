from __future__ import annotations

from .base import BaseStrategy
from .indicators import ema, rsi
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal


class FreqtradeStyleMomentum(BaseStrategy):
    """
    Freqtrade-style momentum strategy behavior.

    Entry: fast EMA above slow EMA + RSI confirms momentum.
    Exit: dynamic TP/SL values returned to execution layer.
    """

    mode = StrategyMode.FREQTRADE_MOMENTUM

    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        if len(snapshot.candles) < 60:
            return self.reject(snapshot, "Momentum için yeterli mum verisi yok.")

        spread = self.spread_percent(snapshot)
        if spread is None or spread > self.max_spread_percent:
            return self.reject(snapshot, "Momentum için spread yüksek.", {"spread_percent": spread})

        closes = self.closes(snapshot.candles)
        ema_fast = ema(closes, 12)
        ema_slow = ema(closes, 26)
        ema_trend = ema(closes, 50)
        current_rsi = rsi(closes, 14)

        if None in (ema_fast, ema_slow, ema_trend, current_rsi):
            return self.reject(snapshot, "Momentum indikatörleri hesaplanamadı.")

        price = snapshot.last_price
        bullish = ema_fast > ema_slow > ema_trend and 52 <= current_rsi <= 72

        if bullish:
            return StrategyDecision(
                symbol=snapshot.symbol,
                strategy=self.mode,
                signal=StrategySignal.BUY,
                confidence=76.0,
                reason="Freqtrade tarzı momentum long sinyali.",
                entry_price=price,
                take_profit=price * 1.009,
                stop_loss=price * 0.992,
                order_amount_usd=self.order_amount_usd,
                diagnostics={
                    "ema_fast": ema_fast,
                    "ema_slow": ema_slow,
                    "ema_trend": ema_trend,
                    "rsi": current_rsi,
                    "custom_stoploss": True,
                    "trailing_stop": True,
                },
            )

        return self.reject(
            snapshot,
            "Momentum şartı oluşmadı.",
            {"ema_fast": ema_fast, "ema_slow": ema_slow, "ema_trend": ema_trend, "rsi": current_rsi},
        )
