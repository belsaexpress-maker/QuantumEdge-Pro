from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        normalized = value.strip().lower()

        if not normalized.replace("_", "").replace(".", "").isalnum():
            raise ValueError(
                "Kullanıcı adı yalnızca harf, rakam, nokta ve alt çizgi içerebilir."
            )

        return normalized


class LoginRequest(BaseModel):
    login: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str | None
    email: EmailStr
    full_name: str | None
    picture: str | None
    auth_provider: str
    role: str
    is_active: bool


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UsernameAvailabilityResponse(BaseModel):
    username: str
    available: bool



class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    reset_url: str | None = None
    expires_in_minutes: int = 30


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=4096)
    password: str = Field(min_length=8, max_length=128)
    password_again: str = Field(min_length=8, max_length=128)

    @field_validator("password_again")
    @classmethod
    def passwords_match(cls, value: str, info):
        password = info.data.get("password")
        if password and value != password:
            raise ValueError("Şifreler birbiriyle aynı değil.")
        return value


class ResetPasswordResponse(BaseModel):
    message: str
