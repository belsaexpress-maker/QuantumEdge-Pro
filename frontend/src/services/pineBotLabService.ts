import { api } from './api';
import type { StrategyBot } from './strategyLabService';

export type PineCandle = { time:number; open:number; high:number; low:number; close:number; volume:number };
export type PineLine = { name:string; price:number; kind:'entry'|'tp'|'sl'|'so'|'base'|'trail' };
export type PineChartResponse = { bot_id:string; contract:string; interval:string; side:'LONG'|'SHORT'; source:string; current_price:number; entry_price:number; tp_price:number; sl_price:number; candles:PineCandle[]; lines:PineLine[] };

export async function getPineBots(): Promise<StrategyBot[]> {
  const response = await api.get<{bots:StrategyBot[]}>('/pine-bot-lab/bots');
  return response.data.bots;
}

export async function getPineChart(botId:string, contract:string, interval='15m'): Promise<PineChartResponse> {
  const response = await api.get<PineChartResponse>(`/pine-bot-lab/chart/${encodeURIComponent(botId)}/${encodeURIComponent(contract)}?interval=${encodeURIComponent(interval)}&limit=180`);
  return response.data;
}
