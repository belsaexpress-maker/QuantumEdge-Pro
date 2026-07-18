from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(
        String(50),
        unique=True,
        index=True,
        nullable=False,
    )
    email = Column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )

    # Eski veritabanında NOT NULL olduğu için zorunlu tutulur.
    # Düz şifre değil, güvenli şifre hash'i saklanır.
    password = Column(String(512), nullable=False)

    # Yeni auth sisteminin ana şifre hash alanı.
    hashed_password = Column(String(512), nullable=True)

    # quantum_edge_ultimate.db içinde NOT NULL alanlardır.
    plan = Column(String(30), nullable=False, default="free")
    role = Column(String(30), nullable=False, default="user")

    full_name = Column(String(150), nullable=True)
    picture = Column(String(500), nullable=True)
    google_sub = Column(
        String(255),
        unique=True,
        index=True,
        nullable=True,
    )

    auth_provider = Column(
        String(30),
        nullable=False,
        default="local",
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )
    last_login_at = Column(DateTime(timezone=True), nullable=True)
