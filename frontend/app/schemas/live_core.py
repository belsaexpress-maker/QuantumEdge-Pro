from pydantic import BaseModel, Field, field_validator


class LiveClosePreviewRequest(BaseModel):
    contract: str = Field(min_length=3, max_length=30)
    max_slippage_percent: float = Field(default=0.20, gt=0.01, le=2.0)

    @field_validator("contract")
    @classmethod
    def normalize_contract(cls, value: str) -> str:
        return value.strip().upper().replace("/", "_").replace("-", "_")


class LiveCloseArmRequest(LiveClosePreviewRequest):
    acknowledgement: str = Field(min_length=10, max_length=200)


class LiveCloseExecuteRequest(BaseModel):
    arm_token: str = Field(min_length=20, max_length=200)
    confirmation_code: str = Field(min_length=6, max_length=20)
    final_confirmation: str = Field(min_length=10, max_length=100)


class ProtectiveOrdersRequest(BaseModel):
    contract: str = Field(min_length=3, max_length=30)
    take_profit_percent: float = Field(gt=0.05, le=100)
    stop_loss_percent: float = Field(gt=0.05, le=100)

    @field_validator("contract")
    @classmethod
    def normalize_contract(cls, value: str) -> str:
        return value.strip().upper().replace("/", "_").replace("-", "_")


class CancelOpenOrdersRequest(BaseModel):
    contract: str | None = Field(default=None, min_length=3, max_length=30)
    confirmation: str = Field(min_length=10, max_length=100)


class EmergencyFlattenRequest(BaseModel):
    confirmation: str = Field(min_length=10, max_length=100)
    max_slippage_percent: float = Field(default=0.30, gt=0.01, le=2.0)
