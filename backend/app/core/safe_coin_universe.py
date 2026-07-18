from __future__ import annotations

from typing import Iterable

from app.core.binance_gate_safe60 import (
    binance_gate_safe60,
    normalize_contract,
)


def safe_coin_universe(
    *,
    force_refresh: bool = False,
) -> tuple[str, ...]:
    return binance_gate_safe60.symbols(
        force_refresh=force_refresh
    )


def safe_coin_snapshot(
    *,
    force_refresh: bool = False,
) -> dict:
    return binance_gate_safe60.snapshot(
        force_refresh=force_refresh
    )


def safe_coin_set() -> set[str]:
    return set(safe_coin_universe())


def is_safe_coin(value: str) -> bool:
    return normalize_contract(value) in safe_coin_set()


def filter_safe_rows(
    rows: Iterable[dict],
    *,
    symbol_keys: tuple[str, ...] = ("contract", "symbol"),
) -> list[dict]:
    allowed = safe_coin_set()
    output: list[dict] = []

    for row in rows:
        symbol = ""
        for key in symbol_keys:
            if row.get(key):
                symbol = normalize_contract(str(row[key]))
                break

        if symbol in allowed:
            item = dict(row)
            if "contract" in item:
                item["contract"] = symbol
            output.append(item)

    return output
