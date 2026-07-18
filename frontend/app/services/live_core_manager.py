from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from typing import Any

from app.core.settings import settings
from app.services.gateio_client import (
    GateLiveOrderError,
    gate_live_client,
)
from app.services.live_audit import live_audit_log
from app.services.risk_manager import live_risk_manager


@dataclass
class ArmedClose:
    token: str
    code: str
    user_id: int
    expires_at: float
    contract: str
    max_slippage_percent: float
    preview: dict[str, Any]


class LiveCoreManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._armed_close: dict[str, ArmedClose] = {}

    def readiness(self) -> dict[str, Any]:
        return {
            "live_trading_enabled": settings.LIVE_TRADING_ENABLED,
            "manual_open_enabled": settings.MANUAL_LIVE_ORDERS_ENABLED,
            "manual_close_enabled": settings.LIVE_MANUAL_CLOSE_ENABLED,
            "protective_orders_enabled": settings.LIVE_PROTECTIVE_ORDERS_ENABLED,
            "emergency_actions_enabled": settings.LIVE_EMERGENCY_ACTIONS_ENABLED,
            "automatic_bot_live_enabled": False,
            "automatic_bot_reason": (
                "Canlı otomatik bot modu, manuel çekirdek doğrulanmadan kilitlidir."
            ),
        }

    def synchronize(self, user_id: int) -> dict[str, Any]:
        snapshot = gate_live_client.get_read_only_snapshot()
        snapshot["price_orders"] = gate_live_client.get_price_orders(
            status="open"
        )
        snapshot["risk"] = live_risk_manager.get_status(
            positions=snapshot["positions"],
            account=snapshot["account"],
        )
        snapshot["readiness"] = self.readiness()
        live_audit_log.save_snapshot(snapshot)
        live_audit_log.event(
            "SYNC",
            user_id=user_id,
            payload={
                "positions": len(snapshot["positions"]),
                "open_orders": len(snapshot["open_orders"]),
                "price_orders": len(snapshot["price_orders"]),
            },
        )
        return snapshot

    def verify_order(
        self,
        order_id: str | int,
    ) -> dict[str, Any]:
        last: dict[str, Any] | None = None
        for _ in range(max(1, settings.LIVE_ORDER_VERIFY_ATTEMPTS)):
            last = gate_live_client.get_order(order_id)
            status = str(last.get("status") or "").lower()
            left = float(last.get("left") or 0)
            if status in {"finished", "closed", "cancelled"} or left == 0:
                break
            time.sleep(settings.LIVE_ORDER_VERIFY_DELAY_SECONDS)
        return last or {}

    def close_preview(
        self,
        *,
        user_id: int,
        contract: str,
        max_slippage_percent: float,
    ) -> dict[str, Any]:
        prepared = gate_live_client.build_reduce_only_close_order(
            contract=contract,
            max_slippage_percent=max_slippage_percent,
        )
        return {
            "user_id": user_id,
            "prepared_order": prepared["payload"],
            "position": prepared["position"],
            "market": prepared["market"],
            "estimated_notional_usd": prepared["estimated_notional_usd"],
            "reduce_only": True,
            "blockers": (
                []
                if settings.LIVE_TRADING_ENABLED
                and settings.LIVE_MANUAL_CLOSE_ENABLED
                else [
                    "LIVE_TRADING_ENABLED ve LIVE_MANUAL_CLOSE_ENABLED true olmalı"
                ]
            ),
        }

    def arm_close(
        self,
        *,
        user_id: int,
        contract: str,
        max_slippage_percent: float,
        acknowledgement: str,
    ) -> dict[str, Any]:
        expected = "I UNDERSTAND REDUCE ONLY CLOSE"
        if acknowledgement.strip().upper() != expected:
            raise ValueError(
                f"Onay metni tam olarak '{expected}' olmalı"
            )

        preview = self.close_preview(
            user_id=user_id,
            contract=contract,
            max_slippage_percent=max_slippage_percent,
        )
        if preview["blockers"]:
            raise GateLiveOrderError(" | ".join(preview["blockers"]))

        token = secrets.token_urlsafe(32)
        code = str(secrets.randbelow(900000) + 100000)
        item = ArmedClose(
            token=token,
            code=code,
            user_id=user_id,
            expires_at=time.time() + 90,
            contract=contract,
            max_slippage_percent=max_slippage_percent,
            preview=preview,
        )
        with self._lock:
            self._cleanup()
            self._armed_close[token] = item

        return {
            "arm_token": token,
            "confirmation_code": code,
            "expires_in_seconds": 90,
            "preview": preview,
        }

    def execute_close(
        self,
        *,
        user_id: int,
        arm_token: str,
        confirmation_code: str,
        final_confirmation: str,
    ) -> dict[str, Any]:
        with self._lock:
            self._cleanup()
            item = self._armed_close.get(arm_token)
            if not item:
                raise ValueError("Kapatma tokenı geçersiz veya süresi dolmuş")
            if item.user_id != user_id:
                raise ValueError("Kapatma tokenı bu kullanıcıya ait değil")
            if item.code != confirmation_code.strip():
                raise ValueError("Onay kodu hatalı")
            if final_confirmation.strip().upper() != "CLOSE LIVE POSITION":
                raise ValueError(
                    "Final metin tam olarak 'CLOSE LIVE POSITION' olmalı"
                )
            del self._armed_close[arm_token]

        prepared = gate_live_client.build_reduce_only_close_order(
            contract=item.contract,
            max_slippage_percent=item.max_slippage_percent,
        )
        payload = dict(prepared["payload"])
        payload["text"] = f"t-qe_close_{secrets.token_hex(5)}"
        order = gate_live_client.create_reduce_only_close_order(payload)
        verified = self.verify_order(order.get("id") or order.get("id_string"))

        result = {
            "submitted": order,
            "verified": verified,
            "reduce_only": True,
        }
        live_audit_log.event(
            "REDUCE_ONLY_CLOSE",
            user_id=user_id,
            payload=result,
        )
        return result

    def create_protection(
        self,
        *,
        user_id: int,
        contract: str,
        take_profit_percent: float,
        stop_loss_percent: float,
    ) -> dict[str, Any]:
        position = gate_live_client.get_position(contract)
        size = int(float(position.get("size") or 0))
        if size == 0:
            raise GateLiveOrderError("Açık pozisyon bulunmuyor.")

        entry = Decimal(str(
            position.get("entry_price")
            or position.get("entry_price_round")
            or 0
        ))
        if entry <= 0:
            raise GateLiveOrderError("Geçerli giriş fiyatı alınamadı.")

        contract_info = gate_live_client.get_contract(contract)
        tick = Decimal(str(
            contract_info.get("order_price_round") or "0.0001"
        ))
        tp = Decimal(str(take_profit_percent)) / Decimal("100")
        sl = Decimal(str(stop_loss_percent)) / Decimal("100")

        close_size = -size

        if size > 0:  # long
            tp_price = (entry * (Decimal("1") + tp)).quantize(
                tick, rounding=ROUND_UP
            )
            sl_price = (entry * (Decimal("1") - sl)).quantize(
                tick, rounding=ROUND_DOWN
            )
            tp_rule = 1
            sl_rule = 2
        else:  # short
            tp_price = (entry * (Decimal("1") - tp)).quantize(
                tick, rounding=ROUND_DOWN
            )
            sl_price = (entry * (Decimal("1") + sl)).quantize(
                tick, rounding=ROUND_UP
            )
            tp_rule = 2
            sl_rule = 1

        # Aynı kontrattaki eski koruyucu emirleri temizle.
        cancelled = gate_live_client.cancel_all_price_orders(contract)

        tp_order = gate_live_client.create_price_trigger_order(
            contract=contract,
            signed_size=close_size,
            trigger_price=format(tp_price, "f"),
            rule=tp_rule,
            text=f"t-qe_tp_{secrets.token_hex(5)}",
        )
        try:
            sl_order = gate_live_client.create_price_trigger_order(
                contract=contract,
                signed_size=close_size,
                trigger_price=format(sl_price, "f"),
                rule=sl_rule,
                text=f"t-qe_sl_{secrets.token_hex(5)}",
            )
        except Exception:
            # SL oluşturulamazsa tek kalan TP'yi iptal etmeye çalış.
            tp_id = tp_order.get("id_string") or tp_order.get("id")
            if tp_id is not None:
                try:
                    gate_live_client.cancel_price_order(tp_id)
                except Exception:
                    pass
            raise

        result = {
            "contract": contract,
            "position_size": size,
            "entry_price": str(entry),
            "take_profit_price": format(tp_price, "f"),
            "stop_loss_price": format(sl_price, "f"),
            "cancelled_previous": cancelled,
            "take_profit_order": tp_order,
            "stop_loss_order": sl_order,
        }
        live_audit_log.event(
            "PROTECTIVE_ORDERS_CREATED",
            user_id=user_id,
            payload=result,
        )
        return result

    def cancel_orders(
        self,
        *,
        user_id: int,
        contract: str | None,
        confirmation: str,
    ) -> dict[str, Any]:
        expected = "CANCEL LIVE ORDERS"
        if confirmation.strip().upper() != expected:
            raise ValueError(f"Onay metni tam olarak '{expected}' olmalı")
        if not settings.LIVE_EMERGENCY_ACTIONS_ENABLED:
            raise GateLiveOrderError(
                "LIVE_EMERGENCY_ACTIONS_ENABLED=false"
            )

        regular = gate_live_client.cancel_all_open_orders(contract)
        triggers = gate_live_client.cancel_all_price_orders(contract)
        result = {
            "regular_orders": regular,
            "price_orders": triggers,
        }
        live_audit_log.event(
            "CANCEL_LIVE_ORDERS",
            user_id=user_id,
            payload=result,
        )
        return result

    def emergency_flatten(
        self,
        *,
        user_id: int,
        confirmation: str,
        max_slippage_percent: float,
    ) -> dict[str, Any]:
        expected = "EMERGENCY FLATTEN ALL"
        if confirmation.strip().upper() != expected:
            raise ValueError(f"Onay metni tam olarak '{expected}' olmalı")
        if not settings.LIVE_EMERGENCY_ACTIONS_ENABLED:
            raise GateLiveOrderError(
                "LIVE_EMERGENCY_ACTIONS_ENABLED=false"
            )
        if not settings.LIVE_MANUAL_CLOSE_ENABLED:
            raise GateLiveOrderError(
                "LIVE_MANUAL_CLOSE_ENABLED=false"
            )

        live_risk_manager.emergency_stop(
            "Emergency flatten all başlatıldı"
        )
        cancelled_regular = gate_live_client.cancel_all_open_orders()
        cancelled_triggers = gate_live_client.cancel_all_price_orders()

        results: list[dict[str, Any]] = []
        positions = gate_live_client.get_positions()
        for position in positions:
            contract = str(position.get("contract") or "")
            size = int(float(position.get("size") or 0))
            if not contract or size == 0:
                continue
            try:
                prepared = gate_live_client.build_reduce_only_close_order(
                    contract=contract,
                    max_slippage_percent=max_slippage_percent,
                )
                payload = dict(prepared["payload"])
                payload["text"] = f"t-qe_emergency_{secrets.token_hex(4)}"
                order = gate_live_client.create_reduce_only_close_order(payload)
                verified = self.verify_order(
                    order.get("id") or order.get("id_string")
                )
                results.append({
                    "contract": contract,
                    "order": order,
                    "verified": verified,
                })
            except Exception as exc:
                results.append({
                    "contract": contract,
                    "error": str(exc),
                })

        result = {
            "cancelled_regular": cancelled_regular,
            "cancelled_triggers": cancelled_triggers,
            "position_results": results,
        }
        live_audit_log.event(
            "EMERGENCY_FLATTEN_ALL",
            user_id=user_id,
            payload=result,
        )
        return result

    def _cleanup(self) -> None:
        now = time.time()
        for token in [
            token
            for token, item in self._armed_close.items()
            if item.expires_at <= now
        ]:
            self._armed_close.pop(token, None)


live_core_manager = LiveCoreManager()
