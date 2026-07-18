import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bell,
  Bot,
  CheckCircle2,
  Database,
  Download,
  Gauge,
  KeyRound,
  MonitorCog,
  RefreshCcw,
  RotateCcw,
  Save,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  WalletCards,
  Wifi,
} from "lucide-react";

import { api } from "../services/api";
import {
  exportSettings,
  loadSettings,
  resetSettings,
  saveSettings,
  type QuantumSettings,
} from "../services/settingsService";

import "../styles/settings.css";

type TabId =
  | "appearance"
  | "bots"
  | "trading"
  | "notifications"
  | "security"
  | "system";

type HealthItem = {
  id: string;
  label: string;
  detail: string;
  status: "online" | "warning" | "offline" | "checking";
  latencyMs?: number;
};

const TABS: Array<{
  id: TabId;
  label: string;
  icon: React.ReactNode;
}> = [
  { id: "appearance", label: "Görünüm", icon: <MonitorCog size={18} /> },
  { id: "bots", label: "Bot Ayarları", icon: <Bot size={18} /> },
  { id: "trading", label: "Trading", icon: <WalletCards size={18} /> },
  { id: "notifications", label: "Bildirimler", icon: <Bell size={18} /> },
  { id: "security", label: "Güvenlik", icon: <ShieldCheck size={18} /> },
  { id: "system", label: "Sistem", icon: <Server size={18} /> },
];

export default function SettingsPage() {
  const [activeTab, setActiveTab] = useState<TabId>("appearance");
  const [settings, setSettings] = useState<QuantumSettings>(() =>
    loadSettings(),
  );
  const [saved, setSaved] = useState(false);
  const [health, setHealth] = useState<HealthItem[]>([]);
  const [checkingHealth, setCheckingHealth] = useState(false);

  useEffect(() => {
    if (activeTab === "system" && health.length === 0) {
      void checkSystemHealth();
    }
  }, [activeTab]);

  const riskSummary = useMemo(() => {
    const riskPerPosition =
      settings.bots.defaultAmountUsd *
      (settings.bots.defaultSlPercent / 100) *
      settings.bots.defaultLeverage;

    const maxConcurrentRisk =
      riskPerPosition * settings.bots.maxOpenPositions;

    return {
      riskPerPosition,
      maxConcurrentRisk,
    };
  }, [settings.bots]);

  function updateSection<K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) {
    setSaved(false);
    setSettings((current) => ({
      ...current,
      [section]: {
        ...current[section],
        ...patch,
      },
    }));
  }

  function handleSave() {
    saveSettings(settings);
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2400);
  }

  function handleReset() {
    const restored = resetSettings();
    setSettings(restored);
    setSaved(true);
    window.setTimeout(() => setSaved(false), 2400);
  }

  async function requestBrowserNotifications() {
    if (!("Notification" in window)) {
      alert("Bu tarayıcı bildirimleri desteklemiyor.");
      return;
    }

    const result = await Notification.requestPermission();

    updateSection("notifications", {
      browserNotifications: result === "granted",
    });
  }

  async function checkSystemHealth() {
    setCheckingHealth(true);

    const targets = [
      {
        id: "backend",
        label: "Backend API",
        detail: "FastAPI ana servis",
        path: "/",
      },
      {
        id: "market",
        label: "Market Data",
        detail: "Canlı piyasa verisi",
        path: "/market/overview",
      },
      {
        id: "bots",
        label: "Bot Engine",
        detail: "Bot şablonları ve çalışan botlar",
        path: "/bots/",
      },
      {
        id: "strategy",
        label: "Strategy Lab",
        detail: "Strateji motoru",
        path: "/strategy-lab/health",
      },
    ];

    setHealth(
      targets.map((target) => ({
        ...target,
        status: "checking",
      })),
    );

    const results = await Promise.all(
      targets.map(async (target): Promise<HealthItem> => {
        const startedAt = performance.now();

        try {
          await api.get(target.path);

          return {
            id: target.id,
            label: target.label,
            detail: target.detail,
            status: "online",
            latencyMs: Math.round(performance.now() - startedAt),
          };
        } catch (error: any) {
          const statusCode = error?.response?.status;

          return {
            id: target.id,
            label: target.label,
            detail:
              statusCode === 401
                ? `${target.detail} · giriş gerekli`
                : target.detail,
            status: statusCode === 401 ? "warning" : "offline",
            latencyMs: Math.round(performance.now() - startedAt),
          };
        }
      }),
    );

    setHealth(results);
    setCheckingHealth(false);
  }

  return (
    <div className="settings-pro-page">
      <header className="settings-pro-header">
        <div>
          <span className="settings-pro-eyebrow">
            <SlidersHorizontal size={15} />
            QUANTUMEDGE CONTROL CENTER
          </span>
          <h2>Settings Pro</h2>
          <p>
            Görünüm, bot varsayılanları, trading güvenliği ve sistem durumunu
            tek merkezden yönet.
          </p>
        </div>

        <div className="settings-pro-actions">
          <button
            type="button"
            className="settings-secondary-button"
            onClick={() => exportSettings(settings)}
          >
            <Download size={17} />
            Dışa Aktar
          </button>

          <button
            type="button"
            className="settings-secondary-button"
            onClick={handleReset}
          >
            <RotateCcw size={17} />
            Varsayılan
          </button>

          <button
            type="button"
            className="settings-save-button"
            onClick={handleSave}
          >
            {saved ? <CheckCircle2 size={18} /> : <Save size={18} />}
            {saved ? "Kaydedildi" : "Ayarları Kaydet"}
          </button>
        </div>
      </header>

      <div className="settings-pro-layout">
        <aside className="settings-pro-tabs">
          {TABS.map((tab) => (
            <button
              type="button"
              key={tab.id}
              className={`settings-tab-button ${
                activeTab === tab.id ? "is-active" : ""
              }`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.icon}
              <span>{tab.label}</span>
            </button>
          ))}
        </aside>

        <main className="settings-pro-content">
          {activeTab === "appearance" && (
            <AppearanceSettings
              settings={settings}
              update={updateSection}
            />
          )}

          {activeTab === "bots" && (
            <BotSettings
              settings={settings}
              update={updateSection}
              riskSummary={riskSummary}
            />
          )}

          {activeTab === "trading" && (
            <TradingSettings
              settings={settings}
              update={updateSection}
            />
          )}

          {activeTab === "notifications" && (
            <NotificationSettings
              settings={settings}
              update={updateSection}
              requestBrowserNotifications={requestBrowserNotifications}
            />
          )}

          {activeTab === "security" && (
            <SecuritySettings
              settings={settings}
              update={updateSection}
            />
          )}

          {activeTab === "system" && (
            <SystemSettings
              health={health}
              checking={checkingHealth}
              refresh={checkSystemHealth}
            />
          )}
        </main>
      </div>
    </div>
  );
}

