from pydantic import BaseModel, EmailStr, Field, field_validator


class ProfileResponse(BaseModel):
    id: int
    username: str | None
    email: EmailStr
    full_name: str | None
    picture: str | None
    auth_provider: str
    role: str
    is_active: bool
    created_at: str | None
    updated_at: str | None
    last_login_at: str | None


class ProfileUpdateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str | None = Field(default=None, max_length=150)
    picture: str | None = Field(default=None, max_length=500)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        normalized = value.strip().lower()

        if not normalized.replace("_", "").replace(".", "").isalnum():
            raise ValueError(
                "Kullanıcı adı yalnızca harf, rakam, nokta ve alt çizgi içerebilir."
            )

        return normalized


class EmailChangeRequest(BaseModel):
    new_email: EmailStr
    current_password: str = Field(min_length=1, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    new_password_again: str = Field(min_length=8, max_length=128)


class PasswordChangeResponse(BaseModel):
    message: str


class AccountSummaryResponse(BaseModel):
    user_id: int
    username: str | None
    email: EmailStr
    role: str
    auth_provider: str
    is_active: bool
    created_at: str | None
    last_login_at: str | None
    account_age_days: int
