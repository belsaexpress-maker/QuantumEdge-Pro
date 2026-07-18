from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.security import hash_password, verify_password
from app.database.database import get_db
from app.models.user import User
from app.repositories.user_repository import (
    get_user_by_email,
    get_user_by_username,
)
from app.schemas.profile import (
    AccountSummaryResponse,
    EmailChangeRequest,
    PasswordChangeRequest,
    PasswordChangeResponse,
    ProfileResponse,
    ProfileUpdateRequest,
)

router = APIRouter(prefix="/profile", tags=["Profile"])


def serialize_datetime(value) -> str | None:
    if value is None:
        return None

    try:
        return value.isoformat()
    except AttributeError:
        return str(value)


def build_profile_response(user: User) -> ProfileResponse:
    return ProfileResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        picture=user.picture,
        auth_provider=user.auth_provider or "local",
        role=user.role or "free",
        is_active=bool(user.is_active),
        created_at=serialize_datetime(user.created_at),
        updated_at=serialize_datetime(user.updated_at),
        last_login_at=serialize_datetime(user.last_login_at),
    )


@router.get("/", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
):
    return build_profile_response(current_user)


@router.get("/summary", response_model=AccountSummaryResponse)
def get_account_summary(
    current_user: User = Depends(get_current_user),
):
    now = datetime.now(UTC)
    created_at = current_user.created_at

    if created_at is None:
        account_age_days = 0
    else:
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)

        account_age_days = max(0, (now - created_at).days)

    return AccountSummaryResponse(
        user_id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role or "free",
        auth_provider=current_user.auth_provider or "local",
        is_active=bool(current_user.is_active),
        created_at=serialize_datetime(current_user.created_at),
        last_login_at=serialize_datetime(current_user.last_login_at),
        account_age_days=account_age_days,
    )


@router.put("/", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized_username = payload.username.strip().lower()
    existing = get_user_by_username(db, normalized_username)

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu kullanıcı adı başka bir hesap tarafından kullanılıyor.",
        )

    current_user.username = normalized_username
    current_user.full_name = (
        payload.full_name.strip()
        if payload.full_name and payload.full_name.strip()
        else None
    )
    current_user.picture = (
        payload.picture.strip()
        if payload.picture and payload.picture.strip()
        else None
    )
    current_user.updated_at = datetime.now(UTC)

    db.commit()
    db.refresh(current_user)

    return build_profile_response(current_user)


@router.put("/email", response_model=ProfileResponse)
def change_email(
    payload: EmailChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(
        payload.current_password,
        current_user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mevcut şifre hatalı.",
        )

    normalized_email = str(payload.new_email).strip().lower()
    existing = get_user_by_email(db, normalized_email)

    if existing and existing.id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu e-posta adresi başka bir hesap tarafından kullanılıyor.",
        )

    current_user.email = normalized_email
    current_user.updated_at = datetime.now(UTC)

    db.commit()
    db.refresh(current_user)

    return build_profile_response(current_user)


@router.put("/password", response_model=PasswordChangeResponse)
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(
        payload.current_password,
        current_user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mevcut şifre hatalı.",
        )

    if payload.new_password != payload.new_password_again:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yeni şifreler birbiriyle aynı değil.",
        )

    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yeni şifre mevcut şifreyle aynı olamaz.",
        )

    current_user.hashed_password = hash_password(payload.new_password)
    current_user.updated_at = datetime.now(UTC)

    db.commit()

    return PasswordChangeResponse(
        message="Şifre başarıyla değiştirildi.",
    )