function AppearanceSettings({
  settings,
  update,
}: {
  settings: QuantumSettings;
  update: <K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) => void;
}) {
  return (
    <SettingsSection
      icon={<MonitorCog size={21} />}
      title="Görünüm ve Animasyon"
      description="QuantumEdge arayüzünü cihazına ve kullanım tarzına göre ayarla."
    >
      <div className="settings-option-grid">
        <SelectCard
          title="Tema"
          description="Ana arka plan ve panel yoğunluğu."
          value={settings.appearance.theme}
          onChange={(value) =>
            update("appearance", {
              theme: value as QuantumSettings["appearance"]["theme"],
            })
          }
          options={[
            { value: "quantum", label: "Quantum" },
            { value: "midnight", label: "Midnight" },
            { value: "black", label: "OLED Black" },
          ]}
        />

        <SelectCard
          title="Vurgu Rengi"
          description="Buton, aktif menü ve neon ışık rengi."
          value={settings.appearance.accent}
          onChange={(value) =>
            update("appearance", {
              accent: value as QuantumSettings["appearance"]["accent"],
            })
          }
          options={[
            { value: "cyan", label: "Cyan" },
            { value: "blue", label: "Blue" },
            { value: "violet", label: "Violet" },
            { value: "gold", label: "Gold" },
            { value: "green", label: "Green" },
          ]}
        />

        <SelectCard
          title="Dashboard Yoğunluğu"
          description="Kartlar arasındaki boşluk ve panel yüksekliği."
          value={settings.appearance.dashboardDensity}
          onChange={(value) =>
            update("appearance", {
              dashboardDensity:
                value as QuantumSettings["appearance"]["dashboardDensity"],
            })
          }
          options={[
            { value: "comfortable", label: "Rahat" },
            { value: "compact", label: "Kompakt" },
          ]}
        />

        <ToggleCard
          title="Kart Animasyonları"
          description="Hover, sayfa geçişi ve mikro animasyonları kullan."
          checked={settings.appearance.animations}
          onChange={(checked) =>
            update("appearance", { animations: checked })
          }
        />

        <ToggleCard
          title="Glow Efektleri"
          description="Neon gölgeler ve ışık efektlerini etkinleştir."
          checked={settings.appearance.glowEffects}
          onChange={(checked) =>
            update("appearance", { glowEffects: checked })
          }
        />
      </div>
    </SettingsSection>
  );
}

