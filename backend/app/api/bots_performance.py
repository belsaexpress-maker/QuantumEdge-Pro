from collections import defaultdict
from datetime import datetime, date

from fastapi import APIRouter

router = APIRouter(prefix="/bots-performance", tags=["Bots Page Performance"])


def safe_float(value, default=0.0):
    try:
        return float(value or default)
    except Exception:
        return default


def get_bots_raw():
    """
    Bots sayfasındaki gerçek çalışan botları okur.
    Performans kartları artık buradan canlı hesaplanır.
    """
    try:
        from app.ai.bot_engine import list_running_bots

        data = list_running_bots()

        if isinstance(data, dict):
            return data

        if isinstance(data, list):
            return {
                "running": data,
                "trade_history": [],
            }

    except Exception as exc:
        return {
            "error": str(exc),
            "running": [],
            "trade_history": [],
        }

    return {
        "running": [],
        "trade_history": [],
    }


def get_engine_history():
    for fn_name in [
        "get_bots_page_trade_history",
        "get_trade_history",
    ]:
        try:
            import app.ai.bot_engine as engine

            fn = getattr(engine, fn_name, None)

            if callable(fn):
                history = fn()
                if isinstance(history, list):
                    return history
        except Exception:
            pass

    return []


def bot_snapshot(bot):
    pnl = safe_float(
        bot.get("realized_pnl")
        or bot.get("total_pnl")
        or bot.get("unrealized_pnl")
        or 0
    )

    entry = safe_float(bot.get("entry_price"))
    current = safe_float(bot.get("current_price"))
    quantity = safe_float(bot.get("quantity"))

    if pnl == 0 and entry and current and quantity:
        pnl = (current - entry) * quantity

    side = str(bot.get("last_action") or "OPEN_POSITION").upper()

    return {
        "created_at": bot.get("updated_at") or bot.get("created_at") or datetime.utcnow().isoformat(),
        "bot_id": bot.get("bot_id") or bot.get("id"),
        "bot_instance_id": bot.get("id"),
        "bot_name": bot.get("name") or bot.get("bot_id") or "Unknown Bot",
        "strategy": bot.get("strategy") or "-",
        "symbol": bot.get("symbol") or "-",
        "side": side,
        "price": current or entry,
        "entry_price": entry,
        "current_price": current,
        "quantity": quantity,
        "pnl": round(pnl, 8),
        "result": "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "FLAT",
        "reason": bot.get("last_action") or "OPEN_POSITION",
        "position_status": bot.get("position_status"),
        "status": bot.get("status"),
        "is_open_snapshot": True,
    }


def normalize_order(order, bot=None):
    bot = bot or {}

    pnl = safe_float(
        order.get("pnl")
        or order.get("profit")
        or order.get("realized_pnl")
        or 0
    )

    return {
        "created_at": order.get("created_at") or order.get("timestamp") or bot.get("updated_at") or bot.get("created_at") or datetime.utcnow().isoformat(),
        "bot_id": order.get("bot_id") or bot.get("bot_id") or bot.get("id"),
        "bot_instance_id": order.get("bot_instance_id") or bot.get("id"),
        "bot_name": order.get("bot_name") or bot.get("name") or bot.get("bot_id") or "Unknown Bot",
        "strategy": order.get("strategy") or bot.get("strategy") or "-",
        "symbol": order.get("symbol") or bot.get("symbol") or "-",
        "side": str(order.get("side") or order.get("type") or order.get("reason") or "-").upper(),
        "price": safe_float(order.get("price") or bot.get("current_price") or bot.get("entry_price")),
        "entry_price": safe_float(order.get("entry_price") or bot.get("entry_price")),
        "current_price": safe_float(order.get("current_price") or bot.get("current_price")),
        "quantity": safe_float(order.get("quantity") or order.get("amount") or bot.get("quantity")),
        "pnl": round(pnl, 8),
        "result": "WIN" if pnl > 0 else "LOSS" if pnl < 0 else "FLAT",
        "reason": order.get("reason") or bot.get("last_action") or "-",
        "position_status": bot.get("position_status"),
        "status": bot.get("status"),
    }


