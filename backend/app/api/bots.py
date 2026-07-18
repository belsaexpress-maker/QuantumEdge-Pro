from fastapi import APIRouter
from pydantic import BaseModel

from app.ai.bot_engine import (
    list_bots,
    run_bot_cycle,
    start_bot,
    stop_bot,
    update_bot_settings,
)
from app.ai.elite_coin_engine import elite_coin_engine
from app.trading.trade_executor import get_trading_status, test_exchange_connection

from app.core.safe_coin_universe import (
    safe_coin_snapshot,
    safe_coin_universe,
)

router = APIRouter(prefix="/bots", tags=["Bots"])


class StartBotRequest(BaseModel):
    bot_id: str
    symbol: str = "AUTO"
    amount_usd: float = 100
    daily_target_usd: float = 10
    daily_loss_limit_usd: float = 5
    auto_select: bool = True
    auto_reentry: bool = True
    max_daily_trades: int = 100
    tp_percent: float = 0.25
    sl_percent: float = 0.7
    execution_mode: str = "PAPER"
    leverage: int = 3
    market_type: str = "SPOT"


class UpdateBotRequest(BaseModel):
    amount_usd: float | None = None
    tp_percent: float | None = None
    sl_percent: float | None = None
    leverage: int | None = None
    auto_reentry: bool | None = None


@router.get("/")
def get_bots():
    return list_bots()


@router.post("/start")
def start(payload: StartBotRequest):
    return start_bot(
        bot_id=payload.bot_id,
        symbol=payload.symbol,
        amount_usd=payload.amount_usd,
        daily_target_usd=payload.daily_target_usd,
        daily_loss_limit_usd=payload.daily_loss_limit_usd,
        auto_select=payload.auto_select,
        auto_reentry=payload.auto_reentry,
        max_daily_trades=payload.max_daily_trades,
        tp_percent=payload.tp_percent,
        sl_percent=payload.sl_percent,
        execution_mode=payload.execution_mode,
        leverage=payload.leverage,
        market_type=payload.market_type,
    )


@router.post("/stop/{bot_instance_id}")
def stop(bot_instance_id: int):
    return stop_bot(bot_instance_id)


@router.patch("/settings/{bot_instance_id}")
def update_settings(bot_instance_id: int, payload: UpdateBotRequest):
    return update_bot_settings(
        bot_instance_id=bot_instance_id,
        amount_usd=payload.amount_usd,
        tp_percent=payload.tp_percent,
        sl_percent=payload.sl_percent,
        leverage=payload.leverage,
        auto_reentry=payload.auto_reentry,
    )


@router.get("/exchange-status")
def exchange_status():
    status = get_trading_status()
    try:
        connection = test_exchange_connection()
    except Exception as exc:
        connection = {"error": f"{type(exc).__name__}: {exc}"}

    return {
        **status,
        "connection": connection,
        "spot_testnet_ready": status.get("testnet", False) and not connection.get("error"),
        "futures_testnet_ready": False,
        "futures_note": (
            "Bu sürümde Gate.io TESTNET emir adaptörü spot /spot/orders kullanıyor. "
            "Futures emir adaptörü henüz bağlı değil."
        ),
    }


@router.post("/cycle")
def cycle():
    return run_bot_cycle()

@router.get("/live-status")
def live_status():
    from app.services.auto_live_bot_executor import auto_live_bot_executor
    return auto_live_bot_executor.status()



@router.get("/elite-pool")
def elite_pool():
    return elite_coin_engine.pool_snapshot()


@router.get("/elite-analysis/{symbol}/{strategy}")
def elite_analysis(symbol: str, strategy: str):
    normalized = symbol.upper().replace("_", "")
    if normalized not in elite_coin_engine.symbols:
        return {
            "error": "Coin Binance Safe 60 havuzunda değil",
            "allowed_symbols": elite_coin_engine.symbols,
        }
    return elite_coin_engine.analyze(normalized, strategy)



@router.get("/safe60-pool")
def safe60_pool():
    return safe_coin_snapshot()


@router.post("/safe60-refresh")
def safe60_refresh():
    return safe_coin_snapshot(force_refresh=True)


# Eski frontend çağrıları bozulmasın.
@router.get("/strict-safe-pool")
def strict_safe_pool():
    return safe_coin_snapshot()