function BotSettings({
  settings,
  update,
  riskSummary,
}: {
  settings: QuantumSettings;
  update: <K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) => void;
  riskSummary: {
    riskPerPosition: number;
    maxConcurrentRisk: number;
  };
}) {
  return (
    <SettingsSection
      icon={<Bot size={21} />}
      title="Bot Varsayılanları"
      description="Yeni bot başlatırken otomatik kullanılacak temel değerler."
    >
      <div className="settings-number-grid">
        <NumberCard
          label="İşlem Tutarı"
          suffix="USD"
          value={settings.bots.defaultAmountUsd}
          min={1}
          onChange={(value) =>
            update("bots", { defaultAmountUsd: value })
          }
        />

        <NumberCard
          label="Kaldıraç"
          suffix="x"
          value={settings.bots.defaultLeverage}
          min={1}
          max={20}
          onChange={(value) =>
            update("bots", { defaultLeverage: value })
          }
        />

        <NumberCard
          label="TP"
          suffix="%"
          value={settings.bots.defaultTpPercent}
          min={0.1}
          step={0.1}
          onChange={(value) =>
            update("bots", { defaultTpPercent: value })
          }
        />

        <NumberCard
          label="SL"
          suffix="%"
          value={settings.bots.defaultSlPercent}
          min={0.1}
          step={0.1}
          onChange={(value) =>
            update("bots", { defaultSlPercent: value })
          }
        />

        <NumberCard
          label="Maksimum Bot"
          value={settings.bots.maxOpenBots}
          min={1}
          max={20}
          onChange={(value) =>
            update("bots", { maxOpenBots: value })
          }
        />

        <NumberCard
          label="Açık Pozisyon"
          value={settings.bots.maxOpenPositions}
          min={1}
          max={10}
          onChange={(value) =>
            update("bots", { maxOpenPositions: value })
          }
        />

        <NumberCard
          label="Günlük Kâr Hedefi"
          suffix="USD"
          value={settings.bots.dailyProfitTargetUsd}
          min={0}
          onChange={(value) =>
            update("bots", { dailyProfitTargetUsd: value })
          }
        />

        <NumberCard
          label="Günlük Zarar Limiti"
          suffix="USD"
          value={settings.bots.dailyLossLimitUsd}
          min={0}
          onChange={(value) =>
            update("bots", { dailyLossLimitUsd: value })
          }
        />
      </div>

      <div className="settings-option-grid settings-spacing-top">
        <ToggleCard
          title="Otomatik Coin Seçimi"
          description="Hacim ve fırsat skoruna göre uygun coini seç."
          checked={settings.bots.autoCoinSelect}
          onChange={(checked) =>
            update("bots", { autoCoinSelect: checked })
          }
        />

        <ToggleCard
          title="Otomatik Yeniden Giriş"
          description="TP/SL sonrası yeni fırsat aramaya devam et."
          checked={settings.bots.autoReentry}
          onChange={(checked) =>
            update("bots", { autoReentry: checked })
          }
        />
      </div>

      <div className="settings-risk-card">
        <Gauge size={22} />
        <div>
          <span>TAHMİNİ RİSK ÖZETİ</span>
          <strong>
            Pozisyon başına yaklaşık ${riskSummary.riskPerPosition.toFixed(2)}
          </strong>
          <small>
            Maksimum eş zamanlı risk yaklaşık $
            {riskSummary.maxConcurrentRisk.toFixed(2)}
          </small>
        </div>
      </div>
    </SettingsSection>
  );
}

