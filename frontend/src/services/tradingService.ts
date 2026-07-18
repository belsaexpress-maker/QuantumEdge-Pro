import { api } from "./api";
import type {
  TradePayload,
  TradeResponse,
} from "../types/tradingConsole";

export type GateLiveConfig = {
  status: string;
  configured: boolean;
  api_key_present: boolean;
  api_secret_present: boolean;
  settle: string;
  base_url: string;
  live_trading_enabled: boolean;
  read_only_stage: boolean;
};

export type GateLiveAccount = {
  currency?: string;
  total?: string | number;
  available?: string | number;
  position_margin?: string | number;
  order_margin?: string | number;
  unrealised_pnl?: string | number;
  bonus?: string | number;
  point?: string | number;
  [key: string]: unknown;
};

export type GateLivePosition = {
  contract?: string;
  size?: string | number;
  leverage?: string | number;
  entry_price?: string | number;
  mark_price?: string | number;
  liquidation_price?: string | number;
  unrealised_pnl?: string | number;
  realised_pnl?: string | number;
  mode?: string;
  [key: string]: unknown;
};

export type GateLiveOrder = {
  id?: string | number;
  contract?: string;
  size?: string | number;
  price?: string | number;
  left?: string | number;
  status?: string;
  text?: string;
  create_time?: string | number;
  [key: string]: unknown;
};

export type GateLiveSnapshot = {
  status: string;
  mode: "LIVE_READ_ONLY";
  exchange: "GATE_IO";
  settle: string;
  orders_enabled: false;
  live_trading_enabled: boolean;
  account: GateLiveAccount;
  positions: GateLivePosition[];
  all_positions_count: number;
  open_orders: GateLiveOrder[];
  updated_at: number;
};

export async function executeTrade(
  payload: TradePayload,
): Promise<TradeResponse> {
  const response = await api.post("/trading/execute", payload);
  return response.data;
}

export async function getGateLiveConfig(): Promise<GateLiveConfig> {
  const response = await api.get<GateLiveConfig>(
    "/trading/live-read/config",
  );
  return response.data;
}

export async function testGateLiveReadConnection() {
  const response = await api.get(
    "/trading/live-read/test",
  );
  return response.data;
}

export async function getGateLiveSnapshot(): Promise<GateLiveSnapshot> {
  const response = await api.get<GateLiveSnapshot>(
    "/trading/live-read/snapshot",
  );
  return response.data;
}


export type RiskConfig = {
  max_margin_per_trade_usd: number;
  max_notional_usd: number;
  max_leverage: number;
  max_open_positions: number;
  daily_loss_limit_usd: number;
  max_consecutive_losses: number;
  cooldown_seconds: number;
  max_spread_percent: number;
  max_slippage_percent: number;
  require_stop_loss: boolean;
};

export type RiskStatus = {
  status: string;
  config: RiskConfig;
  runtime: {
    trading_day: string;
    daily_realized_pnl: number;
    consecutive_losses: number;
    last_trade_at: string | null;
    emergency_stop: boolean;
    emergency_reason: string | null;
    emergency_at: string | null;
  };
  open_positions: number;
  max_open_positions: number;
  daily_loss_used_usd: number;
  daily_loss_remaining_usd: number;
  live_execution_ready: false;
  reason: string;
};

export type RiskPreflightResult = {
  decision: "REJECT" | "PASS_SIMULATION";
  approved_for_live_execution: false;
  simulation_only: true;
  blockers: string[];
  warnings: string[];
  margin_usd: number;
  leverage: number;
  notional_usd: number;
  spread_percent: number | null;
  slippage_percent: number | null;
};

export async function getRiskStatus(): Promise<RiskStatus> {
  const response = await api.get<RiskStatus>("/trading/risk/status");
  return response.data;
}

export async function getRiskConfig(): Promise<RiskConfig> {
  const response = await api.get<{ config: RiskConfig }>(
    "/trading/risk/config",
  );
  return response.data.config;
}

