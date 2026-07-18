from __future__ import annotations

import os
import json
import math
import asyncio
import time
import uuid
from collections import deque
from app.core.safe_coin_universe import filter_safe_rows, is_safe_coin, normalize_contract
from dataclasses import asdict, dataclass, field
from typing import Any

from app.strategy_lab.gateio_testnet import (
    GateioTestnetError,
    market_client,
)
from app.trading.trade_executor import execute_trade


@dataclass
class PaperPosition:
    id: str
    contract: str
    side: str
    entry_price: float
    quantity_usd: float
    leverage: int
    tp_percent: float
    sl_percent: float
    opened_at: float
    current_price: float
    unrealized_pnl: float = 0.0
    price_change_percent: float = 0.0
    roi_percent: float = 0.0


@dataclass
class PaperTrade:
    id: str
    bot_id: str
    contract: str
    side: str
    entry_price: float
    exit_price: float
    quantity_usd: float
    leverage: int
    pnl: float
    pnl_percent: float
    reason: str
    opened_at: float
    closed_at: float


@dataclass
class StrategyBotState:
    id: str
    name: str
    description: str
    strategy_type: str
    status: str = "stopped"
    symbol_mode: str = "AUTO"
    amount_usd: float = 15.0
    leverage: int = 5
    tp_percent: float = 1.0
    sl_percent: float = 0.6
    scan_interval_seconds: int = 5
    min_score: float = 40.0
    realized_pnl: float = 0.0
    realized_roi_percent: float = 0.0
    trades_count: int = 0
    wins: int = 0
    losses: int = 0
    last_signal: str = "WAIT"
    last_contract: str | None = None
    last_error: str | None = None
    started_at: float | None = None
    updated_at: float = field(default_factory=time.time)
    last_market_at: float | None = None
    position: PaperPosition | None = None
    execution_mode: str = "PAPER"
    coin_cooldown_seconds: int = 180
    recent_coin_limit: int = 6
    recent_contracts: list[dict[str, Any]] = field(default_factory=list)
    score: int = 80
    timeframe: str = "1H"
    supported_symbols: list[str] = field(default_factory=lambda: ["AUTO"])
    source: str = "QuantumEdge adaptation"

    @property
    def win_rate(self) -> float:
        if not self.trades_count:
            return 0.0
        return round(self.wins / self.trades_count * 100, 2)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["win_rate"] = self.win_rate
        return data


