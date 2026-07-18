import { api } from "./api";

export async function getBotsPerformance() {
  const response = await api.get("/bots-performance/today");
  return response.data;
}
