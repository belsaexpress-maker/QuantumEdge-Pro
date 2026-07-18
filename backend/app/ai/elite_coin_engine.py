from __future__ import annotations

import math
import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from dataclasses import dataclass
from typing import Any

import requests

from app.ai.indicator_engine import ema, macd, rsi
from app.core.safe_coin_universe import safe_coin_universe


GATE_API_BASE = "https://api.gateio.ws/api/v4"



@dataclass
class EliteSignal:
    symbol: str
    strategy: str
    direction: str
    score: float
    price: float
    indicators: dict[str, Any]
    reasons: list[str]


class EliteCoinEngine:
    """
    TradingView tarzı gösterge doğrulaması kullanan güvenli coin motoru.

    Bu sınıf TradingView servisine bağlanmaz; TradingView'de yaygın kullanılan
    EMA, RSI, MACD, Bollinger, VWAP, ATR ve hacim kurallarını Gate.io mum
    verileri üzerinde yerel olarak hesaplar.
    """

    def __init__(self) -> None:
        self.timeframe = os.getenv("ELITE_SIGNAL_TIMEFRAME", "5m")
        self.candle_limit = int(
            os.getenv("ELITE_SIGNAL_CANDLE_LIMIT", "220")
        )
        self.minimum_score = float(
            os.getenv("ELITE_MIN_SIGNAL_SCORE", "68")
        )
        self.symbol_cooldown_seconds = int(
            os.getenv("ELITE_SYMBOL_COOLDOWN_SECONDS", "900")
        )
        self._cache_seconds = int(
            os.getenv("ELITE_ANALYSIS_CACHE_SECONDS", "20")
        )
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._candle_cache: dict[
            str,
            tuple[float, list[dict[str, float]]],
        ] = {}
        self._cooldowns: dict[str, float] = {}
        self._workers = max(
            2,
            min(
                int(os.getenv("ELITE_ANALYSIS_WORKERS", "8")),
                16,
            ),
        )
        self._lock = threading.RLock()

    @property
    def symbols(self) -> list[str]:
        return [
            contract.replace("_", "")
            for contract in safe_coin_universe()
        ]

    @staticmethod
    def to_pair(symbol: str) -> str:
        normalized = symbol.upper().replace("_", "")
        if normalized.endswith("USDT"):
            return f"{normalized[:-4]}_USDT"
        return normalized

    def get_candles(self, symbol: str) -> list[dict[str, float]]:
        normalized = symbol.upper().replace("_", "")
        now = time.time()

        with self._lock:
            cached = self._candle_cache.get(normalized)
            if cached and now - cached[0] < self._cache_seconds:
                return list(cached[1])

        pair = self.to_pair(normalized)
        response = requests.get(
            f"{GATE_API_BASE}/spot/candlesticks",
            params={
                "currency_pair": pair,
                "interval": self.timeframe,
                "limit": min(max(self.candle_limit, 60), 1000),
            },
            timeout=20,
        )
        response.raise_for_status()
        raw = response.json()

        candles: list[dict[str, float]] = []
        for row in reversed(raw):
            if not isinstance(row, list) or len(row) < 6:
                continue
            # Gate spot candlestick:
            # timestamp, quote_volume, close, high, low, open, base_volume
            try:
                candles.append(
                    {
                        "timestamp": float(row[0]),
                        "quote_volume": float(row[1]),
                        "close": float(row[2]),
                        "high": float(row[3]),
                        "low": float(row[4]),
                        "open": float(row[5]),
                        "volume": float(row[6]) if len(row) > 6 else 0.0,
                    }
                )
            except (TypeError, ValueError):
                continue

        with self._lock:
            self._candle_cache[normalized] = (
                time.time(),
                list(candles),
            )

        return candles

    @staticmethod
    def _sma(values: list[float], period: int) -> float | None:
        if len(values) < period:
            return None
        return sum(values[-period:]) / period

    @staticmethod
    def _stddev(values: list[float], period: int) -> float | None:
        if len(values) < period:
            return None
        sample = values[-period:]
        mean = sum(sample) / period
        variance = sum((value - mean) ** 2 for value in sample) / period
        return math.sqrt(variance)

    @staticmethod
    def _atr(candles: list[dict[str, float]], period: int = 14) -> float | None:
        if len(candles) <= period:
            return None
        ranges: list[float] = []
        for index in range(1, len(candles)):
            current = candles[index]
            previous = candles[index - 1]
            ranges.append(
                max(
                    current["high"] - current["low"],
                    abs(current["high"] - previous["close"]),
                    abs(current["low"] - previous["close"]),
                )
            )
        return sum(ranges[-period:]) / period

    @staticmethod
    def _vwap(candles: list[dict[str, float]], period: int = 30) -> float | None:
        if len(candles) < period:
            return None
        selected = candles[-period:]
        numerator = 0.0
        denominator = 0.0
        for candle in selected:
            typical = (
                candle["high"] + candle["low"] + candle["close"]
            ) / 3.0
            volume = max(candle.get("volume", 0.0), 0.0)
            numerator += typical * volume
            denominator += volume
        return numerator / denominator if denominator > 0 else None

    @staticmethod
    def _volume_ratio(
        candles: list[dict[str, float]],
        period: int = 20,
    ) -> float:
        if len(candles) < period + 1:
            return 1.0
        current = max(candles[-1].get("volume", 0.0), 0.0)
        average = sum(
            max(candle.get("volume", 0.0), 0.0)
            for candle in candles[-period - 1:-1]
        ) / period
        return current / average if average > 0 else 1.0

    def analyze(
        self,
        symbol: str,
        strategy: str,
    ) -> dict[str, Any]:
        cache_key = f"{symbol}:{strategy}:{self.timeframe}"
        now = time.time()

        with self._lock:
            cached = self._cache.get(cache_key)
            if cached and now - cached[0] < self._cache_seconds:
                return dict(cached[1])

        candles = self.get_candles(symbol)
        if len(candles) < 60:
            result = {
                "symbol": symbol,
                "strategy": strategy,
                "direction": "WAIT",
                "score": 0.0,
                "price": 0.0,
                "indicators": {},
                "reasons": ["Yeterli mum verisi yok"],
            }
            return result

        closes = [candle["close"] for candle in candles]
        highs = [candle["high"] for candle in candles]
        lows = [candle["low"] for candle in candles]
        price = closes[-1]

        ema20 = ema(closes, 20)
        ema50 = ema(closes, 50)
        ema200 = ema(closes, 200)
        rsi14 = rsi(closes, 14)
        macd_data = macd(closes)
        atr14 = self._atr(candles)
        vwap30 = self._vwap(candles, 30)
        middle = self._sma(closes, 20)
        deviation = self._stddev(closes, 20)
        upper = middle + 2 * deviation if middle and deviation else None
        lower = middle - 2 * deviation if middle and deviation else None
        volume_ratio = self._volume_ratio(candles)
        recent_high = max(highs[-20:])
        recent_low = min(lows[-20:])
        prior_high = max(highs[-21:-1])
        prior_low = min(lows[-21:-1])
        atr_percent = (
            atr14 / price * 100.0
            if atr14 and price > 0
            else 0.0
        )

        indicators = {
            "ema20": ema20,
            "ema50": ema50,
            "ema200": ema200,
            "rsi": rsi14,
            "macd": macd_data,
            "atr": atr14,
            "atr_percent": round(atr_percent, 4),
            "vwap": vwap30,
            "bollinger_upper": upper,
            "bollinger_middle": middle,
            "bollinger_lower": lower,
            "volume_ratio": round(volume_ratio, 4),
            "recent_high": recent_high,
            "recent_low": recent_low,
        }

        score = 35.0
        reasons: list[str] = []
        direction = "WAIT"
        strategy = strategy.upper()

        trend_long = bool(
            ema20 and ema50 and price > ema20 > ema50
        )
        trend_short = bool(
            ema20 and ema50 and price < ema20 < ema50
        )
        macd_hist = macd_data.get("histogram")
        above_vwap = bool(vwap30 and price >= vwap30)
        below_vwap = bool(vwap30 and price <= vwap30)

        # Excess volatility is penalized instead of rewarded.
        if 0.25 <= atr_percent <= 2.2:
            score += 10
            reasons.append("Dengeli ATR")
        elif atr_percent > 3.5:
            score -= 22
            reasons.append("Aşırı volatilite cezası")

        if volume_ratio >= 1.15:
            score += min(15, volume_ratio * 5)
            reasons.append("Hacim doğrulaması")
        elif volume_ratio < 0.65:
            score -= 10
            reasons.append("Zayıf hacim")

        if strategy == "GRID":
            bandwidth = (
                (upper - lower) / middle * 100
                if upper and lower and middle
                else 0
            )
            flat_ema = bool(
                ema20 and ema50
                and abs(ema20 - ema50) / price * 100 < 0.45
            )
            if flat_ema and 0.6 <= bandwidth <= 4.5:
                score += 30
                direction = "LONG"
                reasons.append("Yatay bant doğrulandı")
            if rsi14 and 38 <= rsi14 <= 62:
                score += 12

        elif strategy == "SCALPING":
            if trend_long and above_vwap:
                score += 26
                direction = "LONG"
                reasons.append("EMA + VWAP long uyumu")
            if rsi14 and 48 <= rsi14 <= 68:
                score += 12
            if macd_hist is not None and macd_hist > 0:
                score += 12

        elif strategy == "DCA":
            if ema50 and price >= ema50 * 0.985:
                score += 18
                reasons.append("Ana trend korunuyor")
            if lower and price <= lower * 1.01:
                score += 20
                direction = "LONG"
                reasons.append("Bollinger alt bant")
            if rsi14 and 30 <= rsi14 <= 48:
                score += 15

        elif strategy == "MOMENTUM":
            if trend_long:
                score += 25
                direction = "LONG"
                reasons.append("EMA20/50 trend")
            if macd_hist is not None and macd_hist > 0:
                score += 15
                reasons.append("MACD pozitif")
            if rsi14 and 52 <= rsi14 <= 70:
                score += 12

        elif strategy == "BREAKOUT":
            if price > prior_high and volume_ratio >= 1.3:
                score += 35
                direction = "LONG"
                reasons.append("Hacimli 20 mum kırılımı")
            elif price < prior_low and volume_ratio >= 1.3:
                score += 35
                direction = "SHORT"
                reasons.append("Hacimli aşağı kırılım")
            if trend_long:
                score += 10

        elif strategy == "MEAN_REVERSION":
            if lower and price <= lower and rsi14 and rsi14 <= 36:
                score += 35
                direction = "LONG"
                reasons.append("Aşırı satım dönüş adayı")
            elif upper and price >= upper and rsi14 and rsi14 >= 68:
                score += 35
                direction = "SHORT"
                reasons.append("Aşırı alım dönüş adayı")
            if volume_ratio >= 0.8:
                score += 8

        elif strategy == "AI":
            confirmations = 0
            if trend_long:
                confirmations += 1
                score += 14
            if above_vwap:
                confirmations += 1
                score += 12
            if macd_hist is not None and macd_hist > 0:
                confirmations += 1
                score += 12
            if rsi14 and 48 <= rsi14 <= 68:
                confirmations += 1
                score += 12
            if volume_ratio >= 1.1:
                confirmations += 1
                score += 10
            if confirmations >= 3:
                direction = "LONG"
                reasons.append(f"{confirmations} gösterge doğrulaması")

        score = round(max(0.0, min(100.0, score)), 2)
        if score < self.minimum_score:
            direction = "WAIT"

        result = {
            "symbol": symbol,
            "strategy": strategy,
            "direction": direction,
            "score": score,
            "price": price,
            "indicators": indicators,
            "reasons": reasons,
        }

        with self._lock:
            self._cache[cache_key] = (now, dict(result))

        return result

    def mark_used(self, symbol: str) -> None:
        with self._lock:
            self._cooldowns[symbol.upper()] = (
                time.time() + self.symbol_cooldown_seconds
            )

    def available(self, symbol: str) -> bool:
        with self._lock:
            expiry = self._cooldowns.get(symbol.upper(), 0)
            if expiry <= time.time():
                self._cooldowns.pop(symbol.upper(), None)
                return True
            return False

    def select(
        self,
        *,
        strategy: str,
        active_symbols: set[str] | None = None,
        previous_symbol: str | None = None,
    ) -> dict[str, Any] | None:
        active_symbols = {
            symbol.upper()
            for symbol in (active_symbols or set())
        }
        rows: list[dict[str, Any]] = []

        eligible = [
            symbol
            for symbol in self.symbols
            if symbol not in active_symbols
            and self.available(symbol)
        ]

        with ThreadPoolExecutor(
            max_workers=self._workers
        ) as executor:
            futures = {
                executor.submit(
                    self.analyze,
                    symbol,
                    strategy,
                ): symbol
                for symbol in eligible
            }

            for future in as_completed(futures):
                symbol = futures[future]
                try:
                    analysis = future.result()
                except (
                    requests.RequestException,
                    ValueError,
                    TypeError,
                    RuntimeError,
                ):
                    continue

                if analysis["direction"] == "WAIT":
                    continue

                if (
                    previous_symbol
                    and symbol == previous_symbol.upper()
                ):
                    analysis["score"] = max(
                        0,
                        float(analysis["score"]) - 15,
                    )

                rows.append(analysis)

        if not rows:
            return None

        rows.sort(
            key=lambda item: float(item.get("score", 0)),
            reverse=True,
        )
        shortlist = rows[: min(5, len(rows))]
        lowest = min(float(item["score"]) for item in shortlist)
        weights = [
            max(1.0, float(item["score"]) - lowest + 1.0) ** 1.3
            for item in shortlist
        ]
        return random.choices(shortlist, weights=weights, k=1)[0]

    def pool_snapshot(self) -> dict[str, Any]:
        return {
            "symbols": list(self.symbols),
            "count": len(self.symbols),
            "universe_mode": "BINANCE_SAFE_60_GATE_INTERSECTION",
            "timeframe": self.timeframe,
            "minimum_score": self.minimum_score,
            "cooldown_seconds": self.symbol_cooldown_seconds,
        }


elite_coin_engine = EliteCoinEngine()
