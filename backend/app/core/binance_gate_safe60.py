from __future__ import annotations

import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Any

import requests


BINANCE_FUTURES_BASE = os.getenv(
    "BINANCE_FUTURES_MARKET_BASE_URL",
    "https://fapi.binance.com",
).rstrip("/")
GATE_API_BASE = os.getenv(
    "GATE_LIVE_BASE_URL",
    "https://api.gateio.ws",
).rstrip("/")

STABLE_BASE_ASSETS = {
    "USDT",
    "USDC",
    "FDUSD",
    "TUSD",
    "USDP",
    "DAI",
    "BUSD",
    "EUR",
    "EURI",
    "AEUR",
    "USTC",
}

INDEX_OR_SYNTHETIC_BASE_ASSETS = {
    "BTCDOM",
    "DEFI",
    "BLUEBIRD",
}

MAJOR_PRIORITY = {
    "BTC": 20.0,
    "ETH": 19.0,
    "BNB": 15.0,
    "SOL": 15.0,
    "XRP": 13.0,
    "ADA": 10.0,
    "LINK": 10.0,
    "TRX": 9.0,
    "LTC": 8.0,
    "BCH": 8.0,
    "DOT": 7.0,
    "AVAX": 7.0,
    "XLM": 6.0,
    "ATOM": 6.0,
    "NEAR": 6.0,
}

# Ağ erişimi geçici olarak yoksa son bilinen dosyaya, o da yoksa bu listeye
# dönülür. Normal çalışma sırasında liste Binance ve Gate verilerinden üretilir.
FALLBACK_SAFE_60 = (
    "BTC_USDT", "ETH_USDT", "BNB_USDT", "SOL_USDT", "XRP_USDT",
    "ADA_USDT", "DOGE_USDT", "TRX_USDT", "LINK_USDT", "AVAX_USDT",
    "LTC_USDT", "BCH_USDT", "DOT_USDT", "XLM_USDT", "ATOM_USDT",
    "NEAR_USDT", "UNI_USDT", "AAVE_USDT", "ETC_USDT", "FIL_USDT",
    "APT_USDT", "ARB_USDT", "OP_USDT", "INJ_USDT", "SUI_USDT",
    "ICP_USDT", "HBAR_USDT", "ALGO_USDT", "VET_USDT", "GRT_USDT",
    "RENDER_USDT", "FET_USDT", "ONDO_USDT", "SEI_USDT", "TIA_USDT",
    "RUNE_USDT", "PENDLE_USDT", "MKR_USDT", "CRV_USDT", "COMP_USDT",
    "SNX_USDT", "DYDX_USDT", "THETA_USDT", "EGLD_USDT", "XTZ_USDT",
    "ZEC_USDT", "SAND_USDT", "MANA_USDT", "FLOW_USDT", "EOS_USDT",
    "POL_USDT", "PYTH_USDT", "JUP_USDT", "ENA_USDT", "WLD_USDT",
    "IMX_USDT", "AR_USDT", "STX_USDT", "KAS_USDT", "TAO_USDT",
)


def normalize_contract(value: str) -> str:
    normalized = str(value or "").strip().upper()
    normalized = normalized.replace("/", "_").replace("-", "_")

    if normalized.endswith("USDT") and not normalized.endswith("_USDT"):
        normalized = f"{normalized[:-4]}_USDT"

    return normalized


