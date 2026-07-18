from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.core.settings import settings
from app.services.gateio_client import (
    GateLiveOrderError,
    gate_live_client,
)
from app.services.risk_manager import live_risk_manager


@dataclass
class ArmedOrder:
    token: str
    confirmation_code: str
    user_id: int
    expires_at: float
    request: dict[str, Any]
    prepared: dict[str, Any]


class ManualLiveOrderManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._armed: dict[str, ArmedOrder] = {}

    def capabilities(self) -> dict[str, Any]:
        return {
            "live_trading_enabled": settings.LIVE_TRADING_ENABLED,
            "manual_live_orders_enabled": settings.MANUAL_LIVE_ORDERS_ENABLED,
            "arm_ttl_seconds": settings.LIVE_ORDER_ARM_TTL_SECONDS,
            "max_contracts": settings.LIVE_ORDER_MAX_CONTRACTS,
            "execution_type": "IOC_LIMIT",
            "protective_tpsl_on_exchange": False,
            "stage": 3,
        }

    def preview(
        self,
        *,
        user_id: int,
        request: dict[str, Any],
    ) -> dict[str, Any]:
        snapshot = gate_live_client.get_read_only_snapshot()
        prepared = gate_live_client.build_ioc_limit_order(
            contract=request["contract"],
            side=request["side"],
            contracts=request["contracts"],
            max_slippage_percent=request["max_slippage_percent"],
        )

        actual_leverage = self._resolve_leverage(
            request=request,
            positions=gate_live_client.get_positions(),
        )
        estimated_margin = (
            prepared["estimated_notional_usd"] / actual_leverage
            if actual_leverage > 0
            else prepared["estimated_notional_usd"]
        )

        risk_request = {
            "symbol": request["contract"],
            "side": request["side"],
            "margin_usd": estimated_margin,
            "leverage": actual_leverage,
            "stop_loss_percent": request["stop_loss_percent"],
            "take_profit_percent": request["take_profit_percent"],
            "requested_price": float(prepared["market"]["limit_price"]),
            "mark_price": float(prepared["contract_info"]["mark_price"]),
            "best_bid": float(prepared["market"]["best_bid"]),
            "best_ask": float(prepared["market"]["best_ask"]),
        }
        risk_result = live_risk_manager.preflight(
            risk_request,
            positions=snapshot["positions"],
            account=snapshot["account"],
        )

        extra_blockers: list[str] = []
        if settings.LIVE_ORDER_REQUIRE_EMPTY_OPEN_ORDERS and snapshot["open_orders"]:
            extra_blockers.append(
                "Hesapta bekleyen açık futures emirleri var"
            )
        if request["contracts"] > settings.LIVE_ORDER_MAX_CONTRACTS:
            extra_blockers.append(
                f"Kontrat limiti aşıldı: {settings.LIVE_ORDER_MAX_CONTRACTS}"
            )
        if not settings.LIVE_TRADING_ENABLED:
            extra_blockers.append("LIVE_TRADING_ENABLED=false")
        if not settings.MANUAL_LIVE_ORDERS_ENABLED:
            extra_blockers.append("MANUAL_LIVE_ORDERS_ENABLED=false")

        blockers = list(risk_result["blockers"]) + extra_blockers

        return {
            "user_id": user_id,
            "stage": 3,
            "execution_type": "IOC_LIMIT",
            "prepared_order": prepared["payload"],
            "contract_info": prepared["contract_info"],
            "market": prepared["market"],
            "estimated_notional_usd": prepared["estimated_notional_usd"],
            "estimated_margin_usd": round(estimated_margin, 8),
            "actual_or_expected_leverage": actual_leverage,
            "risk": {
                **risk_result,
                "blockers": blockers,
                "decision": "REJECT" if blockers else "READY_TO_ARM",
            },
            "protective_tpsl_on_exchange": False,
            "warning": (
                "Aşama 3'te TP/SL borsa tarafına otomatik yerleştirilmez. "
                "Yalnızca çok küçük manuel test emri için kullanılmalıdır."
            ),
        }

    def arm(
        self,
        *,
        user_id: int,
        request: dict[str, Any],
        acknowledgement: str,
    ) -> dict[str, Any]:
        expected = "I UNDERSTAND LIVE ORDER RISK"
        if acknowledgement.strip().upper() != expected:
            raise ValueError(
                f"Onay metni tam olarak '{expected}' olmalı"
            )

        preview = self.preview(user_id=user_id, request=request)
        if preview["risk"]["blockers"]:
            raise GateLiveOrderError(
                "Canlı emir hazırlanamadı: "
                + " | ".join(preview["risk"]["blockers"])
            )

        token = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(900000) + 100000}"
        expires_at = time.time() + settings.LIVE_ORDER_ARM_TTL_SECONDS

        armed = ArmedOrder(
            token=token,
            confirmation_code=code,
            user_id=user_id,
            expires_at=expires_at,
            request=request,
            prepared=preview,
        )

        with self._lock:
            self._cleanup()
            self._armed[token] = armed

        return {
            "arm_token": token,
            "confirmation_code": code,
            "expires_in_seconds": settings.LIVE_ORDER_ARM_TTL_SECONDS,
            "prepared": preview,
            "final_confirmation_required": "EXECUTE ONE LIVE ORDER",
        }

    def execute(
        self,
        *,
        user_id: int,
        arm_token: str,
        confirmation_code: str,
        final_confirmation: str,
    ) -> dict[str, Any]:
        with self._lock:
            self._cleanup()
            armed = self._armed.get(arm_token)

            if not armed:
                raise ValueError("Arm token geçersiz veya süresi dolmuş")
            if armed.user_id != user_id:
                raise ValueError("Arm token bu kullanıcıya ait değil")
            if armed.confirmation_code != confirmation_code.strip():
                raise ValueError("Tek kullanımlık onay kodu hatalı")
            if final_confirmation.strip().upper() != "EXECUTE ONE LIVE ORDER":
                raise ValueError(
                    "Final onay metni tam olarak 'EXECUTE ONE LIVE ORDER' olmalı"
                )

            # Token execution başlamadan silinir; tekrar kullanılamaz.
            del self._armed[arm_token]

        # Son saniye yeniden doğrulama.
        fresh_preview = self.preview(
            user_id=user_id,
            request=armed.request,
        )
        if fresh_preview["risk"]["blockers"]:
            raise GateLiveOrderError(
                "Son kontrol başarısız: "
                + " | ".join(fresh_preview["risk"]["blockers"])
            )

        payload = fresh_preview["prepared_order"]
        payload["text"] = f"t-qe_manual_{secrets.token_hex(5)}"

        order = gate_live_client.create_manual_futures_order(payload)

        return {
            "status": "submitted",
            "stage": 3,
            "order": order,
            "submitted_payload": payload,
            "risk_snapshot": fresh_preview["risk"],
            "warning": (
                "Borsa tarafında koruyucu TP/SL henüz otomatik kurulmadı. "
                "Pozisyonu Gate.io üzerinden de takip et."
            ),
        }

    def _resolve_leverage(
        self,
        *,
        request: dict[str, Any],
        positions: list[dict[str, Any]],
    ) -> int:
        contract = request["contract"].upper()
        for position in positions:
            if str(position.get("contract") or "").upper() != contract:
                continue
            raw = (
                position.get("lever")
                or position.get("leverage")
                or position.get("cross_leverage_limit")
            )
            try:
                value = int(float(raw))
                if value > 0:
                    return value
            except (TypeError, ValueError):
                pass
        return int(request["expected_leverage"])

    def _cleanup(self) -> None:
        now = time.time()
        expired = [
            token
            for token, armed in self._armed.items()
            if armed.expires_at <= now
        ]
        for token in expired:
            self._armed.pop(token, None)


manual_live_order_manager = ManualLiveOrderManager()
