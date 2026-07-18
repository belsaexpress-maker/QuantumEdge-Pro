from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from app.core.settings import settings


@dataclass
class RiskConfig:
    max_margin_per_trade_usd: float
    max_notional_usd: float
    max_leverage: int
    max_open_positions: int
    daily_loss_limit_usd: float
    max_consecutive_losses: int
    cooldown_seconds: int
    max_spread_percent: float
    max_slippage_percent: float
    require_stop_loss: bool


@dataclass
class RiskRuntimeState:
    trading_day: str
    daily_realized_pnl: float = 0.0
    consecutive_losses: int = 0
    last_trade_at: str | None = None
    emergency_stop: bool = False
    emergency_reason: str | None = None
    emergency_at: str | None = None


class LiveRiskManager:
    """
    Canlı emirlerden önce çalışan merkezi güvenlik katmanı.

    Aşama 2'de emir göndermez. Yalnızca:
    - kuralları saklar,
    - canlı hesap durumunu değerlendirir,
    - emri ACCEPT/REJECT olarak sınıflandırır,
    - emergency-stop kilidini yönetir.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state_path = self._resolve_state_path()
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        self.config = self._default_config()
        self.state = self._load_state()
        self._roll_day_if_needed()

    def _resolve_state_path(self) -> Path:
        configured = Path(settings.RISK_STATE_FILE)
        if configured.is_absolute():
            return configured

        backend_root = Path(__file__).resolve().parents[2]
        if configured.parts and configured.parts[0].lower() == "backend":
            configured = Path(*configured.parts[1:])
        return backend_root / configured

    def _default_config(self) -> RiskConfig:
        return RiskConfig(
            max_margin_per_trade_usd=settings.RISK_MAX_MARGIN_PER_TRADE_USD,
            max_notional_usd=settings.RISK_MAX_NOTIONAL_USD,
            max_leverage=settings.RISK_MAX_LEVERAGE,
            max_open_positions=settings.RISK_MAX_OPEN_POSITIONS,
            daily_loss_limit_usd=settings.RISK_DAILY_LOSS_LIMIT_USD,
            max_consecutive_losses=settings.RISK_MAX_CONSECUTIVE_LOSSES,
            cooldown_seconds=settings.RISK_COOLDOWN_SECONDS,
            max_spread_percent=settings.RISK_MAX_SPREAD_PERCENT,
            max_slippage_percent=settings.RISK_MAX_SLIPPAGE_PERCENT,
            require_stop_loss=settings.RISK_REQUIRE_STOP_LOSS,
        )

    def _fresh_state(self) -> RiskRuntimeState:
        return RiskRuntimeState(trading_day=date.today().isoformat())

    def _load_state(self) -> RiskRuntimeState:
        if not self._state_path.exists():
            state = self._fresh_state()
            self._save_state_value(state)
            return state

        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
            return RiskRuntimeState(
                trading_day=str(payload.get("trading_day") or date.today().isoformat()),
                daily_realized_pnl=float(payload.get("daily_realized_pnl") or 0),
                consecutive_losses=int(payload.get("consecutive_losses") or 0),
                last_trade_at=payload.get("last_trade_at"),
                emergency_stop=bool(payload.get("emergency_stop", False)),
                emergency_reason=payload.get("emergency_reason"),
                emergency_at=payload.get("emergency_at"),
            )
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return self._fresh_state()

    def _save_state_value(self, state: RiskRuntimeState) -> None:
        temp = self._state_path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(asdict(state), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temp.replace(self._state_path)

    def _save_state(self) -> None:
        self._save_state_value(self.state)

    def _roll_day_if_needed(self) -> None:
        today = date.today().isoformat()
        if self.state.trading_day != today:
            self.state = self._fresh_state()
            self._save_state()

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            return asdict(self.config)

    def update_config(self, values: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.config = RiskConfig(**values)
            return asdict(self.config)

    def get_status(
        self,
        *,
        positions: list[dict[str, Any]],
        account: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._roll_day_if_needed()
            active_positions = [
                p for p in positions if float(p.get("size") or 0) != 0
            ]
            daily_loss_used = max(0.0, -self.state.daily_realized_pnl)
            daily_loss_remaining = max(
                0.0,
                self.config.daily_loss_limit_usd - daily_loss_used,
            )
            return {
                "config": asdict(self.config),
                "runtime": asdict(self.state),
                "open_positions": len(active_positions),
                "max_open_positions": self.config.max_open_positions,
                "daily_loss_used_usd": round(daily_loss_used, 8),
                "daily_loss_remaining_usd": round(daily_loss_remaining, 8),
                "account_available": (account or {}).get("available"),
                "live_execution_ready": False,
                "reason": "Aşama 2: gerçek emir motoru henüz kapalı",
            }

    def preflight(
        self,
        request: dict[str, Any],
        *,
        positions: list[dict[str, Any]],
        account: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._roll_day_if_needed()

            blockers: list[str] = []
            warnings: list[str] = []

            symbol = str(request["symbol"]).upper()
            margin = float(request["margin_usd"])
            leverage = int(request["leverage"])
            notional = margin * leverage

            active_positions = [
                p for p in positions if float(p.get("size") or 0) != 0
            ]
            active_symbols = {
                str(p.get("contract") or "").upper()
                for p in active_positions
            }

            if self.state.emergency_stop:
                blockers.append(
                    f"Acil durdurma aktif: {self.state.emergency_reason or 'neden belirtilmedi'}"
                )

            if margin > self.config.max_margin_per_trade_usd:
                blockers.append(
                    f"Marjin ${margin:.4f}, izin verilen ${self.config.max_margin_per_trade_usd:.4f} sınırını aşıyor"
                )

            if leverage > self.config.max_leverage:
                blockers.append(
                    f"Kaldıraç {leverage}x, izin verilen {self.config.max_leverage}x sınırını aşıyor"
                )

            if notional > self.config.max_notional_usd:
                blockers.append(
                    f"Notional ${notional:.4f}, ${self.config.max_notional_usd:.4f} sınırını aşıyor"
                )

            if len(active_positions) >= self.config.max_open_positions:
                blockers.append(
                    f"Maksimum açık pozisyon sınırına ulaşıldı ({len(active_positions)}/{self.config.max_open_positions})"
                )

            if symbol in active_symbols:
                blockers.append(
                    f"{symbol} üzerinde zaten açık pozisyon var"
                )

            if self.config.require_stop_loss and not request.get("stop_loss_percent"):
                blockers.append("Stop-loss zorunlu")

            daily_loss_used = max(0.0, -self.state.daily_realized_pnl)
            if daily_loss_used >= self.config.daily_loss_limit_usd:
                blockers.append(
                    f"Günlük zarar limiti doldu (${daily_loss_used:.4f})"
                )

            if self.state.consecutive_losses >= self.config.max_consecutive_losses:
                blockers.append(
                    f"Art arda zarar limiti doldu ({self.state.consecutive_losses})"
                )

            cooldown_left = self._cooldown_left_seconds()
            if cooldown_left > 0:
                blockers.append(
                    f"Cooldown devam ediyor: {cooldown_left} saniye"
                )

            available = self._safe_float((account or {}).get("available"))
            if available is not None and margin > available:
                blockers.append(
                    f"Yeterli kullanılabilir bakiye yok: ${available:.4f}"
                )

            spread_percent = self._spread_percent(
                request.get("best_bid"),
                request.get("best_ask"),
            )
            if spread_percent is not None:
                if spread_percent > self.config.max_spread_percent:
                    blockers.append(
                        f"Spread %{spread_percent:.4f}, izin verilen %{self.config.max_spread_percent:.4f} sınırını aşıyor"
                    )
            else:
                warnings.append("Spread verisi sağlanmadı")

            slippage_percent = self._slippage_percent(
                request.get("requested_price"),
                request.get("mark_price"),
            )
            if slippage_percent is not None:
                if slippage_percent > self.config.max_slippage_percent:
                    blockers.append(
                        f"Fiyat sapması %{slippage_percent:.4f}, izin verilen %{self.config.max_slippage_percent:.4f} sınırını aşıyor"
                    )
            else:
                warnings.append("Requested/mark price verisi sağlanmadı")

            # Aşama 2'nin sert kilidi: preflight geçse bile gerçek emir kapalıdır.
            warnings.append(
                "Aşama 2 güvenlik testi: gerçek emir gönderme özelliği bulunmuyor"
            )

            return {
                "decision": "REJECT" if blockers else "PASS_SIMULATION",
                "approved_for_live_execution": False,
                "simulation_only": True,
                "symbol": symbol,
                "side": request["side"],
                "margin_usd": margin,
                "leverage": leverage,
                "notional_usd": round(notional, 8),
                "spread_percent": spread_percent,
                "slippage_percent": slippage_percent,
                "blockers": blockers,
                "warnings": warnings,
                "risk_config": asdict(self.config),
                "runtime": asdict(self.state),
            }

    def record_trade_result(
        self,
        *,
        realized_pnl: float,
        symbol: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._roll_day_if_needed()
            self.state.daily_realized_pnl += float(realized_pnl)
            self.state.last_trade_at = datetime.now(UTC).isoformat()

            if realized_pnl < 0:
                self.state.consecutive_losses += 1
            elif realized_pnl > 0:
                self.state.consecutive_losses = 0

            if (
                max(0.0, -self.state.daily_realized_pnl)
                >= self.config.daily_loss_limit_usd
            ):
                self._activate_emergency_stop(
                    "Günlük zarar limiti otomatik olarak aşıldı"
                )

            if (
                self.state.consecutive_losses
                >= self.config.max_consecutive_losses
            ):
                self._activate_emergency_stop(
                    "Art arda zarar limiti otomatik olarak aşıldı"
                )

            self._save_state()
            return {
                "recorded": True,
                "symbol": symbol,
                "note": note,
                "runtime": asdict(self.state),
            }

    def emergency_stop(self, reason: str) -> dict[str, Any]:
        with self._lock:
            self._activate_emergency_stop(reason)
            self._save_state()
            return asdict(self.state)

    def reset_emergency_stop(self, confirmation: str) -> dict[str, Any]:
        expected = "RESET RISK LOCK"
        if confirmation.strip().upper() != expected:
            raise ValueError(
                f"Onay metni tam olarak '{expected}' olmalı"
            )

        with self._lock:
            self.state.emergency_stop = False
            self.state.emergency_reason = None
            self.state.emergency_at = None
            self.state.consecutive_losses = 0
            self._save_state()
            return asdict(self.state)

    def _activate_emergency_stop(self, reason: str) -> None:
        self.state.emergency_stop = True
        self.state.emergency_reason = reason
        self.state.emergency_at = datetime.now(UTC).isoformat()

    def _cooldown_left_seconds(self) -> int:
        if not self.state.last_trade_at or self.config.cooldown_seconds <= 0:
            return 0
        try:
            last = datetime.fromisoformat(self.state.last_trade_at)
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            elapsed = (datetime.now(UTC) - last).total_seconds()
            return max(0, int(self.config.cooldown_seconds - elapsed))
        except ValueError:
            return 0

    @staticmethod
    def _safe_float(value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _spread_percent(cls, bid: Any, ask: Any) -> float | None:
        bid_value = cls._safe_float(bid)
        ask_value = cls._safe_float(ask)
        if bid_value is None or ask_value is None or bid_value <= 0:
            return None
        midpoint = (bid_value + ask_value) / 2
        if midpoint <= 0:
            return None
        return round(((ask_value - bid_value) / midpoint) * 100, 8)

    @classmethod
    def _slippage_percent(cls, requested: Any, mark: Any) -> float | None:
        requested_value = cls._safe_float(requested)
        mark_value = cls._safe_float(mark)
        if (
            requested_value is None
            or mark_value is None
            or mark_value <= 0
        ):
            return None
        return round(
            abs(requested_value - mark_value) / mark_value * 100,
            8,
        )


live_risk_manager = LiveRiskManager()