class BinanceGateSafe60:
    """
    Binance USDT-M perpetual piyasasından en likit ve daha dengeli 60
    sözleşmeyi seçer; yalnızca Gate.io USDT perpetual tarafında da işlem
    görenleri kabul eder.

    Seçim sinyali değildir. Bu sınıf yalnızca işlem yapılabilecek güvenli
    evreni belirler. İşlem açılması için bot stratejisinin teknik sinyali ve
    Risk Manager onayı ayrıca gerekir.
    """

    def __init__(self) -> None:
        self.size = max(
            10,
            min(
                int(os.getenv("SAFE60_UNIVERSE_SIZE", "60")),
                100,
            ),
        )
        self.refresh_seconds = max(
            300,
            int(os.getenv("SAFE60_REFRESH_SECONDS", "21600")),
        )
        self.minimum_listing_days = max(
            0,
            int(os.getenv("SAFE60_MIN_LISTING_DAYS", "90")),
        )
        self.minimum_quote_volume = max(
            0.0,
            float(
                os.getenv(
                    "SAFE60_MIN_QUOTE_VOLUME_USD",
                    "50000000",
                )
            ),
        )
        self.maximum_daily_change = max(
            5.0,
            float(
                os.getenv(
                    "SAFE60_MAX_ABS_24H_CHANGE_PERCENT",
                    "25",
                )
            ),
        )
        self.exclude_meme_primary = (
            os.getenv("SAFE60_EXCLUDE_MEME_PRIMARY", "true")
            .strip()
            .lower()
            in {"1", "true", "yes", "on"}
        )
        self.timeout_seconds = max(
            5,
            int(os.getenv("SAFE60_REQUEST_TIMEOUT_SECONDS", "20")),
        )
        self.cache_file = Path(
            os.getenv(
                "SAFE60_CACHE_FILE",
                "runtime/binance_gate_safe60.json",
            )
        )
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._snapshot: dict[str, Any] | None = None
        self._loaded_at = 0.0

    @staticmethod
    def _base_asset(contract: str) -> str:
        normalized = normalize_contract(contract)
        return normalized[:-5] if normalized.endswith("_USDT") else normalized

    @staticmethod
    def _is_permanently_excluded(base_asset: str) -> bool:
        base = base_asset.upper()

        if base in STABLE_BASE_ASSETS:
            return True
        if base in INDEX_OR_SYNTHETIC_BASE_ASSETS:
            return True

        # Binance'in 1000PEPE benzeri çarpanlı sözleşmeleri aynı varlığın
        # farklı gösterimidir; güvenli evrende normal kontrat tercih edilir.
        if base.startswith("1000"):
            return True

        # Kaldıraçlı token isimleri.
        if base.endswith(("UP", "DOWN", "BULL", "BEAR")):
            return True

        return False

    def _request_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        response = requests.get(
            url,
            params=params,
            timeout=self.timeout_seconds,
            headers={"User-Agent": "QuantumEdge-Safe60/1.0"},
        )
        response.raise_for_status()
        return response.json()

    def _binance_exchange_info(self) -> dict[str, Any]:
        data = self._request_json(
            f"{BINANCE_FUTURES_BASE}/fapi/v1/exchangeInfo"
        )
        if not isinstance(data, dict):
            raise RuntimeError("Binance exchangeInfo formatı geçersiz")
        return data

    def _binance_tickers(self) -> list[dict[str, Any]]:
        data = self._request_json(
            f"{BINANCE_FUTURES_BASE}/fapi/v1/ticker/24hr"
        )
        if not isinstance(data, list):
            raise RuntimeError("Binance 24h ticker formatı geçersiz")
        return [item for item in data if isinstance(item, dict)]

    def _gate_contracts(self) -> dict[str, dict[str, Any]]:
        data = self._request_json(
            f"{GATE_API_BASE}/api/v4/futures/usdt/contracts"
        )
        if not isinstance(data, list):
            raise RuntimeError("Gate.io futures contract formatı geçersiz")

        output: dict[str, dict[str, Any]] = {}
        for item in data:
            if not isinstance(item, dict):
                continue

            contract = normalize_contract(str(item.get("name") or ""))
            if not contract.endswith("_USDT"):
                continue

            in_delisting = bool(item.get("in_delisting", False))
            trade_status = str(
                item.get("trade_status") or "tradable"
            ).lower()

            if in_delisting:
                continue
            if trade_status not in {
                "tradable",
                "trading",
                "enabled",
                "open",
                "",
            }:
                continue

            output[contract] = item

        return output

    @staticmethod
    def _subtypes(symbol_info: dict[str, Any]) -> set[str]:
        raw = symbol_info.get("underlyingSubType") or []
        if not isinstance(raw, list):
            return set()
        return {str(item).upper() for item in raw}

    def _candidate_rows(self) -> list[dict[str, Any]]:
        exchange_info = self._binance_exchange_info()
        tickers = {
            str(item.get("symbol") or "").upper(): item
            for item in self._binance_tickers()
        }
        gate_contracts = self._gate_contracts()

        now_ms = int(time.time() * 1000)
        rows: list[dict[str, Any]] = []

        for symbol_info in exchange_info.get("symbols", []):
            if not isinstance(symbol_info, dict):
                continue

            symbol = str(symbol_info.get("symbol") or "").upper()
            base = str(symbol_info.get("baseAsset") or "").upper()
            quote = str(symbol_info.get("quoteAsset") or "").upper()
            margin_asset = str(
                symbol_info.get("marginAsset") or ""
            ).upper()
            status = str(symbol_info.get("status") or "").upper()
            contract_type = str(
                symbol_info.get("contractType") or ""
            ).upper()

            if status != "TRADING":
                continue
            if contract_type != "PERPETUAL":
                continue
            if quote != "USDT" or margin_asset != "USDT":
                continue
            if not symbol.endswith("USDT"):
                continue
            if self._is_permanently_excluded(base):
                continue

            gate_contract = normalize_contract(symbol)
            if gate_contract not in gate_contracts:
                continue

            ticker = tickers.get(symbol)
            if not ticker:
                continue

            try:
                quote_volume = float(ticker.get("quoteVolume") or 0)
                daily_change = float(
                    ticker.get("priceChangePercent") or 0
                )
                trade_count = float(ticker.get("count") or 0)
                onboard_date = int(symbol_info.get("onboardDate") or 0)
            except (TypeError, ValueError):
                continue

            listing_days = (
                max(0.0, (now_ms - onboard_date) / 86_400_000)
                if onboard_date > 0
                else 0.0
            )
            subtypes = self._subtypes(symbol_info)
            meme = "MEME" in subtypes

            # Likidite ana puandır. Aşırı günlük hareket ve yeni liste
            # daha yüksek risk kabul edilerek puan düşürür.
            liquidity_score = math.log10(max(quote_volume, 1.0)) * 12.0
            trade_score = math.log10(max(trade_count, 1.0)) * 2.0
            age_score = min(12.0, listing_days / 90.0)
            stability_score = max(
                -20.0,
                14.0 - abs(daily_change) * 0.8,
            )
            major_bonus = MAJOR_PRIORITY.get(base, 0.0)
            meme_penalty = -18.0 if meme else 0.0
            new_listing_penalty = (
                -20.0
                if listing_days < self.minimum_listing_days
                else 0.0
            )

            score = (
                liquidity_score
                + trade_score
                + age_score
                + stability_score
                + major_bonus
                + meme_penalty
                + new_listing_penalty
            )

            rows.append(
                {
                    "contract": gate_contract,
                    "binance_symbol": symbol,
                    "base_asset": base,
                    "quote_volume_24h": quote_volume,
                    "price_change_percent_24h": daily_change,
                    "trade_count_24h": trade_count,
                    "listing_days": round(listing_days, 2),
                    "meme": meme,
                    "subtypes": sorted(subtypes),
                    "score": round(score, 4),
                }
            )

        return rows

    def _select_rows(
        self,
        rows: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        primary = [
            row
            for row in rows
            if float(row["quote_volume_24h"])
            >= self.minimum_quote_volume
            and float(row["listing_days"])
            >= self.minimum_listing_days
            and abs(float(row["price_change_percent_24h"]))
            <= self.maximum_daily_change
            and not (
                self.exclude_meme_primary
                and bool(row.get("meme"))
            )
        ]
        primary.sort(
            key=lambda row: float(row["score"]),
            reverse=True,
        )

        selected: list[dict[str, Any]] = []
        seen: set[str] = set()

        def extend(source: list[dict[str, Any]]) -> None:
            for row in source:
                contract = str(row["contract"])
                if contract in seen:
                    continue
                seen.add(contract)
                selected.append(row)
                if len(selected) >= self.size:
                    return

        extend(primary)

        # Ana filtre 60 sözleşmeye ulaşmazsa, Gate ve Binance'de işlem gören
        # kalanları güvenlik puanına göre kontrollü biçimde tamamlar.
        if len(selected) < self.size:
            secondary = sorted(
                rows,
                key=lambda row: float(row["score"]),
                reverse=True,
            )
            extend(secondary)

        return selected[: self.size]

    def _read_disk_cache(self) -> dict[str, Any] | None:
        if not self.cache_file.exists():
            return None
        try:
            data = json.loads(
                self.cache_file.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            return None

        if not isinstance(data, dict):
            return None
        symbols = data.get("symbols")
        if not isinstance(symbols, list) or not symbols:
            return None
        return data

    def _write_disk_cache(self, snapshot: dict[str, Any]) -> None:
        temp = self.cache_file.with_suffix(".tmp")
        temp.write_text(
            json.dumps(snapshot, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        temp.replace(self.cache_file)

    def refresh(self) -> dict[str, Any]:
        with self._lock:
            try:
                rows = self._candidate_rows()
                selected = self._select_rows(rows)

                if len(selected) < min(10, self.size):
                    raise RuntimeError(
                        "Binance-Gate ortak kontrat sayısı yetersiz"
                    )

                snapshot = {
                    "mode": "BINANCE_SAFE_60_GATE_INTERSECTION",
                    "generated_at": time.time(),
                    "source": "live",
                    "requested_size": self.size,
                    "count": len(selected),
                    "symbols": [
                        str(row["contract"])
                        for row in selected
                    ],
                    "ranked": selected,
                    "filters": {
                        "binance_market": "USDT-M PERPETUAL",
                        "binance_status": "TRADING",
                        "gate_market": "USDT PERPETUAL",
                        "minimum_listing_days": self.minimum_listing_days,
                        "minimum_quote_volume_usd": self.minimum_quote_volume,
                        "maximum_abs_24h_change_percent": (
                            self.maximum_daily_change
                        ),
                        "exclude_meme_primary": (
                            self.exclude_meme_primary
                        ),
                    },
                }
                self._snapshot = snapshot
                self._loaded_at = time.time()
                self._write_disk_cache(snapshot)
                return dict(snapshot)

            except (requests.RequestException, RuntimeError, OSError) as exc:
                cached = self._read_disk_cache()
                if cached:
                    cached = dict(cached)
                    cached["source"] = "disk_cache"
                    cached["refresh_error"] = (
                        f"{type(exc).__name__}: {exc}"
                    )
                    self._snapshot = cached
                    self._loaded_at = time.time()
                    return cached

                symbols = list(FALLBACK_SAFE_60[: self.size])
                fallback = {
                    "mode": "BINANCE_SAFE_60_GATE_INTERSECTION",
                    "generated_at": time.time(),
                    "source": "fallback",
                    "requested_size": self.size,
                    "count": len(symbols),
                    "symbols": symbols,
                    "ranked": [
                        {
                            "contract": symbol,
                            "score": 0.0,
                            "fallback": True,
                        }
                        for symbol in symbols
                    ],
                    "refresh_error": f"{type(exc).__name__}: {exc}",
                }
                self._snapshot = fallback
                self._loaded_at = time.time()
                return fallback

    def snapshot(
        self,
        *,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            stale = (
                self._snapshot is None
                or time.time() - self._loaded_at
                >= self.refresh_seconds
            )

        if force_refresh or stale:
            return self.refresh()

        with self._lock:
            return dict(self._snapshot or {})

    def symbols(
        self,
        *,
        force_refresh: bool = False,
    ) -> tuple[str, ...]:
        snapshot = self.snapshot(force_refresh=force_refresh)
        symbols = snapshot.get("symbols") or []
        return tuple(normalize_contract(item) for item in symbols)


binance_gate_safe60 = BinanceGateSafe60()
