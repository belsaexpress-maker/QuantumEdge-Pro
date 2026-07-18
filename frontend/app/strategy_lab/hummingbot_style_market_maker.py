from __future__ import annotations

from .base import BaseStrategy
from .indicators import clamp
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal


class HummingbotStyleMarketMaker(BaseStrategy):
    """
    Hummingbot-style pure market making behavior.

    It does not chase market price. It creates maker bid/ask levels around
    the mid price, only when spread and liquidity are acceptable.
    """

    mode = StrategyMode.HUMMINGBOT_MARKET_MAKER

    def __init__(
        self,
        order_amount_usd: float = 30.0,
        min_quote_volume_24h: float = 250_000.0,
        max_spread_percent: float = 0.30,
        min_target_spread_percent: float = 0.18,
        inventory_skew: float = 0.0,
    ) -> None:
        super().__init__(order_amount_usd, min_quote_volume_24h, max_spread_percent)
        self.min_target_spread_percent = min_target_spread_percent
        self.inventory_skew = inventory_skew

    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        if not self.has_basic_liquidity(snapshot):
            return self.reject(snapshot, "Likidite yetersiz veya order book boş.")

        spread = self.spread_percent(snapshot)
        mid = self.mid_price(snapshot)

        if spread is None or mid is None:
            return self.reject(snapshot, "Spread hesaplanamadı.")

        if spread > self.max_spread_percent:
            return self.reject(
                snapshot,
                "Spread yüksek, maker emir açılmadı.",
                {"spread_percent": spread, "max_spread_percent": self.max_spread_percent},
            )

        bid_depth = sum(level.amount * level.price for level in snapshot.bids[:10])
        ask_depth = sum(level.amount * level.price for level in snapshot.asks[:10])
        total_depth = bid_depth + ask_depth

        if total_depth <= 0:
            return self.reject(snapshot, "Order book derinliği yetersiz.")

        imbalance = (bid_depth - ask_depth) / total_depth

        half_spread = max(self.min_target_spread_percent / 2, spread / 2) / 100
        skew_adjustment = self.inventory_skew * 0.0005

        maker_bid = mid * (1 - half_spread - skew_adjustment)
        maker_ask = mid * (1 + half_spread - skew_adjustment)

        confidence = clamp(55 + (snapshot.quote_volume_24h / 1_000_000) * 5 + abs(imbalance) * 20)

        return StrategyDecision(
            symbol=snapshot.symbol,
            strategy=self.mode,
            signal=StrategySignal.PLACE_MAKER_ORDERS,
            confidence=confidence,
            reason="Hummingbot tarzı maker bid/ask fiyatları üretildi.",
            order_amount_usd=self.order_amount_usd,
            maker_bid_price=maker_bid,
            maker_ask_price=maker_ask,
            diagnostics={
                "mid_price": mid,
                "spread_percent": spread,
                "bid_depth_usd_top10": bid_depth,
                "ask_depth_usd_top10": ask_depth,
                "orderbook_imbalance": imbalance,
                "refresh_seconds": 15,
                "cancel_replace": True,
            },
        )
