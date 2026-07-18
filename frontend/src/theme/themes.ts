export type ThemeId = "quantum-dark" | "neon-ai" | "minimal-premium";

export const THEME_STORAGE_KEY = "quantumedge-theme";

export const themes: Array<{ id: ThemeId; name: string; description: string }> = [
  { id: "quantum-dark", name: "Quantum Dark Pro", description: "Kurumsal koyu ve altın vurgu" },
  { id: "neon-ai", name: "Neon AI Terminal", description: "Mor-mavi yapay zekâ terminali" },
  { id: "minimal-premium", name: "Minimal Premium", description: "Açık, ferah ve sade" },
];
