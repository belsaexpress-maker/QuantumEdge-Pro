from datetime import UTC, datetime

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User


def normalize_username(value: str) -> str:
    return value.strip().lower()


def normalize_email(value: str) -> str:
    return value.strip().lower()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_email(db: Session, email: str) -> User | None:
    return (
        db.query(User)
        .filter(User.email == normalize_email(email))
        .first()
    )


def get_user_by_username(db: Session, username: str) -> User | None:
    value = username.strip().lower()

    return (
        db.query(User)
        .filter(
            or_(
                User.username == value,
                User.email == value,
            )
        )
        .first()
    )


def get_user_by_login(db: Session, login: str) -> User | None:
    value = login.strip().lower()

    return (
        db.query(User)
        .filter(
            or_(
                User.username == value,
                User.email == value,
            )
        )
        .first()
    )


def username_exists(db: Session, username: str) -> bool:
    normalized = normalize_username(username)

    return (
        db.query(User)
        .filter(User.username == normalized)
        .first()
        is not None
    )


def email_exists(db: Session, email: str) -> bool:
    return get_user_by_email(db, email) is not None


def create_local_user(
    db: Session,
    *,
    username: str,
    email: str,
    hashed_password: str,
    full_name: str | None,
) -> User:
    user = User(
        username=normalize_username(username),
        email=normalize_email(email),

        # İki alana da yalnızca güvenli hash yazılır.
        password=hashed_password,
        hashed_password=hashed_password,

        plan="free",
        role="user",
        full_name=full_name.strip() if full_name else None,
        auth_provider="local",
        is_active=True,
    )

    db.add(user)

    try:
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def get_stored_password_hash(user: User) -> str | None:
    return user.hashed_password or user.password


def mark_login(db: Session, user: User) -> User:
    user.last_login_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user



def update_user_password(
    db: Session,
    user: User,
    hashed_password: str,
) -> User:
    # Eski ve yeni alan birlikte güncellenir.
    user.password = hashed_password
    user.hashed_password = hashed_password
    user.updated_at = datetime.now(UTC)

    try:
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise
