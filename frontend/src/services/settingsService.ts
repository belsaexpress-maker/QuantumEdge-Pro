export type ThemeMode = "quantum" | "midnight" | "black";
export type AccentColor = "cyan" | "blue" | "violet" | "gold" | "green";
export type DashboardDensity = "comfortable" | "compact";
export type TradingMode = "PAPER" | "TESTNET" | "LIVE";

export type QuantumSettings = {
  appearance: {
    theme: ThemeMode;
    accent: AccentColor;
    animations: boolean;
    glowEffects: boolean;
    dashboardDensity: DashboardDensity;
  };
  bots: {
    defaultAmountUsd: number;
    defaultLeverage: number;
    defaultTpPercent: number;
    defaultSlPercent: number;
    maxOpenBots: number;
    maxOpenPositions: number;
    dailyProfitTargetUsd: number;
    dailyLossLimitUsd: number;
    autoCoinSelect: boolean;
    autoReentry: boolean;
  };
  trading: {
    mode: TradingMode;
    exchange: "GATEIO" | "BINANCE";
    futuresEnabled: boolean;
    hedgeMode: boolean;
    confirmLiveOrders: boolean;
  };
  notifications: {
    tradeOpened: boolean;
    tradeClosed: boolean;
    takeProfit: boolean;
    stopLoss: boolean;
    botError: boolean;
    browserNotifications: boolean;
  };
  security: {
    autoLogoutMinutes: number;
    requirePasswordForLive: boolean;
    hideBalances: boolean;
  };
};

const STORAGE_KEY = "quantumedge_settings_v1";

export const DEFAULT_SETTINGS: QuantumSettings = {
  appearance: {
    theme: "quantum",
    accent: "cyan",
    animations: true,
    glowEffects: true,
    dashboardDensity: "comfortable",
  },
  bots: {
    defaultAmountUsd: 30,
    defaultLeverage: 5,
    defaultTpPercent: 1.2,
    defaultSlPercent: 3,
    maxOpenBots: 5,
    maxOpenPositions: 2,
    dailyProfitTargetUsd: 10,
    dailyLossLimitUsd: 3,
    autoCoinSelect: true,
    autoReentry: true,
  },
  trading: {
    mode: "PAPER",
    exchange: "GATEIO",
    futuresEnabled: true,
    hedgeMode: false,
    confirmLiveOrders: true,
  },
  notifications: {
    tradeOpened: true,
    tradeClosed: true,
    takeProfit: true,
    stopLoss: true,
    botError: true,
    browserNotifications: false,
  },
  security: {
    autoLogoutMinutes: 1440,
    requirePasswordForLive: true,
    hideBalances: false,
  },
};

function deepMergeSettings(
  source: QuantumSettings,
  partial: Partial<QuantumSettings>,
): QuantumSettings {
  return {
    appearance: {
      ...source.appearance,
      ...(partial.appearance || {}),
    },
    bots: {
      ...source.bots,
      ...(partial.bots || {}),
    },
    trading: {
      ...source.trading,
      ...(partial.trading || {}),
    },
    notifications: {
      ...source.notifications,
      ...(partial.notifications || {}),
    },
    security: {
      ...source.security,
      ...(partial.security || {}),
    },
  };
}

export function loadSettings(): QuantumSettings {
  const raw = localStorage.getItem(STORAGE_KEY);

  if (!raw) {
    applySettings(DEFAULT_SETTINGS);
    return DEFAULT_SETTINGS;
  }

  try {
    const parsed = JSON.parse(raw) as Partial<QuantumSettings>;
    const merged = deepMergeSettings(DEFAULT_SETTINGS, parsed);
    applySettings(merged);
    return merged;
  } catch {
    applySettings(DEFAULT_SETTINGS);
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(settings: QuantumSettings): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
  applySettings(settings);
  window.dispatchEvent(
    new CustomEvent("quantumedge-settings-updated", {
      detail: settings,
    }),
  );
}

export function resetSettings(): QuantumSettings {
  localStorage.removeItem(STORAGE_KEY);
  applySettings(DEFAULT_SETTINGS);
  return DEFAULT_SETTINGS;
}

export function applySettings(settings: QuantumSettings): void {
  const root = document.documentElement;

  root.dataset.quantumTheme = settings.appearance.theme;
  root.dataset.quantumAccent = settings.appearance.accent;
  root.dataset.quantumDensity = settings.appearance.dashboardDensity;
  root.dataset.quantumAnimations = settings.appearance.animations
    ? "on"
    : "off";
  root.dataset.quantumGlow = settings.appearance.glowEffects ? "on" : "off";
  root.dataset.quantumHideBalances = settings.security.hideBalances
    ? "on"
    : "off";
}

export function exportSettings(settings: QuantumSettings): void {
  const blob = new Blob([JSON.stringify(settings, null, 2)], {
    type: "application/json",
  });

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "quantumedge-settings.json";
  anchor.click();
  URL.revokeObjectURL(url);
}
