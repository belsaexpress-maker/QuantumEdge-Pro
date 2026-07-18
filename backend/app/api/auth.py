from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_password_reset_token,
    decode_access_token,
    decode_password_reset_token,
    hash_password,
    password_hash_fingerprint,
    verify_password,
)
from app.database.database import get_db
from app.models.user import User
from app.services.password_reset_mail import (
    build_reset_url,
    send_password_reset_email,
)
import os
from app.repositories.user_repository import (
    create_local_user,
    email_exists,
    get_stored_password_hash,
    get_user_by_email,
    get_user_by_id,
    get_user_by_login,
    mark_login,
    normalize_username,
    update_user_password,
    username_exists,
)
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
    UserResponse,
    UsernameAvailabilityResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def build_auth_response(user: User) -> AuthResponse:
    token = create_access_token(
        user_id=user.id,
        email=user.email,
        username=user.username,
    )

    return AuthResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Oturum bilgisi bulunamadı.",
        )

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz veya süresi dolmuş token.",
        )

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz token içeriği.",
        )

    user = get_user_by_id(db, user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı bulunamadı veya pasif.",
        )

    return user


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):
    username = normalize_username(payload.username)
    email = str(payload.email).strip().lower()

    if username_exists(db, username):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu kullanıcı adı zaten kullanılıyor.",
        )

    if email_exists(db, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi zaten kayıtlı.",
        )

    try:
        user = create_local_user(
            db,
            username=username,
            email=email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
        )
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kullanıcı adı veya e-posta zaten kayıtlı.",
        ) from exc

    return build_auth_response(user)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    user = get_user_by_login(db, payload.login)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı/e-posta veya şifre hatalı.",
        )

    stored_hash = get_stored_password_hash(user)

    if not verify_password(payload.password, stored_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı/e-posta veya şifre hatalı.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Kullanıcı hesabı pasif.",
        )

    mark_login(db, user)
    return build_auth_response(user)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@router.get(
    "/username-available/{username}",
    response_model=UsernameAvailabilityResponse,
)
def username_available(
    username: str,
    db: Session = Depends(get_db),
):
    normalized = normalize_username(username)

    return UsernameAvailabilityResponse(
        username=normalized,
        available=not username_exists(db, normalized),
    )



@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    Hesap var/yok bilgisini dışarı sızdırmamak için her zaman aynı genel
    mesajı döndürür.
    """
    generic_message = (
        "E-posta kayıtlıysa şifre sıfırlama bağlantısı gönderildi."
    )
    user = get_user_by_email(db, str(payload.email))

    if not user or not user.is_active:
        return ForgotPasswordResponse(message=generic_message)

    stored_hash = get_stored_password_hash(user)
    token = create_password_reset_token(
        user_id=user.id,
        email=user.email,
        password_fingerprint=password_hash_fingerprint(stored_hash),
    )
    reset_url = build_reset_url(token)
    sent = send_password_reset_email(
        recipient=user.email,
        reset_url=reset_url,
        expires_in_minutes=30,
    )

    debug_enabled = (
        os.getenv("PASSWORD_RESET_DEBUG", "true")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )

    return ForgotPasswordResponse(
        message=(
            generic_message
            if sent
            else (
                "SMTP ayarlanmadığı için yerel sıfırlama bağlantısı "
                "oluşturuldu."
                if debug_enabled
                else generic_message
            )
        ),
        reset_url=reset_url if debug_enabled else None,
    )


@router.post(
    "/reset-password",
    response_model=ResetPasswordResponse,
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    token_payload = decode_password_reset_token(payload.token)

    if not token_payload:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Şifre sıfırlama bağlantısı geçersiz veya süresi dolmuş.",
        )

    try:
        user_id = int(token_payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Şifre sıfırlama tokenı geçersiz.",
        )

    user = get_user_by_id(db, user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Kullanıcı bulunamadı veya pasif.",
        )

    if str(token_payload.get("email", "")).lower() != user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Şifre sıfırlama tokenı kullanıcıyla eşleşmiyor.",
        )

    current_fingerprint = password_hash_fingerprint(
        get_stored_password_hash(user)
    )

    if token_payload.get("pwd") != current_fingerprint:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Bu sıfırlama bağlantısı daha önce kullanılmış "
                "veya şifre değiştirilmiş."
            ),
        )

    if verify_password(payload.password, get_stored_password_hash(user)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yeni şifre eski şifreyle aynı olamaz.",
        )

    update_user_password(
        db,
        user,
        hash_password(payload.password),
    )

    return ResetPasswordResponse(
        message="Şifreniz başarıyla güncellendi. Yeni şifrenizle giriş yapabilirsiniz."
    )
