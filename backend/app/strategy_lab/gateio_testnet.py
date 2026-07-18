from __future__ import annotations

import asyncio
import json
import math
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.core.safe_coin_universe import (
    filter_safe_rows,
    safe_coin_snapshot,
    safe_coin_universe,
)


DEFAULT_BASE_URL = "https://api.gateio.ws/api/v4"


class GateioTestnetError(RuntimeError):
    """Raised when Gate.io TestNet market data cannot be loaded."""


@dataclass(frozen=True)
class GateioTestnetConfig:
    base_url: str = os.getenv("GATE_MARKET_DATA_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    settle: str = os.getenv("GATE_FUTURES_SETTLE", "usdt").lower()
    timeout_seconds: float = float(os.getenv("GATE_TESTNET_TIMEOUT_SECONDS", "12"))
    max_symbols: int = int(os.getenv("STRATEGY_LAB_MAX_SYMBOLS", "60"))


class GateioTestnetMarketClient:
    """Public Gate.io Futures live market-data client for PAPER/TEST bots.

    Public live prices are used so PAPER positions move in real time.
    This client never signs requests and never creates, changes or cancels orders.
    """

    def __init__(self, config: GateioTestnetConfig | None = None) -> None:
        self.config = config or GateioTestnetConfig()
        self._ticker_cache: list[dict[str, Any]] = []
        self._ticker_cache_at = 0.0
        self._ticker_lock = asyncio.Lock()

    async def get_ranked_tickers(self, limit: int | None = None) -> list[dict[str, Any]]:
        requested_limit = max(1, min(limit or self.config.max_symbols, 1000))
        now = time.monotonic()

        if self._ticker_cache and now - self._ticker_cache_at < 1.0:
            return [dict(item) for item in self._ticker_cache[:requested_limit]]

        async with self._ticker_lock:
            now = time.monotonic()
            if self._ticker_cache and now - self._ticker_cache_at < 1.0:
                return [dict(item) for item in self._ticker_cache[:requested_limit]]

            payload = await asyncio.to_thread(
                self._get_json,
                f"/futures/{self.config.settle}/tickers",
                None,
            )
            if not isinstance(payload, list):
                raise GateioTestnetError("Gate.io ticker response is not a list")

            rows = [
                self._normalize_ticker(item)
                for item in payload
                if isinstance(item, dict)
            ]
            rows = [
                item
                for item in rows
                if item["last"] > 0
                and item["contract"].endswith("_USDT")
            ]

            # Kritik: Safe60 filtresi market cache oluşturulmadan önce
            # uygulanır. Böylece UI, bot manager ve order-book seçimi aynı
            # güvenli evreni kullanır.
            rows = filter_safe_rows(
                rows,
                symbol_keys=("contract",),
            )
            rows.sort(
                key=lambda item: (
                    item["opportunity_score"],
                    item["volume_usd"],
                ),
                reverse=True,
            )
            fetched_at = time.time()
            for row in rows:
                row["market_updated_at"] = fetched_at
                row["market_source"] = "GATE_IO_LIVE_PUBLIC"

            self._ticker_cache = rows
            self._ticker_cache_at = time.monotonic()
            return [dict(item) for item in rows[:requested_limit]]

    def clear_ticker_cache(self) -> None:
        self._ticker_cache = []
        self._ticker_cache_at = 0.0

    def safe_universe_snapshot(self) -> dict[str, Any]:
        return safe_coin_snapshot()

    async def get_order_book(self, contract: str, limit: int = 20) -> dict[str, Any]:
        normalized_contract = contract.strip().upper().replace("-", "_")
        payload = await asyncio.to_thread(
            self._get_json,
            f"/futures/{self.config.settle}/order_book",
            {"contract": normalized_contract, "limit": max(1, min(limit, 100)), "with_id": "true"},
        )
        if not isinstance(payload, dict):
            raise GateioTestnetError("Gate.io order book response is invalid")

        asks = self._normalize_levels(payload.get("asks"))
        bids = self._normalize_levels(payload.get("bids"))
        best_ask = asks[0][0] if asks else 0.0
        best_bid = bids[0][0] if bids else 0.0
        mid = (best_ask + best_bid) / 2 if best_ask and best_bid else 0.0
        spread_percent = ((best_ask - best_bid) / mid * 100) if mid else 0.0
        bid_size = sum(size for _, size in bids[:10])
        ask_size = sum(size for _, size in asks[:10])
        total_size = bid_size + ask_size
        imbalance = ((bid_size - ask_size) / total_size) if total_size else 0.0

        return {
            "contract": normalized_contract,
            "asks": asks,
            "bids": bids,
            "best_ask": best_ask,
            "best_bid": best_bid,
            "mid": mid,
            "spread_percent": round(spread_percent, 6),
            "book_imbalance": round(imbalance, 6),
            "update_id": payload.get("id"),
            "current": payload.get("current"),
        }

    def _get_json(self, path: str, params: dict[str, Any] | None) -> Any:
        url = f"{self.config.base_url}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"
        request = Request(
            url,
            method="GET",
            headers={"Accept": "application/json", "User-Agent": "QuantumEdge-Pro/1.0"},
        )
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                body = response.read().decode("utf-8")
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            raise GateioTestnetError(f"Gate.io HTTP {exc.code}: {details[:300]}") from exc
        except URLError as exc:
            raise GateioTestnetError(f"Gate.io connection failed: {exc.reason}") from exc
        except TimeoutError as exc:
            raise GateioTestnetError("Gate.io request timed out") from exc

        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise GateioTestnetError("Gate.io returned invalid JSON") from exc

    @staticmethod
    def _number(value: Any) -> float:
        try:
            number = float(value)
            return number if math.isfinite(number) else 0.0
        except (TypeError, ValueError):
            return 0.0

    @classmethod
    def _normalize_levels(cls, value: Any) -> list[list[float]]:
        levels: list[list[float]] = []
        if not isinstance(value, list):
            return levels
        for item in value:
            if isinstance(item, dict):
                price = cls._number(item.get("p"))
                size = abs(cls._number(item.get("s")))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                price = cls._number(item[0])
                size = abs(cls._number(item[1]))
            else:
                continue
            if price > 0 and size > 0:
                levels.append([price, size])
        return levels

    @classmethod
    def _normalize_ticker(cls, item: dict[str, Any]) -> dict[str, Any]:
        last = cls._number(item.get("last"))
        change = cls._number(item.get("change_percentage"))
        volume_usd = cls._number(item.get("volume_24h_usd") or item.get("volume_24h_quote"))
        volume_base = cls._number(item.get("volume_24h_base"))
        high = cls._number(item.get("high_24h"))
        low = cls._number(item.get("low_24h"))
        mark_price = cls._number(item.get("mark_price"))
        index_price = cls._number(item.get("index_price"))
        funding_rate = cls._number(item.get("funding_rate"))
        range_percent = ((high - low) / last * 100) if last and high and low else 0.0
        volume_score = min(45.0, math.log10(max(volume_usd, 1.0)) * 5.0)
        movement_score = min(35.0, abs(change) * 2.0)
        range_score = min(20.0, range_percent)
        score = round(volume_score + movement_score + range_score, 2)

        if change >= 1.2:
            signal = "LONG"
        elif change <= -1.2:
            signal = "SHORT"
        else:
            signal = "WAIT"

        return {
            "contract": str(item.get("contract") or ""),
            "last": last,
            "mark_price": mark_price,
            "index_price": index_price,
            "change_percentage": change,
            "high_24h": high,
            "low_24h": low,
            "volume_usd": volume_usd,
            "volume_base": volume_base,
            "funding_rate": funding_rate,
            "funding_rate_next": cls._number(item.get("funding_rate_next")),
            "range_percent": round(range_percent, 4),
            "opportunity_score": score,
            "signal": signal,
        }


market_client = GateioTestnetMarketClient()
