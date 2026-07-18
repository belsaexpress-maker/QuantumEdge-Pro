from __future__ import annotations

import json
from pathlib import Path

from app.core.safe_coin_universe import is_safe_coin
from app.core.binance_gate_safe60 import normalize_contract


FILES = [
    Path("runtime/bot_queue.json"),
    Path("runtime/bot_strategy_queue.json"),
    Path("data/live_trading/auto_bot_registry.json"),
    Path("backend/data/live_trading/auto_bot_registry.json"),
]


def clean_file(path: Path) -> None:
    if not path.exists():
        return

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return

    changed = False

    positions = data.get("positions")
    if isinstance(positions, dict):
        for key, record in list(positions.items()):
            symbol = normalize_contract(
                str(record.get("contract") or record.get("symbol") or "")
            )
            if symbol and not is_safe_coin(symbol):
                positions.pop(key, None)
                changed = True

    active = data.get("active")
    if isinstance(active, dict):
        for key, record in list(active.items()):
            symbol = normalize_contract(
                str(record.get("contract") or record.get("symbol") or "")
            )
            if symbol and not is_safe_coin(symbol):
                active.pop(key, None)
                changed = True

    queue = data.get("queue")
    if isinstance(queue, dict):
        for key, record in list(queue.items()):
            symbol = normalize_contract(
                str(record.get("contract") or record.get("symbol") or "")
            )
            if symbol and not is_safe_coin(symbol):
                queue.pop(key, None)
                changed = True

    if changed:
        backup = path.with_suffix(path.suffix + ".bak")
        backup.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Temizlendi: {path}")


def main() -> None:
    for path in FILES:
        clean_file(path)


if __name__ == "__main__":
    main()
