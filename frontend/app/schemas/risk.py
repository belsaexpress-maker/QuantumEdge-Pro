from pydantic import BaseModel, Field, field_validator


class RiskConfigUpdate(BaseModel):
    max_margin_per_trade_usd: float = Field(ge=1, le=10000)
    max_notional_usd: float = Field(ge=1, le=1000000)
    max_leverage: int = Field(ge=1, le=20)
    max_open_positions: int = Field(ge=1, le=20)
    daily_loss_limit_usd: float = Field(ge=0.1, le=100000)
    max_consecutive_losses: int = Field(ge=1, le=20)
    cooldown_seconds: int = Field(ge=0, le=86400)
    max_spread_percent: float = Field(ge=0.01, le=10)
    max_slippage_percent: float = Field(ge=0.01, le=10)
    require_stop_loss: bool = True


class RiskPreflightRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    side: str = Field(min_length=3, max_length=10)
    margin_usd: float = Field(gt=0)
    leverage: int = Field(ge=1, le=100)
    stop_loss_percent: float | None = Field(default=None, gt=0, le=100)
    take_profit_percent: float | None = Field(default=None, gt=0, le=100)
    requested_price: float | None = Field(default=None, gt=0)
    mark_price: float | None = Field(default=None, gt=0)
    best_bid: float | None = Field(default=None, gt=0)
    best_ask: float | None = Field(default=None, gt=0)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("side")
    @classmethod
    def normalize_side(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"BUY", "SELL", "LONG", "SHORT"}:
            raise ValueError("side BUY, SELL, LONG veya SHORT olmalı")
        return normalized


class RiskEventRequest(BaseModel):
    realized_pnl: float
    symbol: str | None = Field(default=None, max_length=30)
    note: str | None = Field(default=None, max_length=250)


class EmergencyResetRequest(BaseModel):
    confirmation: str = Field(min_length=5, max_length=100)
