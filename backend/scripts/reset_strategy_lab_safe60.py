from __future__ import annotations

from pathlib import Path

FILES = [
    Path("runtime/binance_gate_safe60.json"),
    Path("runtime/bot_queue.json"),
    Path("runtime/bot_strategy_queue.json"),
]

def main() -> None:
    for path in FILES:
        if path.exists():
            backup = path.with_suffix(path.suffix + ".bak")
            path.replace(backup)
            print(f"Yedeklendi ve temizlendi: {path} -> {backup}")

if __name__ == "__main__":
    main()
