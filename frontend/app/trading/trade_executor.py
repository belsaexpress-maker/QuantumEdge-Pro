import os
from pathlib import Path

from dotenv import load_dotenv

from app.ai.paper_trading_engine import create_paper_order
from app.trading.gateio_client import create_spot_order, get_spot_accounts
from app.services.auto_live_bot_executor import auto_live_bot_executor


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
    market_type: str = "SPOT",
    margin_mode: str = "ISOLATED",
):
    mode = (mode_override or get_trading_mode()).upper()
    market = str(market_type or "SPOT").upper()
    margin_mode = str(margin_mode or "ISOLATED").upper()

    if market not in {"SPOT", "FUTURES"}:
        return {"error": "Geçersiz market_type"}

    if market == "SPOT" and side.upper() == "SELL" and quantity <= 0:
        return {"error": "SPOT satış miktarı sıfır olamaz"}

    if market == "FUTURES" and margin_mode != "ISOLATED":
        return {
            "error": (
                "FUTURES CROSS henüz güvenli emir motorunda aktif değil. "
                "ISOLATED seç."
            ),
            "mode": mode,
        }

    if mode == "PAPER":
        result = create_paper_order(
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity,
        )
        result["market_type"] = market
        result["direction"] = (
            "LONG"
            if side.upper() == "BUY"
            else "SHORT"
        )
        return result

    if market == "SPOT" and mode in {"TESTNET", "LIVE"}:
        result = create_spot_order(
            symbol=symbol,
            side=side,
            amount=str(quantity),
            price=str(price),
            mode_override=mode,
        )
        return {
            "message": f"Gate.io {mode} SPOT order request sent",
            "mode": mode,
            "market_type": "SPOT",
            "symbol": symbol,
            "side": side,
            "price": price,
            "quantity": quantity,
            "exchange_response": result,
            "error": (
                None
                if int(result.get("status_code") or 500) < 400
                else str(result.get("data"))
            ),
        }

    if market == "FUTURES" and mode == "TESTNET":
        return {
            "error": (
                "FUTURES TESTNET bu çekirdekte aktif değil. "
                "PAPER veya LIVE seç."
            ),
            "mode": mode,
            "market_type": market,
        }

    if market == "FUTURES" and mode == "LIVE":
        try:
            if close:
                result = auto_live_bot_executor.close_position(
                    source=source,
                    bot_id=bot_id,
                    contract=symbol,
                    reason=close_reason,
                )
                if isinstance(result, dict):
                    result["market_type"] = "FUTURES"
                    result["margin_mode"] = margin_mode
                return result

            if amount_usd is None or tp_percent is None or sl_percent is None:
                return {
                    "error": (
                        "LIVE bot emri amount_usd, leverage, "
                        "tp_percent ve sl_percent gerektirir."
                    ),
                    "mode": "LIVE",
                }

            result = auto_live_bot_executor.open_position(
                source=source,
                bot_id=bot_id,
                symbol=symbol,
                side=side,
                margin_usd=float(amount_usd),
                leverage=int(leverage),
                take_profit_percent=float(tp_percent),
                stop_loss_percent=float(sl_percent),
            )
            if isinstance(result, dict):
                result["market_type"] = "FUTURES"
                result["margin_mode"] = margin_mode
            return result
        except Exception as exc:
            return {
                "error": f"{type(exc).__name__}: {exc}",
                "mode": "LIVE",
            }

    return {"error": "Geçersiz trading mode/market kombinasyonu"}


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