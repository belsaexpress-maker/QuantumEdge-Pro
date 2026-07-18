import { api } from "./api";

export type StrategyExecutionMode = "PAPER" | "LIVE";
export type StrategyBotStatus = "running" | "stopped";

export type StrategyPosition = {
  id?: string;
  contract: string;
  side: "LONG" | "SHORT";
  entry_price: number;
  current_price: number;
  unrealized_pnl: number;
  price_change_percent: number;
  roi_percent: number;
  leverage: number;
  quantity_usd?: number;
  tp_percent?: number;
  sl_percent?: number;
};

export type StrategyBot = {
  id: string;
  name: string;
  description: string;
  strategy_type: string;
  status: StrategyBotStatus;
  symbol_mode: string;
  amount_usd: number;
  leverage: number;
  tp_percent: number;
  sl_percent: number;
  scan_interval_seconds: number;
  min_score?: number;
  realized_pnl: number;
  trades_count: number;
  wins: number;
  losses: number;
  win_rate: number;
  realized_roi_percent: number;
  last_signal: string;
  last_contract?: string | null;
  last_error?: string | null;
  last_market_at?: number | null;
  execution_mode: StrategyExecutionMode;
  position?: StrategyPosition | null;
  score?: number;
  timeframe?: string;
  supported_symbols?: string[];
  source?: string;
};

export type StrategyBotConfig = {
  amount_usd: number;
  leverage: number;
  tp_percent: number;
  sl_percent: number;
  symbol_mode: string;
  scan_interval_seconds: number;
  execution_mode: StrategyExecutionMode;
  coin_cooldown_seconds: number;
  recent_coin_limit: number;
};

export type GateioTicker = {
  contract: string;
  last: number;
  mark_price: number;
  index_price: number;
  change_percentage: number;
  volume_usd: number;
  funding_rate: number;
  range_percent: number;
  opportunity_score: number;
  signal: "LONG" | "SHORT" | "WAIT";
};

export type GateioOrderBook = {
  contract: string;
  asks: number[][];
  bids: number[][];
  best_ask: number;
  best_bid: number;
  mid: number;
  spread_percent: number;
  book_imbalance: number;
};

export type PaperTrade = {
  id: string;
  bot_id: string;
  contract: string;
  side: string;
  entry_price: number;
  exit_price: number;
  pnl: number;
  pnl_percent: number;
  reason: string;
  closed_at: number;
};

async function requestJson<T>(
  path: string,
  method: "GET" | "POST" = "GET",
  data?: unknown,
): Promise<T> {
  const response = await api.request<T>({
    url: path,
    method,
    data,
    timeout: 45000,
  });

  return response.data;
}

export async function getStrategyBots(): Promise<StrategyBot[]> {
  const response = await requestJson<{ bots: StrategyBot[] }>(
    "/strategy-lab/bots",
  );
  return response.bots;
}

export async function getStrategyTrades(): Promise<PaperTrade[]> {
  const response = await requestJson<{ trades: PaperTrade[] }>(
    "/strategy-lab/trades?limit=50",
  );
  return response.trades;
}

export async function startStrategyBot(
  botId: string,
  config: StrategyBotConfig,
): Promise<{ bot: StrategyBot }> {
  return requestJson(
    `/strategy-lab/bots/${encodeURIComponent(botId)}/start`,
    "POST",
    {
      amount_usd: Math.max(1, Number(config.amount_usd)),
      leverage: Math.max(1, Math.min(20, Number(config.leverage))),
      tp_percent: Math.max(0.1, Number(config.tp_percent)),
      sl_percent: Math.max(0.1, Number(config.sl_percent)),
      symbol_mode: String(config.symbol_mode || "AUTO").toUpperCase(),
      scan_interval_seconds: Math.max(
        5,
        Number(config.scan_interval_seconds),
      ),
      execution_mode: config.execution_mode,
      coin_cooldown_seconds: Math.max(
        0,
        Number(config.coin_cooldown_seconds),
      ),
      recent_coin_limit: Math.max(
        1,
        Math.min(30, Number(config.recent_coin_limit)),
      ),
    },
  );
}

export async function stopStrategyBot(
  botId: string,
): Promise<{ bot: StrategyBot }> {
  return requestJson(
    `/strategy-lab/bots/${encodeURIComponent(botId)}/stop`,
    "POST",
  );
}

export async function restartStrategyBot(
  botId: string,
  config: StrategyBotConfig,
): Promise<{ bot: StrategyBot }> {
  await stopStrategyBot(botId);
  return startStrategyBot(botId, config);
}

export async function closeStrategyBotPosition(
  botId: string,
): Promise<{ bot: StrategyBot }> {
  return requestJson(
    `/strategy-lab/bots/${encodeURIComponent(botId)}/close-position`,
    "POST",
  );
}

export async function stopAllStrategyBots(): Promise<unknown> {
  return requestJson("/strategy-lab/bots/stop-all", "POST");
}

export async function getGateioTestnetTickers(
  limit = 60,
): Promise<{ updated_at: string; tickers: GateioTicker[] }> {
  return requestJson(
    `/strategy-lab/gateio/tickers?limit=${Math.max(1, limit)}`,
  );
}

export async function getGateioTestnetOrderBook(
  contract: string,
): Promise<{ order_book: GateioOrderBook }> {
  return requestJson(
    `/strategy-lab/gateio/order-book/${encodeURIComponent(
      contract,
    )}?limit=20`,
  );
}
