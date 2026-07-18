from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path
from typing import Any

from app.core.settings import settings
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
            "max_open_positions": int(
                getattr(
                    settings,
                    "AUTO_LIVE_MAX_OPEN_POSITIONS",
                    settings.AUTO_LIVE_MAX_RUNNING_BOTS,
                )
            ),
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

    def _resolve_requested_margin(
        self,
        *,
        requested_margin_usd: float,
        leverage: int,
        account: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Kartta girilen tutarı gerçek hedef marjin olarak doğrular.

        Tutar sessizce küçültülmez. Bakiye veya Risk Manager limiti
        yetmiyorsa emir açılmaz.
        """
        requested = float(requested_margin_usd)

        if requested < 1.0:
            raise AutoLiveBotError(
                "İstenen marjin minimum 1 USDT olmalı."
            )

        available = self._safe_float(account.get("available"), 0.0)
        risk_config = live_risk_manager.get_config()

        risk_margin_limit = float(
            risk_config.get("max_margin_per_trade_usd", requested)
        )
        risk_notional_limit = float(
            risk_config.get(
                "max_notional_usd",
                requested * leverage,
            )
        )

        requested_notional = requested * max(1, int(leverage))
        safe_balance_limit = available * 0.95

        blockers: list[str] = []

        if requested > risk_margin_limit:
            blockers.append(
                f"İstenen marjin ${requested:.4f}, "
                f"Risk Manager limiti ${risk_margin_limit:.4f}"
            )

        if requested_notional > risk_notional_limit:
            blockers.append(
                f"İstenen notional ${requested_notional:.4f}, "
                f"Risk Manager limiti ${risk_notional_limit:.4f}"
            )

        if requested > safe_balance_limit:
            blockers.append(
                f"İstenen marjin ${requested:.4f}, kullanılabilir "
                f"bakiye güvenli sınırı ${safe_balance_limit:.4f}"
            )

        if blockers:
            raise AutoLiveBotError(
                "CARD_MARGIN_REJECTED: " + " | ".join(blockers)
            )

        return {
            "requested_margin_usd": round(requested, 8),
            "effective_margin_usd": round(requested, 8),
            "requested_notional_usd": round(requested_notional, 8),
            "available_balance_usd": round(available, 8),
            "risk_margin_limit_usd": round(risk_margin_limit, 8),
            "risk_notional_limit_usd": round(risk_notional_limit, 8),
            "adjusted": False,
        }

    def _contracts_for_margin(
        self,
        *,
        contract_info: dict[str, Any],
        margin_usd: float,
        leverage: int,
    ) -> tuple[int, float, float, float]:
        """
        Hedef marjine en yakın tam kontrat miktarını hesaplar.

        Sabit 1 kontrat sınırı kullanılmaz. Sınırlar:
        - Gate.io order_size_min/order_size_max
        - Risk Manager max_notional
        - Marjin toleransı
        """
        mark = float(contract_info.get("mark_price") or 0)
        multiplier = float(
            contract_info.get("quanto_multiplier") or 1
        )

        if mark <= 0 or multiplier <= 0:
            raise AutoLiveBotError(
                "Kontrat mark price veya multiplier geçersiz"
            )

        leverage_value = max(1, int(leverage))
        contract_value = mark * multiplier
        target_notional = float(margin_usd) * leverage_value
        raw_contracts = target_notional / contract_value

        min_size = max(
            1,
            int(float(contract_info.get("order_size_min") or 1)),
        )
        exchange_max = max(
            min_size,
            int(
                float(
                    contract_info.get("order_size_max")
                    or 1_000_000_000
                )
            ),
        )

        risk_config = live_risk_manager.get_config()
        max_notional = float(
            risk_config.get("max_notional_usd", target_notional)
        )
        risk_contract_max = max(
            min_size,
            int(math.floor(max_notional / contract_value)),
        )
        allowed_max = min(exchange_max, risk_contract_max)

        candidates = {
            max(min_size, min(allowed_max, int(math.floor(raw_contracts)))),
            max(min_size, min(allowed_max, int(math.ceil(raw_contracts)))),
            max(min_size, min(allowed_max, int(round(raw_contracts)))),
        }

        best_contracts: int | None = None
        best_notional = 0.0
        best_margin = 0.0
        best_difference = float("inf")

        for candidate in sorted(candidates):
            actual_notional = candidate * contract_value
            actual_margin = actual_notional / leverage_value
            difference_percent = (
                abs(actual_margin - margin_usd)
                / margin_usd
                * 100.0
            )

            if difference_percent < best_difference:
                best_contracts = candidate
                best_notional = actual_notional
                best_margin = actual_margin
                best_difference = difference_percent

        if best_contracts is None:
            raise AutoLiveBotError(
                "COIN_MARGIN_MISMATCH: Kontrat miktarı hesaplanamadı."
            )

        tolerance_percent = float(
            settings.AUTO_LIVE_MARGIN_TOLERANCE_PERCENT
        )

        if best_difference > tolerance_percent:
            raise AutoLiveBotError(
                "COIN_MARGIN_MISMATCH: "
                f"İstenen marjin ${margin_usd:.4f}, bu coinin "
                f"tam kontrat yapısıyla en yakın marjin "
                f"${best_margin:.4f}; sapma %{best_difference:.2f}, "
                f"izin verilen %{tolerance_percent:.2f}. "
                "Bot başka coin aramalı."
            )

        return (
            best_contracts,
            best_notional,
            best_margin,
            best_difference,
        )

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

            max_open_positions = int(
                getattr(
                    settings,
                    "AUTO_LIVE_MAX_OPEN_POSITIONS",
                    settings.AUTO_LIVE_MAX_RUNNING_BOTS,
                )
            )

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

            margin_resolution = self._resolve_requested_margin(
                requested_margin_usd=float(margin_usd),
                leverage=effective_leverage,
                account=snapshot["account"],
            )

            (
                contracts,
                notional,
                estimated_margin,
                margin_difference_percent,
            ) = self._contracts_for_margin(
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

            if estimated_margin > max_margin:
                raise AutoLiveBotError(
                    "CARD_MARGIN_REJECTED: Hesaplanan marjin "
                    f"${estimated_margin:.4f}, izin verilen "
                    f"${max_margin:.4f} sınırını aşıyor."
                )

            if notional > max_notional:
                raise AutoLiveBotError(
                    "CARD_MARGIN_REJECTED: Hesaplanan notional "
                    f"${notional:.4f}, izin verilen "
                    f"${max_notional:.4f} sınırını aşıyor."
                )

            if estimated_margin > available_balance * 0.95:
                raise AutoLiveBotError(
                    "CARD_MARGIN_REJECTED: Hesaplanan marjin "
                    f"${estimated_margin:.4f}, kullanılabilir bakiye "
                    f"${available_balance:.4f} için yüksek."
                )

            prepared = gate_live_client.build_ioc_limit_order(
                contract=contract,
                side=side,
                contracts=contracts,
                max_slippage_percent=settings.LIVE_ORDER_DEFAULT_SLIPPAGE_PERCENT,
                enforce_configured_contract_limit=False,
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

            gate_actual_margin = self._safe_float(
                position.get("margin"),
                0.0,
            )
            if gate_actual_margin <= 0:
                position_value = abs(
                    self._safe_float(
                        position.get("value"),
                        notional,
                    )
                )
                gate_actual_margin = (
                    position_value / effective_leverage
                    if effective_leverage > 0
                    else estimated_margin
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
                "estimated_margin_usd": estimated_margin,
                "gate_actual_margin_usd": round(gate_actual_margin, 8),
                "margin_difference_percent": margin_difference_percent,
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
