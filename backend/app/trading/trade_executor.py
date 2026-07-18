import os
from pathlib import Path

from dotenv import load_dotenv

from app.ai.paper_trading_engine import create_paper_order
from app.trading.gateio_client import create_spot_order, get_spot_accounts
from app.services.auto_live_bot_executor import auto_live_bot_executor
from app.core.safe_coin_universe import is_safe_coin, normalize_contract


BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_PATH, override=True)


def get_trading_mode():
    return os.getenv("TRADING_MODE", "PAPER").upper()


def get_trading_status():
    mode = get_trading_mode()

    return {
        "mode": mode,
        "paper": mode == "PAPER",
        "testnet": mode == "TESTNET",
        "live": mode == "LIVE",
        "live_enabled": False,
        "env_path": str(ENV_PATH),
        "message": "LIVE güvenlik için kapalı. TESTNET veya PAPER kullan.",
    }


def execute_trade(
    symbol: str,
    side: str,
    price: float,
    quantity: float,
    *,
    mode_override: str | None = None,
    source: str = "manual",
    bot_id: str | int = "manual",
    amount_usd: float | None = None,
    leverage: int = 1,
    tp_percent: float | None = None,
    sl_percent: float | None = None,
    close: bool = False,
    close_reason: str = "BOT_CLOSE",
):
    mode = (mode_override or get_trading_mode()).upper()
    normalized_symbol = normalize_contract(symbol)

    if not close and not is_safe_coin(normalized_symbol):
        return {
            "error": (
                f"UNSAFE_COIN_BLOCKED: {normalized_symbol} strict güvenli "
                "coin havuzunda değil."
            ),
            "mode": mode,
            "symbol": normalized_symbol,
        }

    symbol = normalized_symbol

    if mode == "PAPER":
        return create_paper_order(
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity,
        )

    if mode == "TESTNET":
        result = create_spot_order(
            symbol=symbol,
            side=side,
            amount=str(quantity),
            price=str(price),
        )
        return {
            "message": "Gate.io TESTNET order request sent",
            "mode": "TESTNET",
            "symbol": symbol,
            "side": side,
            "price": price,
            "quantity": quantity,
            "exchange_response": result,
        }

    if mode == "LIVE":
        try:
            if close:
                return auto_live_bot_executor.close_position(
                    source=source,
                    bot_id=bot_id,
                    contract=symbol,
                    reason=close_reason,
                )

            if amount_usd is None or tp_percent is None or sl_percent is None:
                return {
                    "error": (
                        "LIVE bot emri amount_usd, leverage, "
                        "tp_percent ve sl_percent gerektirir."
                    ),
                    "mode": "LIVE",
                }

            return auto_live_bot_executor.open_position(
                source=source,
                bot_id=bot_id,
                symbol=symbol,
                side=side,
                margin_usd=float(amount_usd),
                leverage=int(leverage),
                take_profit_percent=float(tp_percent),
                stop_loss_percent=float(sl_percent),
            )
        except Exception as exc:
            return {
                "error": f"{type(exc).__name__}: {exc}",
                "mode": "LIVE",
            }

    return {"error": "Geçersiz trading mode"}


def test_exchange_connection():
    mode = get_trading_mode()

    if mode == "PAPER":
        return {
            "mode": "PAPER",
            "message": "Paper mode aktif. Borsa bağlantısı gerekmez.",
        }

    result = get_spot_accounts()

    return {
        "mode": mode,
        "message": "Exchange connection tested",
        "exchange_response": result,
    }