function TradingSettings({
  settings,
  update,
}: {
  settings: QuantumSettings;
  update: <K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) => void;
}) {
  return (
    <SettingsSection
      icon={<WalletCards size={21} />}
      title="Trading Modu"
      description="Borsa, işlem ortamı ve pozisyon davranışını kontrol et."
    >
      <div className="settings-option-grid">
        <SelectCard
          title="Çalışma Modu"
          description="Canlı moda geçiş varsayılan olarak engellenir."
          value={settings.trading.mode}
          onChange={(value) =>
            update("trading", {
              mode: value as QuantumSettings["trading"]["mode"],
            })
          }
          options={[
            { value: "PAPER", label: "Paper" },
            { value: "TESTNET", label: "Testnet" },
            { value: "LIVE", label: "Live" },
          ]}
        />

        <SelectCard
          title="Varsayılan Borsa"
          description="Piyasa verisi ve emir motorunda kullanılacak borsa."
          value={settings.trading.exchange}
          onChange={(value) =>
            update("trading", {
              exchange: value as QuantumSettings["trading"]["exchange"],
            })
          }
          options={[
            { value: "GATEIO", label: "Gate.io" },
            { value: "BINANCE", label: "Binance" },
          ]}
        />

        <ToggleCard
          title="Futures İşlemler"
          description="Kaldıraçlı işlem seçeneklerini göster."
          checked={settings.trading.futuresEnabled}
          onChange={(checked) =>
            update("trading", { futuresEnabled: checked })
          }
        />

        <ToggleCard
          title="Hedge Mode"
          description="Aynı kontratta LONG ve SHORT pozisyonu birlikte tut."
          checked={settings.trading.hedgeMode}
          onChange={(checked) =>
            update("trading", { hedgeMode: checked })
          }
        />

        <ToggleCard
          title="Canlı Emir Onayı"
          description="Her gerçek emirden önce ek onay iste."
          checked={settings.trading.confirmLiveOrders}
          onChange={(checked) =>
            update("trading", { confirmLiveOrders: checked })
          }
        />
      </div>

      {settings.trading.mode === "LIVE" && (
        <div className="settings-live-warning">
          <ShieldCheck size={21} />
          <div>
            <strong>Canlı mod seçildi</strong>
            <p>
              Bu ayar yalnızca arayüz tercihini değiştirir. Backend’de gerçek
              emir izni ayrıca açılmadan emir gönderilmez.
            </p>
          </div>
        </div>
      )}

      <div className="settings-api-safety">
        <KeyRound size={21} />
        <div>
          <strong>API anahtarları bu sayfada saklanmıyor</strong>
          <p>
            Güvenlik nedeniyle API Key ve Secret değerleri localStorage içine
            yazılmaz. Bunlar daha sonra backend’de şifrelenmiş kasa sistemiyle
            yönetilecek.
          </p>
        </div>
      </div>
    </SettingsSection>
  );
}

function NotificationSettings({
  settings,
  update,
  requestBrowserNotifications,
}: {
  settings: QuantumSettings;
  update: <K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) => void;
  requestBrowserNotifications: () => Promise<void>;
}) {
  return (
    <SettingsSection
      icon={<Bell size={21} />}
      title="Bildirim Tercihleri"
      description="Önemli bot olaylarının hangi durumlarda gösterileceğini seç."
    >
      <div className="settings-option-grid">
        <ToggleCard
          title="İşlem Açıldı"
          description="Yeni pozisyon açıldığında bildirim göster."
          checked={settings.notifications.tradeOpened}
          onChange={(checked) =>
            update("notifications", { tradeOpened: checked })
          }
        />

        <ToggleCard
          title="İşlem Kapandı"
          description="Pozisyon kapandığında bildirim göster."
          checked={settings.notifications.tradeClosed}
          onChange={(checked) =>
            update("notifications", { tradeClosed: checked })
          }
        />

        <ToggleCard
          title="Take Profit"
          description="TP gerçekleştiğinde bildirim göster."
          checked={settings.notifications.takeProfit}
          onChange={(checked) =>
            update("notifications", { takeProfit: checked })
          }
        />

        <ToggleCard
          title="Stop Loss"
          description="SL gerçekleştiğinde bildirim göster."
          checked={settings.notifications.stopLoss}
          onChange={(checked) =>
            update("notifications", { stopLoss: checked })
          }
        />

        <ToggleCard
          title="Bot Hatası"
          description="Bot döngüsü hata verdiğinde uyar."
          checked={settings.notifications.botError}
          onChange={(checked) =>
            update("notifications", { botError: checked })
          }
        />
      </div>

      <button
        type="button"
        className="settings-browser-notification"
        onClick={() => void requestBrowserNotifications()}
      >
        <Bell size={18} />
        Tarayıcı Bildirim İzni İste
      </button>
    </SettingsSection>
  );
}