def build():
    data = get_bots_raw()
    running = data.get("running") or []

    trades = []

    # 1) Engine history varsa al
    engine_history = get_engine_history()
    if isinstance(engine_history, list):
        for item in engine_history:
            if isinstance(item, dict):
                trades.append(normalize_order(item))

    # 2) list_running_bots içindeki trade_history
    data_history = data.get("trade_history")
    if isinstance(data_history, list):
        for item in data_history:
            if isinstance(item, dict):
                trades.append(normalize_order(item))

    # 3) Her botun orders alanı
    for bot in running:
        orders = bot.get("orders")
        if isinstance(orders, list):
            for order in orders:
                if isinstance(order, dict):
                    trades.append(normalize_order(order, bot))

    # 4) En önemlisi: açık çalışan botları canlı snapshot olarak da ekle.
    # Böylece kartlar 0 kalmaz; açık pozisyon PnL'si canlı görünür.
    for bot in running:
        trades.append(bot_snapshot(bot))

    # duplicate azalt
    unique = []
    seen = set()

    for item in trades:
        key = (
            item.get("created_at"),
            item.get("bot_instance_id"),
            item.get("bot_id"),
            item.get("symbol"),
            item.get("side"),
            item.get("pnl"),
            item.get("is_open_snapshot"),
        )

        if key in seen:
            continue

        seen.add(key)
        unique.append(item)

    bot_stats = defaultdict(
        lambda: {
            "bot_name": "",
            "strategy": "",
            "last_symbol": "",
            "total_trades": 0,
            "open_positions": 0,
            "buy_count": 0,
            "sell_count": 0,
            "wins": 0,
            "losses": 0,
            "flat": 0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "net_pnl": 0.0,
            "last_result": "-",
            "last_reason": "-",
            "last_trade_at": "-",
        }
    )

    total_trades = 0
    open_positions = 0
    buy_count = 0
    sell_count = 0
    wins = 0
    losses = 0
    flat = 0
    gross_profit = 0.0
    gross_loss = 0.0

    for trade in unique:
        pnl = safe_float(trade.get("pnl"))
        side = str(trade.get("side") or "").upper()
        is_open = bool(trade.get("is_open_snapshot"))

        key = str(trade.get("bot_instance_id") or trade.get("bot_id") or trade.get("bot_name"))
        stat = bot_stats[key]

        stat["bot_name"] = trade["bot_name"]
        stat["strategy"] = trade["strategy"]
        stat["last_symbol"] = trade["symbol"]
        stat["last_result"] = trade["result"]
        stat["last_reason"] = trade["reason"]
        stat["last_trade_at"] = trade["created_at"]
        stat["net_pnl"] += pnl

        if is_open:
            stat["open_positions"] += 1
            open_positions += 1
        else:
            stat["total_trades"] += 1
            total_trades += 1

        if "BUY" in side:
            stat["buy_count"] += 1
            buy_count += 1

        if "SELL" in side or "TAKE_PROFIT" in side or "STOP_LOSS" in side:
            stat["sell_count"] += 1
            sell_count += 1

        if pnl > 0:
            stat["wins"] += 1
            stat["gross_profit"] += pnl
            wins += 1
            gross_profit += pnl
        elif pnl < 0:
            stat["losses"] += 1
            stat["gross_loss"] += abs(pnl)
            losses += 1
            gross_loss += abs(pnl)
        else:
            stat["flat"] += 1
            flat += 1

    bot_rows = []

    for key, stat in bot_stats.items():
        closed_total = stat["total_trades"]
        stat["win_rate"] = round((stat["wins"] / closed_total) * 100, 2) if closed_total else 0
        stat["gross_profit"] = round(stat["gross_profit"], 8)
        stat["gross_loss"] = round(stat["gross_loss"], 8)
        stat["net_pnl"] = round(stat["net_pnl"], 8)
        stat["status"] = "PROFIT" if stat["net_pnl"] > 0 else "LOSS" if stat["net_pnl"] < 0 else "FLAT"
        bot_rows.append({"bot_key": key, **stat})

    bot_rows.sort(key=lambda x: x["net_pnl"], reverse=True)

    net_pnl = gross_profit - gross_loss

    return {
        "date": date.today().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
        "summary": {
            "total_trades": total_trades,
            "open_positions": open_positions,
            "buy_count": buy_count,
            "sell_count": sell_count,
            "wins": wins,
            "losses": losses,
            "flat": flat,
            "gross_profit": round(gross_profit, 8),
            "gross_loss": round(gross_loss, 8),
            "net_pnl": round(net_pnl, 8),
            "live_unrealized_pnl": round(sum(safe_float(bot_snapshot(bot).get("pnl")) for bot in running), 8),
            "win_rate": round((wins / total_trades) * 100, 2) if total_trades else 0,
            "loss_rate": round((losses / total_trades) * 100, 2) if total_trades else 0,
        },
        "bots": bot_rows,
        "winning_bots": [item for item in bot_rows if item["status"] == "PROFIT"],
        "losing_bots": [item for item in bot_rows if item["status"] == "LOSS"],
        "flat_bots": [item for item in bot_rows if item["status"] == "FLAT"],
        "recent_trades": unique[-300:],
        "running_bots": running,
        "debug": {
            "running_count": len(running),
            "history_count": len(unique),
            "source_error": data.get("error"),
        },
    }


@router.get("/today")
def today():
    return build()
