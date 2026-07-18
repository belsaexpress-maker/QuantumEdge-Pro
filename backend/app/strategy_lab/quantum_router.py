from __future__ import annotations

from typing import Dict, List, Optional

from .freqtrade_style_momentum import FreqtradeStyleMomentum
from .hummingbot_style_market_maker import HummingbotStyleMarketMaker
from .jesse_style_breakout import JesseStyleBreakout
from .models import MarketSnapshot, StrategyDecision, StrategyMode, StrategySignal
from .octobot_style_dca import OctoBotStyleDCA
from .octobot_style_grid import OctoBotStyleGrid


class QuantumStrategyRouter:
    """
    Isolated Strategy Lab router.

    It runs multiple professional-style strategy modules and selects the
    highest-confidence actionable decision. Existing Quantum bots can ignore
    this router until controlled integration is desired.
    """

    def __init__(self, order_amount_usd: float = 30.0) -> None:
        self.strategies = [
            HummingbotStyleMarketMaker(order_amount_usd=order_amount_usd),
            OctoBotStyleGrid(order_amount_usd=order_amount_usd),
            OctoBotStyleDCA(order_amount_usd=order_amount_usd),
            FreqtradeStyleMomentum(order_amount_usd=order_amount_usd),
            JesseStyleBreakout(order_amount_usd=order_amount_usd),
        ]

    def analyze_all(self, snapshot: MarketSnapshot) -> List[StrategyDecision]:
        return [strategy.analyze(snapshot) for strategy in self.strategies]

    def select_best(self, snapshot: MarketSnapshot) -> StrategyDecision:
        decisions = self.analyze_all(snapshot)
        actionable = [d for d in decisions if d.allowed_to_trade]

        if not actionable:
            return StrategyDecision(
                symbol=snapshot.symbol,
                strategy=StrategyMode.AUTO_ROUTER,
                signal=StrategySignal.NO_TRADE,
                confidence=0.0,
                reason="Hiçbir Strategy Lab modülü işlem şartı üretmedi.",
                diagnostics={"strategy_results": [d.__dict__ for d in decisions]},
            )

        best = max(actionable, key=lambda d: d.confidence)

        return StrategyDecision(
            symbol=snapshot.symbol,
            strategy=best.strategy,
            signal=best.signal,
            confidence=best.confidence,
            reason=f"Router en iyi stratejiyi seçti: {best.strategy.value}. {best.reason}",
            entry_price=best.entry_price,
            take_profit=best.take_profit,
            stop_loss=best.stop_loss,
            order_amount_usd=best.order_amount_usd,
            maker_bid_price=best.maker_bid_price,
            maker_ask_price=best.maker_ask_price,
            grid_orders=best.grid_orders,
            diagnostics={
                "selected": best.strategy.value,
                "strategy_results": [
                    {
                        "strategy": d.strategy.value,
                        "signal": d.signal.value,
                        "confidence": d.confidence,
                        "reason": d.reason,
                    }
                    for d in decisions
                ],
            },
        )
