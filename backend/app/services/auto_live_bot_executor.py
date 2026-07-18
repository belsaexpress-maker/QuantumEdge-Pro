from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path
from typing import Any

from app.core.settings import settings
from app.core.safe_coin_universe import is_safe_coin, normalize_contract as normalize_safe_contract
from app.services.gateio_client import (
    GateLiveOrderError,
    GateLiveReadOnlyError,
    gate_live_client,
)
from app.services.live_audit import live_audit_log
from app.services.live_core_manager import live_core_manager
from app.services.risk_manager import live_risk_manager


class AutoLiveBotError(RuntimeError):
    pass


class AutoLiveBotExecutor:
    """
    Bots, Quantum Pro ve Strategy Lab için tek canlı execution katmanı.

    Güvenlik:
    - Tek global env kilidi
    - Kaynak allowlist
    - Maksimum canlı bot
    - Risk Manager preflight
    - Mevcut açık pozisyon/emir kontrolü
    - Gate.io leverage okuma ve eşleşme zorunluluğu
    - IOC limit emir
    - Dolum doğrulama
    - Zorunlu borsa tarafı TP/SL
    - Reduce-only kapatma
    - Kalıcı registry ve audit
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._registry_path = self._resolve_registry_path()
        self._registry_path.parent.mkdir(parents=True, exist_ok=True)
        self._registry = self._load_registry()
        self._last_registry_sync_at = 0.0

    def _resolve_registry_path(self) -> Path:
        configured = Path(settings.AUTO_LIVE_REGISTRY_FILE)
        if configured.is_absolute():
            return configured
        backend_root = Path(__file__).resolve().parents[2]
        if configured.parts and configured.parts[0].lower() == "backend":
            configured = Path(*configured.parts[1:])
        return backend_root / configured

    def _load_registry(self) -> dict[str, Any]:
        if not self._registry_path.exists():
            return {"positions": {}, "last_open_at": None}
        try:
            value = json.loads(self._registry_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {"positions": {}, "last_open_at": None}
        except Exception:
            return {"positions": {}, "last_open_at": None}

    def _save_registry(self) -> None:
        temp = self._registry_path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self._registry, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temp.replace(self._registry_path)

    @staticmethod
    def normalize_contract(symbol: str) -> str:
        value = symbol.strip().upper().replace("/", "_").replace("-", "_")
        if value.endswith("USDT") and not value.endswith("_USDT"):
            value = f"{value[:-4]}_USDT"
        return value

    def capabilities(self) -> dict[str, Any]:
        return {
            "enabled": settings.AUTO_LIVE_BOTS_ENABLED,
            "allowed_sources": settings.AUTO_LIVE_ALLOWED_SOURCES,
            "max_running_bots": settings.AUTO_LIVE_MAX_RUNNING_BOTS,
            "max_open_positions": int(settings.AUTO_LIVE_MAX_OPEN_POSITIONS),
            "max_contracts": settings.AUTO_LIVE_MAX_CONTRACTS,
            "require_protection": settings.AUTO_LIVE_REQUIRE_PROTECTION,
            "live_trading_enabled": settings.LIVE_TRADING_ENABLED,
            "manual_open_enabled": settings.MANUAL_LIVE_ORDERS_ENABLED,
            "manual_close_enabled": settings.LIVE_MANUAL_CLOSE_ENABLED,
            "protective_orders_enabled": settings.LIVE_PROTECTIVE_ORDERS_ENABLED,
        }

    def _guard(self, source: str) -> None:
        normalized = source.strip().lower()
        if not settings.AUTO_LIVE_BOTS_ENABLED:
            raise AutoLiveBotError("AUTO_LIVE_BOTS_ENABLED=false")
        if normalized not in settings.AUTO_LIVE_ALLOWED_SOURCES:
            raise AutoLiveBotError(f"{normalized} canlı kaynak listesinde değil")
        if not settings.LIVE_TRADING_ENABLED:
            raise AutoLiveBotError("LIVE_TRADING_ENABLED=false")
        if not settings.MANUAL_LIVE_ORDERS_ENABLED:
            raise AutoLiveBotError(
                "MANUAL_LIVE_ORDERS_ENABLED=false. Ortak Gate emir kapısı kilitli."
            )
        if not settings.LIVE_MANUAL_CLOSE_ENABLED:
            raise AutoLiveBotError("LIVE_MANUAL_CLOSE_ENABLED=false")
        if settings.AUTO_LIVE_REQUIRE_PROTECTION and not settings.LIVE_PROTECTIVE_ORDERS_ENABLED:
            raise AutoLiveBotError("LIVE_PROTECTIVE_ORDERS_ENABLED=false")

    def _key(self, source: str, bot_id: str | int) -> str:
        return f"{source.strip().lower()}:{bot_id}"

    def _cooldown_left(self) -> int:
        raw = self._registry.get("last_open_at")
        if not raw:
            return 0
        elapsed = time.time() - float(raw)
        return max(0, int(settings.AUTO_LIVE_COOLDOWN_SECONDS - elapsed))

    def active_contracts(self) -> set[str]:
        """Return only contracts that are still open on Gate.io.

        Registry records can become stale when a position is closed directly
        on Gate.io, by a trigger order, or outside QuantumEdge. Before coin
        selection, reconcile the local registry with the exchange (cached for
        a few seconds) so stale BTC/ETH/SOL reservations cannot block every
        strategy.
        """
        with self._lock:
            now = time.time()
            if now - self._last_registry_sync_at >= 3.0:
                try:
                    exchange_positions = gate_live_client.get_positions()
                    exchange_active = {
                        self.normalize_contract(str(item.get("contract") or ""))
                        for item in exchange_positions
                        if float(item.get("size") or 0) != 0
                        and item.get("contract")
                    }

                    removed = []
                    for key, item in list(self._registry.get("positions", {}).items()):
                        contract = self.normalize_contract(
                            str((item or {}).get("contract") or "")
                        )
                        if not contract or contract not in exchange_active:
                            removed.append({"registry_key": key, "contract": contract})
                            self._registry.setdefault("positions", {}).pop(key, None)

                    if removed:
                        self._save_registry()
                        live_audit_log.event(
                            "AUTO_BOT_STALE_RESERVATIONS_REMOVED",
                            user_id=None,
                            payload={
                                "removed": removed,
                                "exchange_active_contracts": sorted(exchange_active),
                            },
                        )
                    self._last_registry_sync_at = now
                except Exception:
                    # Never clear reservations when the exchange cannot be
                    # reached. Fall back to the last known registry safely.
                    pass

            positions = self._registry.get("positions", {})
            return {
                self.normalize_contract(str(item.get("contract") or ""))
                for item in positions.values()
                if isinstance(item, dict) and item.get("contract")
            }

    def _resolve_leverage(
        self,
        contract: str,
        requested_leverage: int,
    ) -> dict[str, Any]:
        try:
            return gate_live_client.resolve_effective_leverage(
                contract,
                requested_leverage,
            )
        except (GateLiveReadOnlyError, GateLiveOrderError) as exc:
            raise AutoLiveBotError(
                f"Gate.io kaldıraç doğrulaması başarısız: {exc}"
            ) from exc

    @staticmethod
    def _safe_float(value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _resolve_affordable_margin(
        self,
        *,
        requested_margin_usd: float,
        leverage: int,
        account: dict[str, Any],
    ) -> dict[str, Any]:
        """
        İstenen marjini gerçek bakiye ve Risk Manager limitlerine uyarlar.

        Güvenlik tamponu olarak kullanılabilir bakiyenin en fazla %90'ı
        kullanılabilir. Tutar hiçbir zaman risk limitlerini aşmaz.
        """
        requested = max(1.0, float(requested_margin_usd))
        available = self._safe_float(account.get("available"), 0.0)

        risk_margin_limit = float(
            live_risk_manager.get_config().get(
                "max_margin_per_trade_usd",
                requested,
            )
        )
        risk_notional_limit = float(
            live_risk_manager.get_config().get(
                "max_notional_usd",
                requested * leverage,
            )
        )
        margin_by_notional = (
            risk_notional_limit / max(1, int(leverage))
        )
        margin_by_balance = max(0.0, available * 0.90)

        effective = min(
            requested,
            risk_margin_limit,
            margin_by_notional,
            margin_by_balance,
        )

        if effective < 1.0:
            raise AutoLiveBotError(
                "COIN_NOT_AFFORDABLE: Kullanılabilir bakiye "
                f"${available:.4f}; güvenli minimum 1 USDT marjin "
                "karşılanamıyor."
            )

        return {
            "requested_margin_usd": requested,
            "effective_margin_usd": round(effective, 8),
            "available_balance_usd": round(available, 8),
            "risk_margin_limit_usd": round(risk_margin_limit, 8),
            "risk_notional_limit_usd": round(risk_notional_limit, 8),
            "adjusted": effective < requested,
        }

    def _contracts_for_margin(
        self,
        *,
        contract_info: dict[str, Any],
        margin_usd: float,
        leverage: int,
    ) -> tuple[int, float, float]:
        mark = float(contract_info.get("mark_price") or 0)
        multiplier = float(contract_info.get("quanto_multiplier") or 1)
        if mark <= 0 or multiplier <= 0:
            raise AutoLiveBotError("Kontrat mark price veya multiplier geçersiz")

        target_notional = margin_usd * leverage
        raw_contracts = target_notional / (mark * multiplier)
        min_size = max(1, int(float(contract_info.get("order_size_min") or 1)))
        exchange_max = int(float(contract_info.get("order_size_max") or settings.AUTO_LIVE_MAX_CONTRACTS))
        allowed_max = min(exchange_max, settings.AUTO_LIVE_MAX_CONTRACTS)
        contracts = max(min_size, math.floor(raw_contracts))
        contracts = min(contracts, allowed_max)

        actual_notional = contracts * mark * multiplier
        actual_margin = actual_notional / leverage
        return contracts, actual_notional, actual_margin

    def open_position(
        self,
        *,
        source: str,
        bot_id: str | int,
        symbol: str,
        side: str,
        margin_usd: float,
        leverage: int,
        take_profit_percent: float,
        stop_loss_percent: float,
        user_id: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._guard(source)

            safe_contract = normalize_safe_contract(symbol)
            if not is_safe_coin(safe_contract):
                raise AutoLiveBotError(
                    f"UNSAFE_COIN_BLOCKED: {safe_contract} strict güvenli "
                    "coin havuzunda değil."
                )
            symbol = safe_contract
            key = self._key(source, bot_id)
            existing_record = self._registry.get("positions", {}).get(key)

            if existing_record:
                existing_contract = self.normalize_contract(
                    str(existing_record.get("contract") or "")
                )

                exchange_position_size = 0.0

                if existing_contract:
                    try:
                        exchange_position = gate_live_client.get_position(
                            existing_contract
                        )
                        exchange_position_size = float(
                            exchange_position.get("size") or 0
                        )
                    except GateLiveReadOnlyError as exc:
                        raise AutoLiveBotError(
                            "Registry kaydı doğrulanırken Gate.io pozisyonu "
                            f"okunamadı: {exc}"
                        ) from exc

                if exchange_position_size == 0:
                    # Registry'de kalan eski kayıt otomatik temizlenir.
                    self._registry.setdefault("positions", {}).pop(
                        key,
                        None,
                    )
                    self._save_registry()

                    live_audit_log.event(
                        "AUTO_BOT_STALE_REGISTRY_REMOVED",
                        user_id=user_id,
                        payload={
                            "source": source,
                            "bot_id": str(bot_id),
                            "registry_key": key,
                            "contract": existing_contract,
                            "reason": (
                                "Registry kaydı vardı fakat Gate.io'da "
                                "açık pozisyon bulunamadı"
                            ),
                        },
                    )
                else:
                    raise AutoLiveBotError(
                        "Bu bot için Gate.io'da açık canlı pozisyon var: "
                        f"{existing_contract} size={exchange_position_size}"
                    )

            max_open_positions = int(settings.AUTO_LIVE_MAX_OPEN_POSITIONS)

            if (
                len(self._registry.get("positions", {}))
                >= max_open_positions
            ):
                raise AutoLiveBotError(
                    "LIVE_SLOT_BUSY: Canlı botların tamamı çalışıyor; "
                    f"açık pozisyon slotu dolu "
                    f"({len(self._registry.get('positions', {}))}/"
                    f"{max_open_positions}). Bu bot sırada bekliyor."
                )
            cooldown = self._cooldown_left()
            if cooldown > 0:
                raise AutoLiveBotError(f"Global canlı bot cooldown: {cooldown} saniye")

            contract = self.normalize_contract(symbol)
            snapshot = gate_live_client.get_read_only_snapshot()
            contract_info = gate_live_client.get_contract(contract)

            requested_leverage = int(leverage)

            try:
                exchange_leverage = (
                    gate_live_client.set_and_verify_leverage(
                        contract,
                        requested_leverage,
                    )
                )
            except (
                GateLiveReadOnlyError,
                GateLiveOrderError,
            ) as exc:
                raise AutoLiveBotError(
                    f"Gate.io kaldıraç ayarı başarısız: {exc}"
                ) from exc

            effective_leverage = int(
                exchange_leverage["verified_leverage"]
            )
            leverage_resolution = {
                "effective_leverage": effective_leverage,
                "exchange_reported_leverage": effective_leverage,
                "source": "gate_set_and_verified",
                "warnings": [],
                "gate": exchange_leverage,
            }

            margin_resolution = self._resolve_affordable_margin(
                requested_margin_usd=float(margin_usd),
                leverage=effective_leverage,
                account=snapshot["account"],
            )

            contracts, notional, estimated_margin = self._contracts_for_margin(
                contract_info=contract_info,
                margin_usd=margin_resolution["effective_margin_usd"],
                leverage=effective_leverage,
            )

            available_balance = self._safe_float(
                snapshot["account"].get("available"),
                0.0,
            )
            risk_config = live_risk_manager.get_config()
            max_margin = float(
                risk_config.get(
                    "max_margin_per_trade_usd",
                    estimated_margin,
                )
            )
            max_notional = float(
                risk_config.get(
                    "max_notional_usd",
                    notional,
                )
            )

            if (
                estimated_margin > max_margin
                or notional > max_notional
                or estimated_margin > available_balance * 0.90
            ):
                raise AutoLiveBotError(
                    "COIN_NOT_AFFORDABLE: "
                    f"{contract} minimum kontratı yaklaşık "
                    f"${estimated_margin:.4f} marjin ve "
                    f"${notional:.4f} notional gerektiriyor. "
                    f"Kullanılabilir bakiye ${available_balance:.4f}, "
                    f"izin verilen marjin ${max_margin:.4f}, "
                    f"notional ${max_notional:.4f}. "
                    "Bot bu coini geçip başka coin aramalı."
                )

            prepared = gate_live_client.build_ioc_limit_order(
                contract=contract,
                side=side,
                contracts=contracts,
                max_slippage_percent=settings.LIVE_ORDER_DEFAULT_SLIPPAGE_PERCENT,
            )

            risk = live_risk_manager.preflight(
                {
                    "symbol": contract,
                    "side": side,
                    "margin_usd": estimated_margin,
                    "leverage": effective_leverage,
                    "stop_loss_percent": stop_loss_percent,
                    "take_profit_percent": take_profit_percent,
                    "requested_price": float(prepared["market"]["limit_price"]),
                    "mark_price": float(prepared["contract_info"]["mark_price"]),
                    "best_bid": float(prepared["market"]["best_bid"]),
                    "best_ask": float(prepared["market"]["best_ask"]),
                },
                positions=snapshot["positions"],
                account=snapshot["account"],
            )
            if risk["blockers"]:
                raise AutoLiveBotError("Risk reddi: " + " | ".join(risk["blockers"]))

            payload = dict(prepared["payload"])
            payload["text"] = f"t-qe-{str(bot_id)[:8]}-{int(time.time()) % 1000000}"
            order = gate_live_client.create_manual_futures_order(payload)
            order_id = order.get("id") or order.get("id_string")
            verified = live_core_manager.verify_order(order_id)

            requested_size = abs(float(payload["size"]))
            left = abs(float(verified.get("left") or 0))
            filled_contracts = max(0.0, requested_size - left)
            status = str(verified.get("status") or "").lower()
            if filled_contracts <= 0:
                raise AutoLiveBotError(
                    f"Canlı emir dolmadı. status={status}, left={left}"
                )

            position = gate_live_client.get_position(contract)
            position_size = float(position.get("size") or 0)
            if position_size == 0:
                raise AutoLiveBotError("Emir sonrası Gate.io pozisyonu doğrulanamadı")

            protection = None
            try:
                protection = live_core_manager.create_protection(
                    user_id=user_id or 0,
                    contract=contract,
                    take_profit_percent=float(take_profit_percent),
                    stop_loss_percent=float(stop_loss_percent),
                )
            except Exception as exc:
                if settings.AUTO_LIVE_REQUIRE_PROTECTION:
                    # Korumasız pozisyon bırakmamak için reduce-only kapatma dene.
                    try:
                        close_prepared = gate_live_client.build_reduce_only_close_order(
                            contract=contract,
                            max_slippage_percent=0.30,
                        )
                        close_payload = dict(close_prepared["payload"])
                        close_payload["text"] = f"t-qe-pf-{int(time.time()) % 1000000}"
                        gate_live_client.create_reduce_only_close_order(close_payload)
                    finally:
                        raise AutoLiveBotError(
                            f"TP/SL kurulamadı; acil kapatma denendi: {exc}"
                        ) from exc

            entry_price = float(
                position.get("entry_price")
                or verified.get("fill_price")
                or verified.get("price")
                or prepared["market"]["limit_price"]
            )
            multiplier = float(contract_info.get("quanto_multiplier") or 1)
            synthetic_quantity = abs(position_size) * multiplier
            record = {
                "source": source,
                "bot_id": str(bot_id),
                "contract": contract,
                "side": "LONG" if position_size > 0 else "SHORT",
                "entry_price": entry_price,
                "position_size": position_size,
                "contracts": filled_contracts,
                "synthetic_quantity": synthetic_quantity,
                "margin_usd": estimated_margin,
                "requested_margin_usd": float(margin_usd),
                "margin_resolution": margin_resolution,
                "notional_usd": notional,
                "leverage": effective_leverage,
                "leverage_resolution": leverage_resolution,
                "take_profit_percent": take_profit_percent,
                "stop_loss_percent": stop_loss_percent,
                "order_id": order_id,
                "opened_at": time.time(),
            }
            self._registry.setdefault("positions", {})[key] = record
            self._registry["last_open_at"] = time.time()
            self._save_registry()
            live_audit_log.event(
                "AUTO_BOT_LIVE_OPEN",
                user_id=user_id,
                payload={
                    "record": record,
                    "order": order,
                    "verified": verified,
                    "protection": protection,
                },
            )
            return {
                "message": "Gate.io canlı bot pozisyonu açıldı",
                "mode": "LIVE",
                "exchange": "GATE_IO",
                "record": record,
                "order": order,
                "verified": verified,
                "protection": protection,
                "entry_price": entry_price,
                "quantity": synthetic_quantity,
            }

    def close_position(
        self,
        *,
        source: str,
        bot_id: str | int,
        contract: str | None = None,
        reason: str = "BOT_CLOSE",
        user_id: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._guard(source)
            key = self._key(source, bot_id)
            record = self._registry.get("positions", {}).get(key)
            wanted = self.normalize_contract(contract or (record or {}).get("contract", ""))
            if not wanted:
                raise AutoLiveBotError("Kapatılacak kontrat bulunamadı")

            # Tetik emirlerini önce iptal et, sonra reduce-only kapat.
            cancelled_protection = gate_live_client.cancel_all_price_orders(wanted)
            prepared = gate_live_client.build_reduce_only_close_order(
                contract=wanted,
                max_slippage_percent=0.30,
            )
            payload = dict(prepared["payload"])
            payload["text"] = f"t-qe-cl-{int(time.time()) % 1000000}"
            order = gate_live_client.create_reduce_only_close_order(payload)
            order_id = order.get("id") or order.get("id_string")
            verified = live_core_manager.verify_order(order_id)
            position_after = gate_live_client.get_position(wanted)
            remaining = float(position_after.get("size") or 0)

            if remaining == 0:
                self._registry.setdefault("positions", {}).pop(key, None)
                self._save_registry()

            result = {
                "message": reason,
                "mode": "LIVE",
                "contract": wanted,
                "order": order,
                "verified": verified,
                "remaining_position_size": remaining,
                "cancelled_protection": cancelled_protection,
            }
            live_audit_log.event(
                "AUTO_BOT_LIVE_CLOSE",
                user_id=user_id,
                payload={
                    "source": source,
                    "bot_id": str(bot_id),
                    "reason": reason,
                    **result,
                },
            )
            return result

    def synchronize(self) -> dict[str, Any]:
        with self._lock:
            positions = gate_live_client.get_positions()
            active = {
                self.normalize_contract(str(item.get("contract") or "")):
                float(item.get("size") or 0)
                for item in positions
                if float(item.get("size") or 0) != 0
            }

            stale: list[dict[str, Any]] = []

            for key, record in list(
                self._registry.get("positions", {}).items()
            ):
                contract = self.normalize_contract(
                    str(record.get("contract") or "")
                )

                if active.get(contract, 0) == 0:
                    stale.append(
                        {
                            "registry_key": key,
                            "contract": contract,
                            "bot_id": record.get("bot_id"),
                            "source": record.get("source"),
                        }
                    )
                    self._registry["positions"].pop(key, None)

            if stale:
                self._save_registry()

                live_audit_log.event(
                    "AUTO_BOT_REGISTRY_SYNCHRONIZED",
                    user_id=None,
                    payload={
                        "removed_stale_records": stale,
                        "exchange_active_positions": active,
                    },
                )

            return {
                "registry": self._registry,
                "exchange_active_positions": active,
                "removed_stale_registry_records": stale,
            }

    def status(self) -> dict[str, Any]:
        return {
            "capabilities": self.capabilities(),
            "registry": self._registry,
        }


auto_live_bot_executor = AutoLiveBotExecutor()
