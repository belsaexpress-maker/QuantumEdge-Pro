from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class StrategySignal(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    NO_TRADE = "NO_TRADE"
    PLACE_MAKER_ORDERS = "PLACE_MAKER_ORDERS"
    PLACE_GRID_ORDERS = "PLACE_GRID_ORDERS"


class StrategyMode(str, Enum):
    FREQTRADE_MOMENTUM = "freqtrade_momentum"
    FREQTRADE_MEAN_REVERSION = "freqtrade_mean_reversion"
    HUMMINGBOT_MARKET_MAKER = "hummingbot_market_maker"
    OCTOBOT_GRID = "octobot_grid"
    OCTOBOT_DCA = "octobot_dca"
    JESSE_BREAKOUT = "jesse_breakout"
    JESSE_TREND_FOLLOW = "jesse_trend_follow"
    AUTO_ROUTER = "auto_router"


@dataclass
class OrderBookLevel:
    price: float
    amount: float


@dataclass
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class MarketSnapshot:
    symbol: str
    last_price: float
    bids: List[OrderBookLevel] = field(default_factory=list)
    asks: List[OrderBookLevel] = field(default_factory=list)
    candles: List[Candle] = field(default_factory=list)
    quote_volume_24h: float = 0.0
    base_volume_24h: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyDecision:
    symbol: str
    strategy: StrategyMode
    signal: StrategySignal
    confidence: float
    reason: str
    entry_price: Optional[float] = None
    take_profit: Optional[float] = None
    stop_loss: Optional[float] = None
    order_amount_usd: Optional[float] = None
    maker_bid_price: Optional[float] = None
    maker_ask_price: Optional[float] = None
    grid_orders: List[Dict[str, float]] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    @property
    def allowed_to_trade(self) -> bool:
        return self.signal in {
            StrategySignal.BUY,
            StrategySignal.SELL,
            StrategySignal.PLACE_MAKER_ORDERS,
            StrategySignal.PLACE_GRID_ORDERS,
        }
