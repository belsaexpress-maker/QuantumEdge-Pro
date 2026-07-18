from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel


def load_local_env() -> None:
    """
    Küçük ve bağımsız .env yükleyici.

    Öncelik:
    1. Çalışılan klasördeki .env
    2. backend klasöründeki .env
    3. Proje kökündeki .env

    Mevcut işletim sistemi ortam değişkenlerini ezmez.
    """
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[2] / ".env",
        Path(__file__).resolve().parents[3] / ".env",
    ]

    loaded: set[Path] = set()

    for env_path in candidates:
        env_path = env_path.resolve()

        if env_path in loaded or not env_path.is_file():
            continue

        loaded.add(env_path)

        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")

            if key:
                os.environ.setdefault(key, value)


load_local_env()


class Settings(BaseModel):
    PROJECT_NAME: str = os.getenv(
        "PROJECT_NAME",
        "Quantum Edge Ultimate",
    )
    VERSION: str = os.getenv("VERSION", "1.0.0")

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./quantum_edge_ultimate.db",
    )

    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        "quantum-edge-ultimate-secret-key",
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_DAYS: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "7")
    )

    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            (
                "http://localhost:5173,"
                "http://127.0.0.1:5173,"
                "http://localhost:3000,"
                "http://127.0.0.1:3000"
            ),
        ).split(",")
        if origin.strip()
    ]

    GATE_LIVE_API_KEY: str = os.getenv(
        "GATE_LIVE_API_KEY",
        "",
    ).strip()
    GATE_LIVE_API_SECRET: str = os.getenv(
        "GATE_LIVE_API_SECRET",
        "",
    ).strip()
    GATE_LIVE_SETTLE: str = os.getenv(
        "GATE_LIVE_SETTLE",
        "usdt",
    ).strip().lower()
    GATE_LIVE_BASE_URL: str = os.getenv(
        "GATE_LIVE_BASE_URL",
        "https://api.gateio.ws",
    ).strip().rstrip("/")
    GATE_REQUEST_TIMEOUT_SECONDS: int = int(
        os.getenv("GATE_REQUEST_TIMEOUT_SECONDS", "15")
    )

    # Aşama 1'de mutlaka false kalmalı.
    LIVE_TRADING_ENABLED: bool = (
        os.getenv("LIVE_TRADING_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )

    # Risk Manager - Aşama 2
    RISK_MAX_MARGIN_PER_TRADE_USD: float = float(
        os.getenv("RISK_MAX_MARGIN_PER_TRADE_USD", "5")
    )
    RISK_MAX_NOTIONAL_USD: float = float(
        os.getenv("RISK_MAX_NOTIONAL_USD", "25")
    )
    RISK_MAX_LEVERAGE: int = int(
        os.getenv("RISK_MAX_LEVERAGE", "3")
    )
    RISK_MAX_OPEN_POSITIONS: int = int(
        os.getenv("RISK_MAX_OPEN_POSITIONS", "1")
    )
    RISK_DAILY_LOSS_LIMIT_USD: float = float(
        os.getenv("RISK_DAILY_LOSS_LIMIT_USD", "3")
    )
    RISK_MAX_CONSECUTIVE_LOSSES: int = int(
        os.getenv("RISK_MAX_CONSECUTIVE_LOSSES", "2")
    )
    RISK_COOLDOWN_SECONDS: int = int(
        os.getenv("RISK_COOLDOWN_SECONDS", "300")
    )
    RISK_MAX_SPREAD_PERCENT: float = float(
        os.getenv("RISK_MAX_SPREAD_PERCENT", "0.20")
    )
    RISK_MAX_SLIPPAGE_PERCENT: float = float(
        os.getenv("RISK_MAX_SLIPPAGE_PERCENT", "0.25")
    )
    RISK_REQUIRE_STOP_LOSS: bool = (
        os.getenv("RISK_REQUIRE_STOP_LOSS", "true")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    RISK_STATE_FILE: str = os.getenv(
        "RISK_STATE_FILE",
        "backend/data/live_risk_state.json",
    )

    # Manuel canlı emir - Aşama 3
    MANUAL_LIVE_ORDERS_ENABLED: bool = (
        os.getenv("MANUAL_LIVE_ORDERS_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    LIVE_ORDER_ARM_TTL_SECONDS: int = int(
        os.getenv("LIVE_ORDER_ARM_TTL_SECONDS", "90")
    )
    LIVE_ORDER_MAX_CONTRACTS: int = int(
        os.getenv("LIVE_ORDER_MAX_CONTRACTS", "10")
    )
    LIVE_ORDER_DEFAULT_SLIPPAGE_PERCENT: float = float(
        os.getenv("LIVE_ORDER_DEFAULT_SLIPPAGE_PERCENT", "0.15")
    )
    LIVE_ORDER_REQUIRE_EMPTY_OPEN_ORDERS: bool = (
        os.getenv("LIVE_ORDER_REQUIRE_EMPTY_OPEN_ORDERS", "true")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )

    # Gate.io Live Core Final
    LIVE_PROTECTIVE_ORDERS_ENABLED: bool = (
        os.getenv("LIVE_PROTECTIVE_ORDERS_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    LIVE_MANUAL_CLOSE_ENABLED: bool = (
        os.getenv("LIVE_MANUAL_CLOSE_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    LIVE_EMERGENCY_ACTIONS_ENABLED: bool = (
        os.getenv("LIVE_EMERGENCY_ACTIONS_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    LIVE_ORDER_VERIFY_ATTEMPTS: int = int(
        os.getenv("LIVE_ORDER_VERIFY_ATTEMPTS", "8")
    )
    LIVE_ORDER_VERIFY_DELAY_SECONDS: float = float(
        os.getenv("LIVE_ORDER_VERIFY_DELAY_SECONDS", "0.75")
    )
    LIVE_TRIGGER_EXPIRATION_SECONDS: int = int(
        os.getenv("LIVE_TRIGGER_EXPIRATION_SECONDS", "86400")
    )
    LIVE_AUDIT_DIR: str = os.getenv(
        "LIVE_AUDIT_DIR",
        "backend/data/live_trading",
    )

    # Unified Automatic Live Bots
    AUTO_LIVE_BOTS_ENABLED: bool = (
        os.getenv("AUTO_LIVE_BOTS_ENABLED", "false")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    AUTO_LIVE_ALLOWED_SOURCES: list[str] = [
        item.strip().lower()
        for item in os.getenv(
            "AUTO_LIVE_ALLOWED_SOURCES",
            "bots,quantum_pro,strategy_lab",
        ).split(",")
        if item.strip()
    ]
    AUTO_LIVE_MAX_RUNNING_BOTS: int = int(
        os.getenv("AUTO_LIVE_MAX_RUNNING_BOTS", "1")
    )
    AUTO_LIVE_MAX_CONTRACTS: int = int(
        os.getenv("AUTO_LIVE_MAX_CONTRACTS", "1")
    )
    AUTO_LIVE_REQUIRE_PROTECTION: bool = (
        os.getenv("AUTO_LIVE_REQUIRE_PROTECTION", "true")
        .strip()
        .lower()
        in {"1", "true", "yes", "on"}
    )
    AUTO_LIVE_COOLDOWN_SECONDS: int = int(
        os.getenv("AUTO_LIVE_COOLDOWN_SECONDS", "30")
    )
    AUTO_LIVE_REGISTRY_FILE: str = os.getenv(
        "AUTO_LIVE_REGISTRY_FILE",
        "backend/data/live_trading/auto_bot_registry.json",
    )

    AUTO_LIVE_MARGIN_TOLERANCE_PERCENT: float = float(
        os.getenv("AUTO_LIVE_MARGIN_TOLERANCE_PERCENT", "15")
    )

    STRATEGY_LAB_TOP_CANDIDATES: int = int(
        os.getenv("STRATEGY_LAB_TOP_CANDIDATES", "40")
    )

    STRATEGY_LAB_MARKET_LIMIT: int = int(
        os.getenv("STRATEGY_LAB_MARKET_LIMIT", "500")
    )
    STRATEGY_LAB_MAX_SYMBOLS: int = int(
        os.getenv("STRATEGY_LAB_MAX_SYMBOLS", "500")
    )


settings = Settings()