class StrategyLabBotManager:
    # Küçük fiyat hareketlerinde, komisyon/kayma nedeniyle zararlı TP kapanışlarını engeller.
    MIN_LIVE_HOLD_SECONDS = max(0, int(os.getenv("STRATEGY_MIN_LIVE_HOLD_SECONDS", "120")))
    MIN_TAKE_PROFIT_ROI_PERCENT = max(0.0, float(os.getenv("STRATEGY_MIN_TAKE_PROFIT_ROI_PERCENT", "10")))
    ESTIMATED_ROUND_TRIP_FEE_PERCENT = max(0.0, float(os.getenv("STRATEGY_ESTIMATED_ROUND_TRIP_FEE_PERCENT", "0.18")))
    MIN_NET_PROFIT_USDT = max(0.0, float(os.getenv("STRATEGY_MIN_NET_PROFIT_USDT", "0.02")))
    MARKET_CACHE_TTL_SECONDS = 4.0
    MARKET_LIMIT = int(os.getenv("STRATEGY_LAB_MAX_SYMBOLS", "60"))

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._market_lock = asyncio.Lock()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._trades: list[PaperTrade] = []
        self._market_cache: list[dict[str, Any]] = []
        self._market_cache_at: float = 0.0
        self._global_recent_contracts: deque[tuple[str, float]] = deque(maxlen=30)
        self.GLOBAL_COIN_COOLDOWN_SECONDS = 60

        self._bots: dict[str, StrategyBotState] = {
            "supertrend_trend": StrategyBotState(
                id="supertrend_trend", name="Süper Trend Trendi",
                description="Wilder ATR, SuperTrend yön değişimi, trend ve volatilite filtresi kullanan QuantumEdge uyarlaması.",
                strategy_type="SUPER_TREND", tp_percent=1.4, sl_percent=2.8, min_score=48.0,
                score=93, timeframe="30M / 1H", supported_symbols=["BTC_USDT", "AUTO"],
            ),
            "private_alpha": StrategyBotState(
                id="private_alpha", name="Özel Alfa",
                description="Trend, momentum, hacim, funding ve volatiliteyi çok faktörlü puanlayan QuantumEdge alfa modeli.",
                strategy_type="PRIVATE_ALPHA", tp_percent=1.2, sl_percent=3.0, min_score=55.0,
                score=92, timeframe="5M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "AUTO"],
            ),
            "baopu": StrategyBotState(
                id="baopu", name="Baopu",
                description="Rejim kırılımı, güçlü hareket, geniş aralık ve hacim teyidi kullanan trend-breakout uyarlaması.",
                strategy_type="BAOPU", tp_percent=2.2, sl_percent=4.0, min_score=58.0,
                score=89, timeframe="4H", supported_symbols=["ETH_USDT", "AUTO"],
            ),
            "near_dualthrust_v2": StrategyBotState(
                id="near_dualthrust_v2", name="NEAR-DualThrust v2.0",
                description="K=0.55/P=3 yaklaşımı, EMA eğimi, mum kalitesi ve kademeli risk mantığının QuantumEdge uyarlaması.",
                strategy_type="DUAL_THRUST", tp_percent=1.8, sl_percent=3.2, min_score=50.0,
                score=88, timeframe="1H", supported_symbols=["NEAR_USDT", "FET_USDT", "TAO_USDT", "LINK_USDT"],
            ),
            "ichimoku_sar_1h": StrategyBotState(
                id="ichimoku_sar_1h", name="Ichimoku+SAR+1H+21X",
                description="Ichimoku trend yönü, SAR dönüşü ve momentum onayı kullanan 1 saatlik trend takip uyarlaması.",
                strategy_type="ICHIMOKU_SAR", tp_percent=1.5, sl_percent=3.5, min_score=50.0,
                score=87, timeframe="1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "AUTO"],
            ),
            "impulse_entry": StrategyBotState(
                id="impulse_entry", name="Darbe Girişi",
                description="Special-K benzeri momentum bileşimi, ani hacim ve fiyat darbesini puanlayan çok faktörlü giriş motoru.",
                strategy_type="IMPULSE_ENTRY", tp_percent=1.4, sl_percent=3.0, min_score=57.0,
                score=87, timeframe="1H", supported_symbols=["ETH_USDT", "AUTO"],
            ),
            "eth_4h_trend": StrategyBotState(
                id="eth_4h_trend", name="ETH 4H Trend",
                description="Çift hareketli ortalama trend zamanlaması ve çift yönlü işlem mantığının 4 saatlik uyarlaması.",
                strategy_type="ETH_4H_TREND", tp_percent=2.0, sl_percent=4.0, min_score=46.0,
                score=83, timeframe="4H", supported_symbols=["ETH_USDT"],
            ),
            "eth_1h_pullback": StrategyBotState(
                id="eth_1h_pullback", name="ETH 1H Geri Çekilme",
                description="Ana trend içinde kontrollü geri çekilme, toparlanma ve kırılım teyidi kullanan 1 saatlik model.",
                strategy_type="ETH_PULLBACK", tp_percent=1.4, sl_percent=3.2, min_score=44.0,
                score=82, timeframe="1H", supported_symbols=["ETH_USDT"],
            ),
            "ema10_20_atr": StrategyBotState(
                id="ema10_20_atr", name="EMA10_20_ATR Trend",
                description="EMA10/EMA20 yönü, ATR volatilite ve fiyat momentumu ile çalışan trend uyarlaması.",
                strategy_type="EMA_ATR", tp_percent=1.6, sl_percent=3.5, min_score=45.0,
                score=81, timeframe="1H", supported_symbols=["FET_USDT", "DOGE_USDT", "TAO_USDT", "NEAR_USDT", "AUTO"],
            ),
            "keltner": StrategyBotState(
                id="keltner", name="Kentner",
                description="Keltner kanal sapması, trend yönü ve mean-reversion teyidi kullanan QuantumEdge uyarlaması.",
                strategy_type="KELTNER", tp_percent=1.2, sl_percent=3.8, min_score=40.0,
                score=80, timeframe="1H / 4H", supported_symbols=["ETH_USDT", "BTC_USDT", "AUTO"],
            ),
            "pine_qfl_mean_reversal": StrategyBotState(
                id="pine_qfl_mean_reversal", name="3C QFL Mean Reversal",
                description="QFL fractal base, hacim filtresi, base order ve safety order yapısı.",
                strategy_type="PINE_QFL", tp_percent=1.0, sl_percent=20.0, min_score=40.0,
                score=90, timeframe="15M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "LINK_USDT", "NEAR_USDT", "AVAX_USDT", "AUTO"],
                source="3C QFL Mean reversal v3.1 Pine adaptation",
            ),
            "pine_3commas_dca_v2": StrategyBotState(
                id="pine_3commas_dca_v2", name="3Commas DCA Bot v2",
                description="RSI/başlangıç koşulu, base order, safety order, hacim ve adım ölçekleme yapısı.",
                strategy_type="PINE_DCA_V2", tp_percent=4.5, sl_percent=10.0, min_score=35.0,
                score=88, timeframe="15M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "LINK_USDT", "NEAR_USDT", "AVAX_USDT", "AUTO"],
                source="Backtesting 3commas DCA Bot v2 Pine adaptation",
            ),
            "pine_template_trailing": StrategyBotState(
                id="pine_template_trailing", name="Template Trailing Strategy",
                description="Long/short giriş, trailing take-profit, stop-loss, reverse ve cooldown yapısı.",
                strategy_type="PINE_TRAILING", tp_percent=2.0, sl_percent=3.0, min_score=45.0,
                score=87, timeframe="15M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "LINK_USDT", "NEAR_USDT", "AVAX_USDT", "AUTO"],
                source="Template Trailing Strategy v53 Pine adaptation",
            ),
            "pine_mean_quantum": StrategyBotState(
                id="pine_mean_quantum", name="3C Mean Quantum Bot",
                description="Ortalama dönüş, kademeli safety order ve trailing take-profit yapısı.",
                strategy_type="PINE_MEAN_QUANTUM", tp_percent=1.0, sl_percent=12.0, min_score=36.0,
                score=86, timeframe="15M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "LINK_USDT", "NEAR_USDT", "AVAX_USDT", "AUTO"],
                source="3C Mean Quantum Bot Pine adaptation",
            ),
            "pine_dca_long_short": StrategyBotState(
                id="pine_dca_long_short", name="DCA Bot Long/Short",
                description="Long ve short için ayrı base order, safety order ve take-profit yapısı.",
                strategy_type="PINE_DCA_LS", tp_percent=1.2, sl_percent=12.0, min_score=38.0,
                score=89, timeframe="15M / 1H", supported_symbols=["BTC_USDT", "ETH_USDT", "SOL_USDT", "LINK_USDT", "NEAR_USDT", "AVAX_USDT", "AUTO"],
                source="DCA Bot Long/Short Pine adaptation",
            ),
            "freqtrade_momentum": StrategyBotState(
                id="freqtrade_momentum",
                name="Freqtrade Momentum Bot",
                description=(
                    "Hacim ve 24 saatlik momentum gücüne göre "
                    "LONG/SHORT PAPER veya LIVE işlem açar."
                ),
                strategy_type="MOMENTUM",
                tp_percent=1.2,
                sl_percent=3.0,
                min_score=48.0,
            ),
            "hummingbot_market_maker": StrategyBotState(
                id="hummingbot_market_maker",
                name="Hummingbot Market Maker",
                description=(
                    "Düşük spread ve dengeli emir defteri bulunan "
                    "kontratlarda kısa süreli işlem yapar."
                ),
                strategy_type="MARKET_MAKER",
                tp_percent=0.6,
                sl_percent=3.0,
                min_score=35.0,
            ),
            "jesse_breakout": StrategyBotState(
                id="jesse_breakout",
                name="Jesse Breakout Bot",
                description=(
                    "Güçlü hareket ve geniş günlük aralık bulunan "
                    "kontratlarda breakout yönünde işlem açar."
                ),
                strategy_type="BREAKOUT",
                tp_percent=1.5,
                sl_percent=3.5,
                min_score=52.0,
            ),
            "octobot_grid": StrategyBotState(
                id="octobot_grid",
                name="OctoBot Grid Bot",
                description=(
                    "Yatay ve orta hareketli piyasalarda kısa hedefli "
                    "grid benzeri işlem yapar."
                ),
                strategy_type="GRID",
                tp_percent=0.8,
                sl_percent=3.2,
                min_score=30.0,
            ),
            "octobot_dca": StrategyBotState(
                id="octobot_dca",
                name="OctoBot DCA Bot",
                description=(
                    "Aşırı hareket sonrası kontrollü ters yön "
                    "girişleri üretir."
                ),
                strategy_type="DCA",
                tp_percent=1.0,
                sl_percent=4.0,
                min_score=42.0,
            ),
        }

    async def list_bots(self) -> list[dict[str, Any]]:
        async with self._lock:
            return [bot.to_dict() for bot in self._bots.values()]

    async def get_bot(self, bot_id: str) -> StrategyBotState:
        async with self._lock:
            bot = self._bots.get(bot_id)
            if bot is None:
                raise KeyError(bot_id)
            return bot

    @staticmethod
    def _allowed_symbols(bot: StrategyBotState) -> set[str]:
        """Return the concrete whitelist for a strategy.

        AUTO is a selection mode, not a tradable symbol. When a strategy
        declares concrete supported symbols, AUTO must scan only that list.
        Bots whose metadata contains only AUTO keep the legacy full-universe
        behaviour.
        """
        return {
            normalize_contract(symbol)
            for symbol in bot.supported_symbols
            if str(symbol).strip().upper() != "AUTO"
        }

    async def start_bot(
        self,
        bot_id: str,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        async with self._lock:
            bot = self._bots.get(bot_id)
            if bot is None:
                raise KeyError(bot_id)

            if bot.status == "running":
                return bot.to_dict()

            if config:
                bot.amount_usd = max(
                    1.0,
                    min(
                        float(config.get("amount_usd", bot.amount_usd)),
                        10000.0,
                    ),
                )
                bot.leverage = max(
                    1,
                    min(
                        int(config.get("leverage", bot.leverage)),
                        20,
                    ),
                )
                bot.tp_percent = max(
                    0.1,
                    min(
                        float(config.get("tp_percent", bot.tp_percent)),
                        10.0,
                    ),
                )
                bot.sl_percent = max(
                    0.1,
                    min(
                        float(config.get("sl_percent", bot.sl_percent)),
                        10.0,
                    ),
                )
                requested_symbol_mode = str(
                    config.get("symbol_mode", bot.symbol_mode)
                ).upper().replace("/", "_").replace("-", "_")
                allowed_symbols = self._allowed_symbols(bot)
                if (
                    requested_symbol_mode != "AUTO"
                    and allowed_symbols
                    and normalize_contract(requested_symbol_mode) not in allowed_symbols
                ):
                    allowed_text = ", ".join(sorted(allowed_symbols))
                    raise ValueError(
                        f"{bot.name} yalnızca şu coinlerde çalışabilir: {allowed_text}. "
                        "AUTO seçimi de yalnızca bu listeyi tarar."
                    )
                bot.symbol_mode = requested_symbol_mode
                bot.scan_interval_seconds = max(
                    5,
                    min(
                        int(
                            config.get(
                                "scan_interval_seconds",
                                bot.scan_interval_seconds,
                            )
                        ),
                        60,
                    ),
                )
                bot.execution_mode = str(
                    config.get("execution_mode", bot.execution_mode)
                ).upper()
                bot.coin_cooldown_seconds = max(
                    0,
                    min(
                        int(
                            config.get(
                                "coin_cooldown_seconds",
                                bot.coin_cooldown_seconds,
                            )
                        ),
                        86400,
                    ),
                )
                bot.recent_coin_limit = max(
                    1,
                    min(
                        int(
                            config.get(
                                "recent_coin_limit",
                                bot.recent_coin_limit,
                            )
                        ),
                        30,
                    ),
                )

            bot.status = "running"
            bot.started_at = time.time()
            bot.updated_at = time.time()
            bot.last_error = None

            old_task = self._tasks.pop(bot_id, None)
            if old_task and not old_task.done():
                old_task.cancel()

            task = asyncio.create_task(
                self._run_bot(bot_id),
                name=f"strategy-lab-{bot_id}",
            )
            self._tasks[bot_id] = task
            return bot.to_dict()

    async def stop_bot(self, bot_id: str) -> dict[str, Any]:
        async with self._lock:
            bot = self._bots.get(bot_id)
            if bot is None:
                raise KeyError(bot_id)

            bot.status = "stopped"
            bot.updated_at = time.time()
            task = self._tasks.pop(bot_id, None)

        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        async with self._lock:
            return self._bots[bot_id].to_dict()

    async def close_position(
        self,
        bot_id: str,
        reason: str = "MANUAL_CLOSE",
    ) -> dict[str, Any]:
        async with self._lock:
            bot = self._bots.get(bot_id)
            if bot is None:
                raise KeyError(bot_id)
            position = bot.position
            if position is None:
                raise ValueError("Bu botta açık pozisyon yok")

            execution_mode = bot.execution_mode
            bot_config = self._execution_config(bot)
            current_price = position.current_price
            side = position.side
            contract = position.contract

        if execution_mode == "LIVE":
            result = await asyncio.to_thread(
                execute_trade,
                contract,
                "SELL" if side == "LONG" else "BUY",
                current_price,
                0,
                mode_override="LIVE",
                source="strategy_lab",
                bot_id=bot_id,
                amount_usd=bot_config["amount_usd"],
                leverage=bot_config["leverage"],
                tp_percent=bot_config["tp_percent"],
                sl_percent=bot_config["sl_percent"],
                close=True,
                close_reason=reason,
            )
            if result.get("error"):
                raise ValueError(result["error"])

        async with self._lock:
            bot = self._bots[bot_id]
            if bot.position is not None:
                self._close_position_locked(
                    bot,
                    bot.position.current_price,
                    reason,
                )
            return bot.to_dict()

    def _close_position_locked(
        self,
        bot: StrategyBotState,
        exit_price: float,
        reason: str,
    ) -> None:
        position = bot.position
        if position is None:
            return

        trade = PaperTrade(
            id=str(uuid.uuid4()),
            bot_id=bot.id,
            contract=position.contract,
            side=position.side,
            entry_price=position.entry_price,
            exit_price=exit_price,
            quantity_usd=position.quantity_usd,
            leverage=position.leverage,
            pnl=round(position.unrealized_pnl, 6),
            pnl_percent=round(position.roi_percent, 6),
            reason=reason,
            opened_at=position.opened_at,
            closed_at=time.time(),
        )
        self._trades.append(trade)
        bot.realized_pnl = round(bot.realized_pnl + trade.pnl, 6)
        bot.realized_roi_percent = round(
            bot.realized_roi_percent + trade.pnl_percent,
            6,
        )
        bot.trades_count += 1

        if trade.pnl >= 0:
            bot.wins += 1
        else:
            bot.losses += 1

        bot.position = None
        bot.last_signal = "WAIT"
        bot.updated_at = time.time()

    async def stop_all(self) -> None:
        for bot_id in list(self._bots):
            try:
                await self.stop_bot(bot_id)
            except KeyError:
                continue

    async def get_trades(
        self,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        async with self._lock:
            rows = self._trades[-max(1, min(limit, 500)):]
            return [asdict(item) for item in reversed(rows)]

    def clear_market_cache(self) -> None:
        self._market_cache = []
        self._market_cache_at = 0.0

    async def _get_shared_tickers(self) -> list[dict[str, Any]]:
        now = time.monotonic()

        if (
            self._market_cache
            and now - self._market_cache_at
            < self.MARKET_CACHE_TTL_SECONDS
        ):
            return self._market_cache

        async with self._market_lock:
            now = time.monotonic()
            if (
                self._market_cache
                and now - self._market_cache_at
                < self.MARKET_CACHE_TTL_SECONDS
            ):
                return self._market_cache

            tickers = await market_client.get_ranked_tickers(
                limit=self.MARKET_LIMIT
            )
            self._market_cache = tickers
            self._market_cache_at = time.monotonic()
            return tickers

    async def _run_bot(self, bot_id: str) -> None:
        try:
            while True:
                async with self._lock:
                    bot = self._bots[bot_id]
                    if bot.status != "running":
                        return
                    interval = max(5, bot.scan_interval_seconds)

                try:
                    tickers = await self._get_shared_tickers()
                    await self._process_tick(bot_id, tickers)
                except GateioTestnetError as exc:
                    await self._set_error(bot_id, str(exc))
                except Exception as exc:
                    await self._set_error(
                        bot_id,
                        f"{type(exc).__name__}: {exc}",
                    )

                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            raise

    async def _set_error(
        self,
        bot_id: str,
        message: str | None,
    ) -> None:
        async with self._lock:
            bot = self._bots.get(bot_id)
            if bot is None:
                return
            bot.last_error = message
            bot.updated_at = time.time()

    async def _process_tick(
        self,
        bot_id: str,
        tickers: list[dict[str, Any]],
    ) -> None:
        async with self._lock:
            bot = self._bots[bot_id]
            position = bot.position
            bot.last_market_at = time.time()

            strategy_snapshot = {
                "strategy_type": bot.strategy_type,
                "symbol_mode": bot.symbol_mode,
                "min_score": bot.min_score,
                **self._execution_config(bot),
            }

        if position is not None:
            # LIVE modunda Gate.io gerçeği kaynak kabul edilir. TP/SL tetik emri,
            # manuel işlem veya borsa tarafındaki kapanış gerçekleştiyse yerel kartı
            # aynı tarama döngüsünde kapat ve hayalet pozisyon bırakma.
            if strategy_snapshot.get("execution_mode") == "LIVE":
                try:
                    from app.services.auto_live_bot_executor import auto_live_bot_executor
                    sync_result = await asyncio.to_thread(auto_live_bot_executor.synchronize)
                    active = sync_result.get("exchange_active_positions", {})
                    if float(active.get(position.contract, 0) or 0) == 0:
                        ticker_row = next((row for row in tickers if row["contract"] == position.contract), None)
                        exchange_exit_price = float((ticker_row or {}).get("last") or position.current_price or position.entry_price)
                        async with self._lock:
                            live_bot = self._bots.get(bot_id)
                            if live_bot is not None and live_bot.position is not None:
                                self._close_position_locked(live_bot, exchange_exit_price, "EXCHANGE_POSITION_CLOSED")
                                live_bot.last_error = None
                                live_bot.last_signal = "WAIT"
                                live_bot.updated_at = time.time()
                        return
                except Exception as exc:
                    # Geçici senkronizasyon hatası botu durdurmaz; kartta görünür olur.
                    await self._set_error(bot_id, f"Gate.io pozisyon senkronizasyonu: {exc}")

            ticker = next(
                (
                    row
                    for row in tickers
                    if row["contract"] == position.contract
                ),
                None,
            )
            if ticker:
                await self._update_position(
                    bot_id,
                    float(ticker["last"]),
                )
            return

        async with self._lock:
            live_bot_state = self._bots[bot_id]
            candidate = self._select_candidate_from_snapshot(
                live_bot_state,
                tickers,
            )

        if candidate is None:
            async with self._lock:
                bot = self._bots[bot_id]
                bot.last_signal = "WAIT"
                bot.updated_at = time.time()
            return

        signal = self._strategy_signal_from_snapshot(
            strategy_snapshot,
            candidate,
        )

        async with self._lock:
            bot = self._bots[bot_id]
            if bot.status != "running" or bot.position is not None:
                return

            bot.last_signal = signal
            bot.last_contract = candidate["contract"]
            bot.updated_at = time.time()

            execution_mode = bot.execution_mode
            strategy_type = bot.strategy_type
            config = self._execution_config(bot)

        if signal not in {"LONG", "SHORT"}:
            return


        entry_price = float(candidate["last"])

        if execution_mode == "LIVE":
            order = await asyncio.to_thread(
                execute_trade,
                candidate["contract"],
                "BUY" if signal == "LONG" else "SELL",
                entry_price,
                0,
                mode_override="LIVE",
                source="strategy_lab",
                bot_id=bot_id,
                amount_usd=config["amount_usd"],
                leverage=config["leverage"],
                tp_percent=config["tp_percent"],
                sl_percent=config["sl_percent"],
            )

            if order.get("error"):
                error_text = str(order["error"])

                if "LIVE_SLOT_BUSY" in error_text:
                    async with self._lock:
                        live_bot = self._bots[bot_id]
                        live_bot.last_error = (
                            "Canlı pozisyon slotu dolu; bot çalışmaya "
                            "ve piyasayı taramaya devam ediyor."
                        )
                        live_bot.last_signal = "WAIT"
                        live_bot.updated_at = time.time()
                    return

                if (
                    "COIN_NOT_AFFORDABLE" in error_text
                    or "Yeterli kullanılabilir bakiye yok" in error_text
                    or "izin verilen" in error_text
                    and (
                        "Marjin" in error_text
                        or "Notional" in error_text
                    )
                ):
                    async with self._lock:
                        live_bot = self._bots[bot_id]
                        self._remember_contract(
                            live_bot,
                            candidate["contract"],
                        )
                        live_bot.last_error = (
                            f"{candidate['contract']} mevcut bakiye/risk "
                            "limitine uygun değil; başka coin aranıyor. "
                            f"{error_text}"
                        )
                        live_bot.last_signal = "WAIT"
                        live_bot.updated_at = time.time()
                    return

                await self._set_error(bot_id, error_text)
                return

            entry_price = float(
                order.get("entry_price", entry_price)
            )

        async with self._lock:
            bot = self._bots[bot_id]
            if bot.status != "running" or bot.position is not None:
                return

            self._remember_contract(
                bot,
                candidate["contract"],
            )
            bot.position = PaperPosition(
                id=str(uuid.uuid4()),
                contract=candidate["contract"],
                side=signal,
                entry_price=entry_price,
                current_price=entry_price,
                quantity_usd=bot.amount_usd,
                leverage=bot.leverage,
                tp_percent=bot.tp_percent,
                sl_percent=bot.sl_percent,
                opened_at=time.time(),
            )
            bot.last_error = None
            bot.updated_at = time.time()

    async def _update_position(
        self,
        bot_id: str,
        current_price: float,
    ) -> None:
        async with self._lock:
            bot = self._bots[bot_id]
            position = bot.position

            if (
                position is None
                or position.entry_price <= 0
                or current_price <= 0
            ):
                return

            direction = 1.0 if position.side == "LONG" else -1.0
            raw_change = (
                (current_price - position.entry_price)
                / position.entry_price
                * 100.0
                * direction
            )
            roi_percent = raw_change * position.leverage
            pnl = position.quantity_usd * roi_percent / 100.0

            position.current_price = current_price
            position.price_change_percent = round(raw_change, 6)
            position.roi_percent = round(roi_percent, 6)
            position.unrealized_pnl = round(pnl, 6)
            bot.updated_at = time.time()

            reason: str | None = None
            held_seconds = max(0.0, time.time() - position.opened_at)
            estimated_fee_usdt = (
                position.quantity_usd
                * position.leverage
                * self.ESTIMATED_ROUND_TRIP_FEE_PERCENT
                / 100.0
            )
            estimated_net_pnl = pnl - estimated_fee_usdt

            tp_ready = (
                raw_change >= position.tp_percent
                and roi_percent >= self.MIN_TAKE_PROFIT_ROI_PERCENT
                and estimated_net_pnl >= self.MIN_NET_PROFIT_USDT
                and (
                    bot.execution_mode != "LIVE"
                    or held_seconds >= self.MIN_LIVE_HOLD_SECONDS
                )
            )

            if tp_ready:
                reason = "TAKE_PROFIT_NET_CONFIRMED"
            elif raw_change <= -position.sl_percent:
                reason = "STOP_LOSS"

            if reason is None:
                return

            execution_mode = bot.execution_mode
            config = self._execution_config(bot)
            contract = position.contract
            side = position.side
            price_for_close = position.current_price

        if execution_mode == "LIVE":
            result = await asyncio.to_thread(
                execute_trade,
                contract,
                "SELL" if side == "LONG" else "BUY",
                price_for_close,
                0,
                mode_override="LIVE",
                source="strategy_lab",
                bot_id=bot_id,
                amount_usd=config["amount_usd"],
                leverage=config["leverage"],
                tp_percent=config["tp_percent"],
                sl_percent=config["sl_percent"],
                close=True,
                close_reason=reason,
            )

            if result.get("error"):
                await self._set_error(bot_id, str(result["error"]))
                return

        async with self._lock:
            bot = self._bots[bot_id]
            if bot.position is not None:
                self._close_position_locked(
                    bot,
                    bot.position.current_price,
                    reason,
                )
                bot.last_error = None

    @staticmethod
    def _execution_config(
        bot: StrategyBotState,
    ) -> dict[str, Any]:
        return {
            "amount_usd": bot.amount_usd,
            "leverage": bot.leverage,
            "tp_percent": bot.tp_percent,
            "sl_percent": bot.sl_percent,
            "execution_mode": bot.execution_mode,
            "coin_cooldown_seconds": bot.coin_cooldown_seconds,
            "recent_coin_limit": bot.recent_coin_limit,
        }

    def _prune_recent_contracts(
        self,
        bot: StrategyBotState,
    ) -> None:
        now = time.time()
        cooldown = max(0, bot.coin_cooldown_seconds)
        bot.recent_contracts = [
            item
            for item in bot.recent_contracts
            if now - float(item.get("used_at") or 0) < cooldown
        ][-bot.recent_coin_limit:]

        while self._global_recent_contracts:
            contract, used_at = self._global_recent_contracts[0]
            if now - used_at < self.GLOBAL_COIN_COOLDOWN_SECONDS:
                break
            self._global_recent_contracts.popleft()

    def _remember_contract(
        self,
        bot: StrategyBotState,
        contract: str,
    ) -> None:
        normalized = str(contract).upper()
        now = time.time()
        self._prune_recent_contracts(bot)
        bot.recent_contracts = [
            item
            for item in bot.recent_contracts
            if str(item.get("contract") or "").upper() != normalized
        ]
        bot.recent_contracts.append(
            {
                "contract": normalized,
                "used_at": now,
            }
        )
        bot.recent_contracts = bot.recent_contracts[
            -bot.recent_coin_limit:
        ]
        self._global_recent_contracts.append((normalized, now))

    def _rotation_filtered_rows(
        self,
        bot: StrategyBotState,
        rows: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        self._prune_recent_contracts(bot)

        blocked_for_bot = {
            str(item.get("contract") or "").upper()
            for item in bot.recent_contracts
        }
        blocked_global = {
            contract.upper()
            for contract, _ in self._global_recent_contracts
        }

        fresh_rows = [
            row
            for row in rows
            if str(row.get("contract") or "").upper()
            not in blocked_for_bot
        ]

        if not fresh_rows:
            fresh_rows = list(rows)

        ranked: list[dict[str, Any]] = []
        for row in fresh_rows:
            enriched = dict(row)
            base_score = float(enriched.get("opportunity_score", 0))
            contract = str(enriched.get("contract") or "").upper()

            if contract in blocked_global:
                base_score -= 18.0

            if contract == str(bot.last_contract or "").upper():
                base_score -= 25.0

            enriched["_rotation_score"] = base_score
            ranked.append(enriched)

        return ranked

    def _select_candidate_from_snapshot(
        self,
        bot: StrategyBotState,
        tickers: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        rows = filter_safe_rows(
            [
                row
                for row in tickers
                if float(row.get("opportunity_score", 0))
                >= float(bot.min_score)
            ],
            symbol_keys=("contract", "symbol"),
        )

        allowed_symbols = self._allowed_symbols(bot)

        if bot.symbol_mode != "AUTO":
            wanted = normalize_contract(str(bot.symbol_mode))
            if not is_safe_coin(wanted):
                return None
            if allowed_symbols and wanted not in allowed_symbols:
                return None
            return next(
                (
                    row
                    for row in rows
                    if normalize_contract(str(row.get("contract") or "")) == wanted
                ),
                None,
            )

        # AUTO means "best coin inside this strategy's whitelist". It no
        # longer means scanning the entire exchange when concrete supported
        # symbols are declared on the strategy card.
        if allowed_symbols:
            rows = [
                row
                for row in rows
                if normalize_contract(str(row.get("contract") or ""))
                in allowed_symbols
            ]

        if not rows:
            return None

        # In LIVE mode a contract already held by another auto-live bot must
        # not be selected again. The strategy stays inside its whitelist and
        # automatically moves to the next eligible symbol.
        if bot.execution_mode == "LIVE":
            try:
                from app.services.auto_live_bot_executor import auto_live_bot_executor

                occupied_contracts = auto_live_bot_executor.active_contracts()
            except Exception:
                occupied_contracts = set()

            if occupied_contracts:
                rows = [
                    row
                    for row in rows
                    if normalize_contract(str(row.get("contract") or ""))
                    not in occupied_contracts
                ]

            if not rows:
                bot.last_error = (
                    "Bu stratejinin izin verilen coinlerinin tamamı başka "
                    "canlı botlar tarafından kullanılıyor; alternatif coin "
                    "boşalana kadar tarama sürüyor."
                )
                bot.last_signal = "WAIT"
                bot.updated_at = time.time()
                return None

        rows = self._rotation_filtered_rows(bot, rows)
        strategy_type = bot.strategy_type

        if strategy_type == "MARKET_MAKER":
            rows = [
                row
                for row in rows
                if abs(float(row.get("change_percentage", 0)))
                <= 3.5
            ]
            return min(
                rows,
                key=lambda row: abs(
                    float(row.get("change_percentage", 0))
                ),
                default=None,
            )

        if strategy_type == "GRID":
            rows = [
                row
                for row in rows
                if 0.5
                <= float(row.get("range_percent", 0))
                <= 8.0
            ]
            return min(
                rows,
                key=lambda row: abs(
                    float(row.get("change_percentage", 0))
                ),
                default=None,
            )

        if strategy_type in {"ETH_4H_TREND", "ETH_PULLBACK"}:
            preferred = [row for row in rows if str(row.get("contract", "")).upper() == "ETH_USDT"]
            return (preferred or rows)[0] if (preferred or rows) else None

        if strategy_type == "DUAL_THRUST":
            preferred_symbols = {"NEAR_USDT", "FET_USDT", "TAO_USDT", "LINK_USDT"}
            preferred = [row for row in rows if str(row.get("contract", "")).upper() in preferred_symbols]
            return max(preferred or rows, key=lambda row: float(row.get("range_percent", 0)), default=None)

        if strategy_type == "KELTNER":
            return min(rows, key=lambda row: abs(float(row.get("change_percentage", 0))), default=None)

        if strategy_type == "DCA":
            return max(
                rows,
                key=lambda row: abs(
                    float(row.get("change_percentage", 0))
                ),
                default=None,
            )

        return max(
            rows,
            key=lambda row: float(
                row.get("_rotation_score", row.get("opportunity_score", 0))
            ),
            default=None,
        )

    @staticmethod
    def _strategy_signal_from_snapshot(
        bot: dict[str, Any],
        ticker: dict[str, Any],
    ) -> str:
        change = float(ticker.get("change_percentage", 0))
        range_percent = float(ticker.get("range_percent", 0))
        base_signal = str(ticker.get("signal", "WAIT"))
        strategy_type = bot["strategy_type"]

        if strategy_type == "PINE_QFL":
            if change <= -0.5 and range_percent >= 1.0:
                return "LONG"
            if change >= 0.5 and range_percent >= 1.0:
                return "SHORT"
            return "WAIT"

        if strategy_type == "PINE_DCA_V2":
            if change <= -1.0:
                return "LONG"
            if change >= 1.0:
                return "SHORT"
            return "WAIT"

        if strategy_type == "PINE_TRAILING":
            if abs(change) < 0.8 or score < 45:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "PINE_MEAN_QUANTUM":
            if change <= -1.2:
                return "LONG"
            if change >= 1.2:
                return "SHORT"
            return "WAIT"

        if strategy_type == "PINE_DCA_LS":
            if change <= -0.9:
                return "LONG"
            if change >= 0.9:
                return "SHORT"
            return "WAIT"

        if strategy_type == "MOMENTUM":
            return base_signal if abs(change) >= 1.2 else "WAIT"

        if strategy_type == "BREAKOUT":
            if range_percent < 2.0:
                return "WAIT"
            if change >= 1.8:
                return "LONG"
            if change <= -1.8:
                return "SHORT"
            return "WAIT"

        if strategy_type == "DCA":
            if change >= 4.0:
                return "SHORT"
            if change <= -4.0:
                return "LONG"
            return "WAIT"

        if strategy_type == "GRID":
            if change <= -0.6:
                return "LONG"
            if change >= 0.6:
                return "SHORT"
            return "WAIT"

        if strategy_type == "MARKET_MAKER":
            if change < -0.15:
                return "LONG"
            if change > 0.15:
                return "SHORT"
            return "WAIT"

        score = float(ticker.get("opportunity_score", 0))
        funding = float(ticker.get("funding_rate", 0))

        if strategy_type == "SUPER_TREND":
            if abs(change) < 1.0 or range_percent < 1.5:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "PRIVATE_ALPHA":
            alpha = abs(change) * 8 + range_percent * 2 + min(score, 100) * 0.35
            if alpha < 38:
                return "WAIT"
            if change > 0.45 and funding < 0.003:
                return "LONG"
            if change < -0.45 and funding > -0.003:
                return "SHORT"
            return "WAIT"

        if strategy_type == "BAOPU":
            if range_percent < 3.0 or abs(change) < 2.2:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "DUAL_THRUST":
            threshold = max(1.1, range_percent * 0.18)
            if change >= threshold:
                return "LONG"
            if change <= -threshold:
                return "SHORT"
            return "WAIT"

        if strategy_type == "ICHIMOKU_SAR":
            if abs(change) < 1.3 or score < 52:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "IMPULSE_ENTRY":
            impulse = abs(change) * max(range_percent, 0.5)
            if impulse < 3.2 or score < 55:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "ETH_4H_TREND":
            if abs(change) < 1.0:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "ETH_PULLBACK":
            if -3.5 <= change <= -0.7:
                return "LONG"
            if 0.7 <= change <= 3.5:
                return "SHORT"
            return "WAIT"

        if strategy_type == "EMA_ATR":
            if range_percent < 1.2 or abs(change) < 0.9:
                return "WAIT"
            return "LONG" if change > 0 else "SHORT"

        if strategy_type == "KELTNER":
            if change <= -0.8 and range_percent <= 7.0:
                return "LONG"
            if change >= 0.8 and range_percent <= 7.0:
                return "SHORT"
            return "WAIT"

        return "WAIT"


bot_manager = StrategyLabBotManager()
