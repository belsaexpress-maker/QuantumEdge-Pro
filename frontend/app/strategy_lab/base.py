from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from .models import Candle, MarketSnapshot, OrderBookLevel, StrategyDecision, StrategyMode, StrategySignal


class BaseStrategy(ABC):
    mode: StrategyMode

    def __init__(
        self,
        order_amount_usd: float = 30.0,
        min_quote_volume_24h: float = 100_000.0,
        max_spread_percent: float = 0.25,
    ) -> None:
        self.order_amount_usd = order_amount_usd
        self.min_quote_volume_24h = min_quote_volume_24h
        self.max_spread_percent = max_spread_percent

    @abstractmethod
    def analyze(self, snapshot: MarketSnapshot) -> StrategyDecision:
        raise NotImplementedError

    def reject(self, snapshot: MarketSnapshot, reason: str, diagnostics: Optional[dict] = None) -> StrategyDecision:
        return StrategyDecision(
            symbol=snapshot.symbol,
            strategy=self.mode,
            signal=StrategySignal.NO_TRADE,
            confidence=0.0,
            reason=reason,
            order_amount_usd=self.order_amount_usd,
            diagnostics=diagnostics or {},
        )

    def closes(self, candles: List[Candle]) -> List[float]:
        return [c.close for c in candles]

    def highs(self, candles: List[Candle]) -> List[float]:
        return [c.high for c in candles]

    def lows(self, candles: List[Candle]) -> List[float]:
        return [c.low for c in candles]

    def volumes(self, candles: List[Candle]) -> List[float]:
        return [c.volume for c in candles]

    def best_bid(self, bids: List[OrderBookLevel]) -> Optional[float]:
        return bids[0].price if bids else None

    def best_ask(self, asks: List[OrderBookLevel]) -> Optional[float]:
        return asks[0].price if asks else None

    def mid_price(self, snapshot: MarketSnapshot) -> Optional[float]:
        bid = self.best_bid(snapshot.bids)
        ask = self.best_ask(snapshot.asks)
        if bid is None or ask is None:
            return None
        return (bid + ask) / 2

    def spread_percent(self, snapshot: MarketSnapshot) -> Optional[float]:
        bid = self.best_bid(snapshot.bids)
        ask = self.best_ask(snapshot.asks)
        if bid is None or ask is None or bid <= 0:
            return None
        return ((ask - bid) / bid) * 100

    def has_basic_liquidity(self, snapshot: MarketSnapshot) -> bool:
        return snapshot.quote_volume_24h >= self.min_quote_volume_24h and bool(snapshot.bids) and bool(snapshot.asks)
