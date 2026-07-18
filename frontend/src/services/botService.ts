import { api } from "./api";
import type { BotsResponse, StartBotPayload } from "../types/bots";

export async function getBots(): Promise<BotsResponse> {
  const response = await api.get("/bots/");
  return response.data;
}

export async function startBot(payload: StartBotPayload) {
  const response = await api.post("/bots/start", payload);
  return response.data;
}

export async function stopBot(botInstanceId: number) {
  const response = await api.post(`/bots/stop/${botInstanceId}`);
  return response.data;
}

export async function runBotCycle() {
  const response = await api.post("/bots/cycle");
  return response.data;
}
export async function getAutoLiveStatus() {
  const response = await api.get("/auto-live/status");
  return response.data;
}
export async function syncAutoLive() {
  const response = await api.post("/auto-live/sync");
  return response.data;
}

export async function updateBotSettings(
  botInstanceId: number,
  payload: {
    amount_usd?: number;
    tp_percent?: number;
    sl_percent?: number;
    leverage?: number;
    auto_reentry?: boolean;
  }
) {
  const response = await api.patch(`/bots/settings/${botInstanceId}`, payload);
  return response.data;
}

export async function getBotExchangeStatus() {
  const response = await api.get("/bots/exchange-status");
  return response.data;
}
