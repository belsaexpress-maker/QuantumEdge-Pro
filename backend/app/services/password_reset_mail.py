from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name, str(default)).strip().lower()
    return value in {"1", "true", "yes", "on"}


def build_reset_url(token: str) -> str:
    frontend_url = os.getenv(
        "FRONTEND_URL",
        "http://127.0.0.1:5173",
    ).rstrip("/")
    return f"{frontend_url}/?reset_token={token}"


def send_password_reset_email(
    *,
    recipient: str,
    reset_url: str,
    expires_in_minutes: int,
) -> bool:
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "587"))
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv(
        "SMTP_FROM_EMAIL",
        username or "no-reply@quantumedge.local",
    ).strip()
    use_tls = _env_bool("SMTP_USE_TLS", True)

    if not host or not sender:
        return False

    message = EmailMessage()
    message["Subject"] = "QuantumEdge Pro şifre sıfırlama"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "QuantumEdge Pro hesabınız için şifre sıfırlama talebi alındı.\n\n"
        f"Bağlantı: {reset_url}\n\n"
        f"Bu bağlantı {expires_in_minutes} dakika geçerlidir.\n"
        "Bu talebi siz yapmadıysanız mesajı yok sayabilirsiniz."
    )

    try:
        with smtplib.SMTP(host, port, timeout=15) as server:
            if use_tls:
                server.starttls()
            if username:
                server.login(username, password)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        return False
