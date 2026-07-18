from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.auth import get_current_user
from app.models.user import User
from app.schemas.live_core import (
    CancelOpenOrdersRequest,
    EmergencyFlattenRequest,
    LiveCloseArmRequest,
    LiveCloseExecuteRequest,
    LiveClosePreviewRequest,
    ProtectiveOrdersRequest,
)
from app.services.live_audit import live_audit_log
from app.services.live_core_manager import live_core_manager
from app.schemas.live_order import (
    ManualLiveOrderArmRequest,
    ManualLiveOrderExecuteRequest,
    ManualLiveOrderPreviewRequest,
)
from app.services.live_order_manager import manual_live_order_manager
from app.services.gateio_client import GateLiveOrderError
from app.schemas.risk import (
    EmergencyResetRequest,
    RiskConfigUpdate,
    RiskEventRequest,
    RiskPreflightRequest,
)
from app.services.risk_manager import live_risk_manager
from app.services.gateio_client import (
    GateLiveReadOnlyError,
    gate_live_read_only_client,
)
from app.trading.trade_executor import (
    execute_trade,
    get_trading_status,
    test_exchange_connection,
)

router = APIRouter(prefix="/trading", tags=["Trading"])


class TradeRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    side: str = Field(min_length=3, max_length=10)
    price: float = Field(gt=0)
    quantity: float = Field(gt=0)


@router.get("/status")
def status():
    """
    Mevcut PAPER emir motoru durumu.
    """
    return get_trading_status()


@router.get("/test-connection")
def test_connection():
    """
    Mevcut PAPER/test bağlantı testi.
    """
    return test_exchange_connection()


@router.post("/execute")
def execute(payload: TradeRequest):
    """
    Mevcut güvenli PAPER emir endpointi.

    Aşama 1 paketinde gerçek borsaya emir göndermez.
    """
    return execute_trade(
        symbol=payload.symbol,
        side=payload.side,
        price=payload.price,
        quantity=payload.quantity,
    )


@router.get("/live-read/config")
def live_read_configuration(
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        **gate_live_read_only_client.configuration_status(),
    }


@router.get("/live-read/test")
def test_live_read_connection(
    current_user: User = Depends(get_current_user),
):
    try:
        account = gate_live_read_only_client.get_futures_account()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "mode": "LIVE_READ_ONLY",
        "exchange": "GATE_IO",
        "orders_enabled": False,
        "user_id": current_user.id,
        "currency": account.get("currency"),
        "available": account.get("available"),
        "total": account.get("total"),
        "unrealised_pnl": account.get("unrealised_pnl"),
    }


@router.get("/live-read/account")
def get_live_futures_account(
    current_user: User = Depends(get_current_user),
):
    try:
        account = gate_live_read_only_client.get_futures_account()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "mode": "LIVE_READ_ONLY",
        "orders_enabled": False,
        "user_id": current_user.id,
        "account": account,
    }


@router.get("/live-read/positions")
def get_live_positions(
    current_user: User = Depends(get_current_user),
):
    try:
        positions = gate_live_read_only_client.get_positions()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    active_positions = [
        position
        for position in positions
        if float(position.get("size") or 0) != 0
    ]

    return {
        "status": "success",
        "mode": "LIVE_READ_ONLY",
        "orders_enabled": False,
        "user_id": current_user.id,
        "positions": active_positions,
        "all_positions_count": len(positions),
    }


@router.get("/live-read/open-orders")
def get_live_open_orders(
    contract: str | None = Query(
        default=None,
        min_length=3,
        max_length=30,
    ),
    limit: int = Query(default=100, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    try:
        orders = gate_live_read_only_client.get_open_orders(
            contract=contract,
            limit=limit,
        )
    except GateLiveReadOnlyError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "mode": "LIVE_READ_ONLY",
        "orders_enabled": False,
        "user_id": current_user.id,
        "open_orders": orders,
    }


@router.get("/live-read/snapshot")
def get_live_read_snapshot(
    current_user: User = Depends(get_current_user),
):
    try:
        snapshot = gate_live_read_only_client.get_read_only_snapshot()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "user_id": current_user.id,
        **snapshot,
    }


@router.get("/risk/config")
def get_risk_config(
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        "config": live_risk_manager.get_config(),
    }


@router.put("/risk/config")
def update_risk_config(
    payload: RiskConfigUpdate,
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        "config": live_risk_manager.update_config(payload.model_dump()),
    }


@router.get("/risk/status")
def get_risk_status(
    current_user: User = Depends(get_current_user),
):
    try:
        snapshot = gate_live_read_only_client.get_read_only_snapshot()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "status": "success",
        "user_id": current_user.id,
        **live_risk_manager.get_status(
            positions=snapshot["positions"],
            account=snapshot["account"],
        ),
    }


