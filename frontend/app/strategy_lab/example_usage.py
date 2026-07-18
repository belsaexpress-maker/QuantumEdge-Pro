from __future__ import annotations

from .models import Candle, MarketSnapshot, OrderBookLevel
from .quantum_router import QuantumStrategyRouter


def example_strategy_lab_run() -> dict:
    """
    Manual smoke test.

    Run inside backend environment:
        python -m app.strategy_lab.example_usage
    """

    candles = []
    price = 100.0

    for i in range(80):
        price *= 1.001
        candles.append(
            Candle(
                timestamp=i,
                open=price * 0.998,
                high=price * 1.004,
                low=price * 0.996,
                close=price,
                volume=1000 + i * 20,
            )
        )

    snapshot = MarketSnapshot(
        symbol="BTC_USDT",
        last_price=price,
        bids=[
            OrderBookLevel(price=price * 0.9995, amount=2.0),
            OrderBookLevel(price=price * 0.9990, amount=3.0),
        ],
        asks=[
            OrderBookLevel(price=price * 1.0005, amount=2.0),
            OrderBookLevel(price=price * 1.0010, amount=3.0),
        ],
        candles=candles,
        quote_volume_24h=50_000_000,
    )

    router = QuantumStrategyRouter(order_amount_usd=30.0)
    decision = router.select_best(snapshot)

    return {
        "symbol": decision.symbol,
        "strategy": decision.strategy.value,
        "signal": decision.signal.value,
        "confidence": decision.confidence,
        "reason": decision.reason,
        "entry_price": decision.entry_price,
        "take_profit": decision.take_profit,
        "stop_loss": decision.stop_loss,
        "maker_bid_price": decision.maker_bid_price,
        "maker_ask_price": decision.maker_ask_price,
        "grid_orders": decision.grid_orders,
        "diagnostics": decision.diagnostics,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(example_strategy_lab_run(), indent=2))
