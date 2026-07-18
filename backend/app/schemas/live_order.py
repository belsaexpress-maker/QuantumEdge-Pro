from pydantic import BaseModel, Field, field_validator


class ManualLiveOrderPreviewRequest(BaseModel):
    contract: str = Field(min_length=3, max_length=30)
    side: str = Field(min_length=3, max_length=10)
    contracts: int = Field(ge=1, le=100000)
    expected_leverage: int = Field(ge=1, le=20)
    stop_loss_percent: float = Field(gt=0, le=100)
    take_profit_percent: float = Field(gt=0, le=100)
    max_slippage_percent: float = Field(gt=0.01, le=2.0)

    @field_validator("contract")
    @classmethod
    def normalize_contract(cls, value: str) -> str:
        return value.strip().upper().replace("/", "_").replace("-", "_")

    @field_validator("side")
    @classmethod
    def normalize_side(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"BUY", "SELL", "LONG", "SHORT"}:
            raise ValueError("side BUY, SELL, LONG veya SHORT olmalı")
        return normalized


class ManualLiveOrderArmRequest(ManualLiveOrderPreviewRequest):
    acknowledgement: str = Field(min_length=10, max_length=200)


class ManualLiveOrderExecuteRequest(BaseModel):
    arm_token: str = Field(min_length=20, max_length=200)
    confirmation_code: str = Field(min_length=6, max_length=20)
    final_confirmation: str = Field(min_length=10, max_length=100)
