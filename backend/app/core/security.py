import base64
import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import (
        InvalidHashError,
        VerificationError,
        VerifyMismatchError,
    )
except ImportError:
    PasswordHasher = None
    InvalidHashError = Exception
    VerificationError = Exception
    VerifyMismatchError = Exception


ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "1440"))
PASSWORD_RESET_MINUTES = int(os.getenv("PASSWORD_RESET_MINUTES", "30"))
SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "CHANGE_THIS_QUANTUMEDGE_SECRET_KEY_BEFORE_PRODUCTION",
)

PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )

    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(digest).decode("ascii"),
    )


def _verify_pbkdf2(password: str, encoded: str) -> bool:
    try:
        scheme, iterations_text, salt_text, digest_text = encoded.split("$", 3)

        if scheme != "pbkdf2_sha256":
            return False

        iterations = int(iterations_text)
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))

        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
        )

        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _verify_argon2(password: str, encoded: str) -> bool:
    if PasswordHasher is None:
        return False

    try:
        return PasswordHasher().verify(encoded, password)
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
        ValueError,
    ):
        return False


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False

    if encoded.startswith("pbkdf2_sha256$"):
        return _verify_pbkdf2(password, encoded)

    if encoded.startswith("$argon2"):
        return _verify_argon2(password, encoded)

    return False


def create_access_token(
    *,
    user_id: int,
    email: str,
    username: str | None,
) -> str:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=ACCESS_TOKEN_MINUTES)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "username": username,
        "iat": int(now.timestamp()),
        "exp": expire,
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None



def password_hash_fingerprint(encoded_password: str | None) -> str:
    """
    Şifre sıfırlama tokenını mevcut şifre hash'ine bağlar.
    Şifre değiştiğinde eski tokenlar otomatik geçersiz olur.
    """
    value = encoded_password or ""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def create_password_reset_token(
    *,
    user_id: int,
    email: str,
    password_fingerprint: str,
) -> str:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=PASSWORD_RESET_MINUTES)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "purpose": "password_reset",
        "pwd": password_fingerprint,
        "iat": int(now.timestamp()),
        "exp": expire,
        "jti": secrets.token_urlsafe(16),
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_password_reset_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )
    except JWTError:
        return None

    if payload.get("purpose") != "password_reset":
        return None

    return payload