function SecuritySettings({
  settings,
  update,
}: {
  settings: QuantumSettings;
  update: <K extends keyof QuantumSettings>(
    section: K,
    patch: Partial<QuantumSettings[K]>,
  ) => void;
}) {
  return (
    <SettingsSection
      icon={<ShieldCheck size={21} />}
      title="Güvenlik Tercihleri"
      description="Oturum ve hassas bilgi görünürlüğünü kontrol et."
    >
      <div className="settings-option-grid">
        <SelectCard
          title="Otomatik Çıkış"
          description="Belirlenen süre sonunda yeniden giriş iste."
          value={String(settings.security.autoLogoutMinutes)}
          onChange={(value) =>
            update("security", {
              autoLogoutMinutes: Number(value),
            })
          }
          options={[
            { value: "30", label: "30 dakika" },
            { value: "60", label: "1 saat" },
            { value: "240", label: "4 saat" },
            { value: "1440", label: "24 saat" },
          ]}
        />

        <ToggleCard
          title="Canlı İşlem Şifre Onayı"
          description="Live moda geçerken yeniden şifre doğrulaması iste."
          checked={settings.security.requirePasswordForLive}
          onChange={(checked) =>
            update("security", { requirePasswordForLive: checked })
          }
        />

        <ToggleCard
          title="Bakiyeleri Gizle"
          description="Ekran paylaşımında para değerlerini bulanıklaştır."
          checked={settings.security.hideBalances}
          onChange={(checked) =>
            update("security", { hideBalances: checked })
          }
        />
      </div>
    </SettingsSection>
  );
}

function SystemSettings({
  health,
  checking,
  refresh,
}: {
  health: HealthItem[];
  checking: boolean;
  refresh: () => Promise<void>;
}) {
  return (
    <SettingsSection
      icon={<Server size={21} />}
      title="Sistem Sağlığı"
      description="QuantumEdge servislerinin erişilebilirlik ve gecikme durumu."
      action={
        <button
          type="button"
          className="settings-health-refresh"
          onClick={() => void refresh()}
          disabled={checking}
        >
          <RefreshCcw size={17} className={checking ? "is-spinning" : ""} />
          Yenile
        </button>
      }
    >
      <div className="settings-health-grid">
        {health.map((item) => (
          <div key={item.id} className="settings-health-card">
            <div
              className={`settings-health-icon status-${item.status}`}
            >
              {item.id === "market" ? (
                <Wifi size={20} />
              ) : item.id === "bots" ? (
                <Bot size={20} />
              ) : item.id === "backend" ? (
                <Server size={20} />
              ) : (
                <Database size={20} />
              )}
            </div>

            <div>
              <strong>{item.label}</strong>
              <p>{item.detail}</p>
            </div>

            <div className="settings-health-result">
              <span className={`status-${item.status}`}>
                {item.status.toUpperCase()}
              </span>
              {item.latencyMs !== undefined && (
                <small>{item.latencyMs} ms</small>
              )}
            </div>
          </div>
        ))}

        {health.length === 0 && (
          <div className="settings-system-empty">
            <Activity size={22} />
            Sistem kontrolü henüz yapılmadı.
          </div>
        )}
      </div>
    </SettingsSection>
  );
}

function SettingsSection({
  icon,
  title,
  description,
  action,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="settings-section-card">
      <div className="settings-section-heading">
        <div className="settings-section-title">
          <span>{icon}</span>
          <div>
            <h3>{title}</h3>
            <p>{description}</p>
          </div>
        </div>
        {action}
      </div>

      {children}
    </section>
  );
}

function ToggleCard({
  title,
  description,
  checked,
  onChange,
}: {
  title: string;
  description: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="settings-toggle-card">
      <div>
        <strong>{title}</strong>
        <p>{description}</p>
      </div>

      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />

      <span className="settings-toggle-track">
        <span />
      </span>
    </label>
  );
}

function SelectCard({
  title,
  description,
  value,
  onChange,
  options,
}: {
  title: string;
  description: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <label className="settings-select-card">
      <div>
        <strong>{title}</strong>
        <p>{description}</p>
      </div>

      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option value={option.value} key={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function NumberCard({
  label,
  value,
  onChange,
  suffix,
  min,
  max,
  step = 1,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  suffix?: string;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <label className="settings-number-card">
      <span>{label}</span>
      <div>
        <input
          type="number"
          value={value}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        {suffix && <strong>{suffix}</strong>}
      </div>
    </label>
  );
}
