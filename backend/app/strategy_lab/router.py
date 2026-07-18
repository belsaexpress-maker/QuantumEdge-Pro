from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.strategy_lab.bot_manager import bot_manager
from app.strategy_lab.gateio_testnet import (
    GateioTestnetError,
    market_client,
)

router = APIRouter()


class BotStartRequest(BaseModel):
    amount_usd: float = Field(default=1.0, ge=1.0, le=10000.0)
    leverage: int = Field(default=3, ge=1, le=20)
    tp_percent: float = Field(default=1.0, ge=0.1, le=10.0)
    sl_percent: float = Field(default=2.0, ge=0.1, le=50.0)
    symbol_mode: str = Field(default="AUTO", min_length=3, max_length=30)
    scan_interval_seconds: int = Field(default=5, ge=5, le=60)
    execution_mode: str = Field(default="PAPER", min_length=4, max_length=7)

    @field_validator("symbol_mode")
    @classmethod
    def normalize_symbol_mode(cls, value: str) -> str:
        return value.strip().upper().replace("/", "_").replace("-", "_")

    @field_validator("execution_mode")
    @classmethod
    def validate_execution_mode(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized == "TESTNET":
            return "PAPER"
        if normalized not in {"PAPER", "LIVE"}:
            raise ValueError("execution_mode PAPER, TESTNET veya LIVE olmalı")
        return normalized


@router.get("/health")
def strategy_lab_health():
    return {
        "status": "healthy",
        "module": "strategy_lab",
        "version": "2.1.0-min1-all-live",
        "exchange": "GATE_IO",
        "environment": "PAPER_OR_LIVE",
        "live_data": True,
        "paper_orders": True,
        "real_orders": True,
        "minimum_amount_usd": 1.0,
    }


@router.get("/engines")
async def strategy_engines():
    bots = await bot_manager.list_bots()
    return {
        "status": "success",
        "engines": [
            {
                "id": bot["id"],
                "name": bot["name"],
                "status": bot["status"],
                "execution_mode": bot.get("execution_mode", "PAPER"),
            }
            for bot in bots
        ],
    }


@router.get("/bots")
async def list_strategy_bots():
    return {
        "status": "success",
        "bots": await bot_manager.list_bots(),
    }


@router.post("/bots/{bot_id}/start")
async def start_strategy_bot(
    bot_id: str,
    payload: BotStartRequest,
):
    try:
        bot = await bot_manager.start_bot(
            bot_id,
            payload.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail="Strategy Lab botu bulunamadı",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "message": "Bot başlatıldı",
        "bot": bot,
    }


@router.post("/bots/{bot_id}/stop")
async def stop_strategy_bot(bot_id: str):
    try:
        bot = await bot_manager.stop_bot(bot_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail="Strategy Lab botu bulunamadı",
        ) from exc

    return {
        "status": "success",
        "message": "Bot durduruldu",
        "bot": bot,
    }


@router.post("/bots/{bot_id}/close-position")
async def close_strategy_bot_position(bot_id: str):
    try:
        bot = await bot_manager.close_position(bot_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail="Strategy Lab botu bulunamadı",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "message": "Pozisyon manuel kapatıldı",
        "bot": bot,
    }


@router.post("/bots/stop-all")
async def stop_all_strategy_bots():
    await bot_manager.stop_all()
    return {
        "status": "success",
        "message": "Tüm Strategy Lab botları durduruldu",
    }


@router.get("/trades")
async def strategy_lab_trades(
    limit: int = Query(default=100, ge=1, le=500),
):
    return {
        "status": "success",
        "trades": await bot_manager.get_trades(limit),
    }


@router.get("/gateio/tickers")
async def gateio_testnet_tickers(
    limit: int = Query(default=60, ge=1, le=1000),
):
    try:
        tickers = await market_client.get_ranked_tickers(limit=limit)
    except GateioTestnetError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "exchange": "GATE_IO",
        "environment": "PAPER_OR_LIVE",
        "market_data_source": "GATE_IO_LIVE_PUBLIC",
        "settle": market_client.config.settle.upper(),
        "orders_enabled": True,
        "paper_orders_enabled": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(tickers),
        "safe_universe": market_client.safe_universe_snapshot(),
        "tickers": tickers,
    }


@router.get("/gateio/order-book/{contract}")
async def gateio_testnet_order_book(
    contract: str,
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        order_book = await market_client.get_order_book(
            contract=contract,
            limit=limit,
        )
    except GateioTestnetError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "exchange": "GATE_IO",
        "environment": "PAPER_OR_LIVE",
        "market_data_source": "GATE_IO_LIVE_PUBLIC",
        "orders_enabled": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "order_book": order_book,
    }


@router.get("/self-check")
async def self_check():
    return {
        "status": "success",
        "selector": "instance-method",
        "coin_rotation": "active",
    }


@router.post("/safe60-refresh")
async def refresh_strategy_lab_safe60():
    from app.core.safe_coin_universe import safe_coin_snapshot

    snapshot = safe_coin_snapshot(force_refresh=True)
    market_client.clear_ticker_cache()
    bot_manager.clear_market_cache()
    return {
        "status": "success",
        "message": "Strategy Lab Safe60 listesi ve market cache yenilendi",
        "safe_universe": snapshot,
    }