export async function updateRiskConfig(
  payload: RiskConfig,
): Promise<RiskConfig> {
  const response = await api.put<{ config: RiskConfig }>(
    "/trading/risk/config",
    payload,
  );
  return response.data.config;
}

export async function runRiskPreflight(payload: {
  symbol: string;
  side: "BUY" | "SELL" | "LONG" | "SHORT";
  margin_usd: number;
  leverage: number;
  stop_loss_percent?: number;
  take_profit_percent?: number;
  requested_price?: number;
  mark_price?: number;
  best_bid?: number;
  best_ask?: number;
}): Promise<RiskPreflightResult> {
  const response = await api.post<RiskPreflightResult>(
    "/trading/risk/preflight",
    payload,
  );
  return response.data;
}

export async function activateEmergencyStop(reason: string) {
  const response = await api.post(
    `/trading/risk/emergency-stop?reason=${encodeURIComponent(reason)}`,
  );
  return response.data;
}

export async function resetEmergencyStop(confirmation: string) {
  const response = await api.post(
    "/trading/risk/reset-emergency-stop",
    { confirmation },
  );
  return response.data;
}


export type ManualLiveOrderInput = {
  contract: string;
  side: "BUY" | "SELL" | "LONG" | "SHORT";
  contracts: number;
  expected_leverage: number;
  stop_loss_percent: number;
  take_profit_percent: number;
  max_slippage_percent: number;
};

export async function getLiveOrderCapabilities() {
  const response = await api.get("/trading/live-order/capabilities");
  return response.data;
}

export async function previewManualLiveOrder(
  payload: ManualLiveOrderInput,
) {
  const response = await api.post(
    "/trading/live-order/preview",
    payload,
  );
  return response.data;
}

export async function armManualLiveOrder(
  payload: ManualLiveOrderInput & { acknowledgement: string },
) {
  const response = await api.post(
    "/trading/live-order/arm",
    payload,
  );
  return response.data;
}

export async function executeManualLiveOrder(payload: {
  arm_token: string;
  confirmation_code: string;
  final_confirmation: string;
}) {
  const response = await api.post(
    "/trading/live-order/execute",
    payload,
  );
  return response.data;
}


export async function getLiveCoreReadiness() {
  const response = await api.get("/trading/live-core/readiness");
  return response.data;
}

export async function syncLiveCore() {
  const response = await api.get("/trading/live-core/sync");
  return response.data;
}

export async function getLiveAudit(limit = 100) {
  const response = await api.get(
    `/trading/live-core/audit?limit=${limit}`,
  );
  return response.data;
}

export async function previewLiveClose(payload: {
  contract: string;
  max_slippage_percent: number;
}) {
  const response = await api.post(
    "/trading/live-core/close/preview",
    payload,
  );
  return response.data;
}

export async function armLiveClose(payload: {
  contract: string;
  max_slippage_percent: number;
  acknowledgement: string;
}) {
  const response = await api.post(
    "/trading/live-core/close/arm",
    payload,
  );
  return response.data;
}

export async function executeLiveClose(payload: {
  arm_token: string;
  confirmation_code: string;
  final_confirmation: string;
}) {
  const response = await api.post(
    "/trading/live-core/close/execute",
    payload,
  );
  return response.data;
}

export async function createLiveProtection(payload: {
  contract: string;
  take_profit_percent: number;
  stop_loss_percent: number;
}) {
  const response = await api.post(
    "/trading/live-core/protection",
    payload,
  );
  return response.data;
}

export async function cancelLiveOrders(payload: {
  contract?: string | null;
  confirmation: string;
}) {
  const response = await api.post(
    "/trading/live-core/cancel-orders",
    payload,
  );
  return response.data;
}

export async function emergencyFlattenLive(payload: {
  confirmation: string;
  max_slippage_percent: number;
}) {
  const response = await api.post(
    "/trading/live-core/emergency-flatten",
    payload,
  );
  return response.data;
}