@router.post("/risk/preflight")
def risk_preflight(
    payload: RiskPreflightRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        snapshot = gate_live_read_only_client.get_read_only_snapshot()
    except GateLiveReadOnlyError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "status": "success",
        "user_id": current_user.id,
        **live_risk_manager.preflight(
            payload.model_dump(),
            positions=snapshot["positions"],
            account=snapshot["account"],
        ),
    }


@router.post("/risk/record-result")
def record_risk_result(
    payload: RiskEventRequest,
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        **live_risk_manager.record_trade_result(
            realized_pnl=payload.realized_pnl,
            symbol=payload.symbol,
            note=payload.note,
        ),
    }


@router.post("/risk/emergency-stop")
def activate_emergency_stop(
    reason: str = Query(
        default="Kullanıcı manuel acil durdurmayı etkinleştirdi",
        min_length=3,
        max_length=250,
    ),
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        "runtime": live_risk_manager.emergency_stop(reason),
        "message": "Risk kilidi etkinleştirildi. Yeni canlı emirler engellendi.",
    }


@router.post("/risk/reset-emergency-stop")
def reset_emergency_stop(
    payload: EmergencyResetRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        runtime = live_risk_manager.reset_emergency_stop(
            payload.confirmation
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "success",
        "user_id": current_user.id,
        "runtime": runtime,
        "message": "Risk kilidi sıfırlandı.",
    }


@router.get("/live-order/capabilities")
def live_order_capabilities(
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        **manual_live_order_manager.capabilities(),
    }


@router.post("/live-order/preview")
def preview_manual_live_order(
    payload: ManualLiveOrderPreviewRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        preview = manual_live_order_manager.preview(
            user_id=current_user.id,
            request=payload.model_dump(),
        )
    except (GateLiveReadOnlyError, GateLiveOrderError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {"status": "success", **preview}


@router.post("/live-order/arm")
def arm_manual_live_order(
    payload: ManualLiveOrderArmRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = manual_live_order_manager.arm(
            user_id=current_user.id,
            request={
                key: value
                for key, value in payload.model_dump().items()
                if key != "acknowledgement"
            },
            acknowledgement=payload.acknowledgement,
        )
    except (GateLiveReadOnlyError, GateLiveOrderError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {"status": "success", **result}


@router.post("/live-order/execute")
def execute_manual_live_order(
    payload: ManualLiveOrderExecuteRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = manual_live_order_manager.execute(
            user_id=current_user.id,
            arm_token=payload.arm_token,
            confirmation_code=payload.confirmation_code,
            final_confirmation=payload.final_confirmation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {"status": "success", **result}


@router.get("/live-core/readiness")
def live_core_readiness(
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "user_id": current_user.id,
        **live_core_manager.readiness(),
    }


@router.get("/live-core/sync")
def live_core_sync(
    current_user: User = Depends(get_current_user),
):
    try:
        return {
            "status": "success",
            "user_id": current_user.id,
            "snapshot": live_core_manager.synchronize(current_user.id),
        }
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/live-core/audit")
def live_core_audit(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
):
    return {
        "status": "success",
        "events": live_audit_log.recent(limit),
    }


@router.post("/live-core/close/preview")
def live_close_preview(
    payload: LiveClosePreviewRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.close_preview(
            user_id=current_user.id,
            contract=payload.contract,
            max_slippage_percent=payload.max_slippage_percent,
        )
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}


@router.post("/live-core/close/arm")
def live_close_arm(
    payload: LiveCloseArmRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.arm_close(
            user_id=current_user.id,
            contract=payload.contract,
            max_slippage_percent=payload.max_slippage_percent,
            acknowledgement=payload.acknowledgement,
        )
    except (GateLiveReadOnlyError, GateLiveOrderError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}


@router.post("/live-core/close/execute")
def live_close_execute(
    payload: LiveCloseExecuteRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.execute_close(
            user_id=current_user.id,
            arm_token=payload.arm_token,
            confirmation_code=payload.confirmation_code,
            final_confirmation=payload.final_confirmation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}


@router.post("/live-core/protection")
def live_protection(
    payload: ProtectiveOrdersRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.create_protection(
            user_id=current_user.id,
            contract=payload.contract,
            take_profit_percent=payload.take_profit_percent,
            stop_loss_percent=payload.stop_loss_percent,
        )
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}


@router.post("/live-core/cancel-orders")
def live_cancel_orders(
    payload: CancelOpenOrdersRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.cancel_orders(
            user_id=current_user.id,
            contract=payload.contract,
            confirmation=payload.confirmation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}


@router.post("/live-core/emergency-flatten")
def live_emergency_flatten(
    payload: EmergencyFlattenRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = live_core_manager.emergency_flatten(
            user_id=current_user.id,
            confirmation=payload.confirmation,
            max_slippage_percent=payload.max_slippage_percent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "success", **result}
