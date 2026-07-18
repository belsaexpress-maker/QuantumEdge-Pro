from __future__ import annotations

from .base import BaseStrategy
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal


class OctoBotStyleGrid(BaseStrategy):
    """
    OctoBot-style grid behavior.

    It builds buy/sell ladder levels around current price.
    Best for sideways markets with acceptable liquidity.
    """

    mode = StrategyMode.OCTOBOT_GRID

    def __init__(
        self,
        order_amount_usd: float = 30.0,
        min_quote_volume_24h: float = 150_000.0,
        max_spread_percent: float = 0.35,
        grid_levels: int = 6,
        grid_range_percent: float = 1.20,
    ) -> None:
        super().__init__(order_amount_usd, min_quote_volume_24h, max_spread_percent)
        self.grid_levels = grid_levels
        self.grid_range_percent = grid_range_percent

    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        if not self.has_basic_liquidity(snapshot):
            return self.reject(snapshot, "Grid için likidite yetersiz.")

        spread = self.spread_percent(snapshot)
        if spread is None or spread > self.max_spread_percent:
            return self.reject(snapshot, "Grid için spread yüksek.", {"spread_percent": spread})

        price = snapshot.last_price
        if price <= 0:
            return self.reject(snapshot, "Geçersiz fiyat.")

        step = (self.grid_range_percent / self.grid_levels) / 100
        per_order_usd = self.order_amount_usd / max(1, self.grid_levels)

        orders = []
        for i in range(1, self.grid_levels + 1):
            buy_price = price * (1 - step * i)
            sell_price = price * (1 + step * i)
            orders.append({"side": "BUY", "price": buy_price, "amount_usd": per_order_usd})
            orders.append({"side": "SELL", "price": sell_price, "amount_usd": per_order_usd})

        return StrategyDecision(
            symbol=snapshot.symbol,
            strategy=self.mode,
            signal=StrategySignal.PLACE_GRID_ORDERS,
            confidence=68.0,
            reason="OctoBot tarzı grid emir seviyeleri oluşturuldu.",
            order_amount_usd=self.order_amount_usd,
            grid_orders=orders,
            diagnostics={
                "grid_levels": self.grid_levels,
                "grid_range_percent": self.grid_range_percent,
                "spread_percent": spread,
                "mode": "sideways_grid",
            },
        )
