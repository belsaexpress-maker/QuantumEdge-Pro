import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  CircleDollarSign,
  Clock3,
  Gauge,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
} from "lucide-react";

import { api } from "../services/api";

type RunningBot = {
  id?: string | number;
  name?: string;
  bot_id?: string;
  symbol?: string;
  strategy?: string;
  status?: string;
  position_status?: string;
  total_pnl?: number;
  unrealized_pnl?: number;
  trade_count?: number;
  win_rate?: number;
  last_action?: string;
};

type BotPerformance = {
  summary?: {
    total_trades?: number;
    open_positions?: number;
    wins?: number;
    losses?: number;
    win_rate?: number;
    live_unrealized_pnl?: number;
    gross_profit?: number;
    gross_loss?: number;
    net_pnl?: number;
  };
  winning_bots?: any[];
  losing_bots?: any[];
  recent_trades?: any[];
};

type DashboardSnapshot = {
  running: RunningBot[];
  performance: BotPerformance | null;
  updatedAt: Date | null;
};

const EMPTY_SNAPSHOT: DashboardSnapshot = {
  running: [],
  performance: null,
  updatedAt: null,
};

export default function DashboardProOverview() {
  const [snapshot, setSnapshot] = useState<DashboardSnapshot>(EMPTY_SNAPSHOT);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function load() {
      const next: DashboardSnapshot = {
        running: [],
        performance: null,
        updatedAt: new Date(),
      };

      try {
        const botsResponse = await api.get("/bots/");
        next.running = Array.isArray(botsResponse.data?.running)
          ? botsResponse.data.running
          : [];
      } catch {
        next.running = [];
      }

      try {
        const performanceResponse = await api.get("/bots-performance/today");
        next.performance = performanceResponse.data;
      } catch {
        next.performance = null;
      }

      if (active) {
        setSnapshot(next);
        setLoading(false);
      }
    }

    void load();
    const interval = window.setInterval(() => void load(), 5000);

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  const summary = snapshot.performance?.summary || {};

  const runningBots = useMemo(
    () => snapshot.running.filter((bot) => bot.status === "RUNNING"),
    [snapshot.running],
  );

  const openPositions = useMemo(
    () =>
      snapshot.running.filter(
        (bot) =>
          bot.position_status === "OPEN" ||
          Number(bot.unrealized_pnl || 0) !== 0,
      ),
    [snapshot.running],
  );

  const livePnl =
    Number(summary.live_unrealized_pnl || 0) ||
    openPositions.reduce(
      (total, bot) => total + Number(bot.unrealized_pnl || 0),
      0,
    );

  const netPnl =
    Number(summary.net_pnl || 0) ||
    snapshot.running.reduce(
      (total, bot) => total + Number(bot.total_pnl || 0),
      0,
    );

  const totalTrades =
    Number(summary.total_trades || 0) ||
    snapshot.running.reduce(
      (total, bot) => total + Number(bot.trade_count || 0),
      0,
    );

  const wins = Number(summary.wins || 0);
  const losses = Number(summary.losses || 0);
  const calculatedWinRate =
    wins + losses > 0 ? (wins / (wins + losses)) * 100 : 0;
  const winRate = Number(summary.win_rate ?? calculatedWinRate);

  const sortedBots = [...snapshot.running].sort(
    (a, b) => Number(b.total_pnl || 0) - Number(a.total_pnl || 0),
  );
  const bestBot = sortedBots[0];
  const worstBot = sortedBots.length > 1 ? sortedBots[sortedBots.length - 1] : null;
  const recentTrades = snapshot.performance?.recent_trades || [];

  return (
    <section className="dashboard-pro-shell">
      <div className="dashboard-pro-heading">
        <div>
          <span className="dashboard-pro-eyebrow">
            <Sparkles size={14} />
            QUANTUM OPERATIONS CENTER
          </span>
          <h2>Canlı Sistem Özeti</h2>
          <p>
            Botlar, pozisyonlar, günlük performans ve sistem sağlığı tek
            ekranda.
          </p>
        </div>

        <div className="dashboard-pro-update">
          <span className="dashboard-live-dot" />
          <div>
            <strong>{loading ? "Bağlanıyor" : "Canlı"}</strong>
            <small>
              {snapshot.updatedAt
                ? snapshot.updatedAt.toLocaleTimeString("tr-TR")
                : "--:--:--"}
            </small>
          </div>
        </div>
      </div>

      <div className="dashboard-pro-kpis">
        <DashboardMetric
          icon={<CircleDollarSign size={21} />}
          label="Net PnL"
          value={money(netPnl)}
          trend={netPnl}
          accent="cyan"
        />
        <DashboardMetric
          icon={<Activity size={21} />}
          label="Canlı PnL"
          value={money(livePnl)}
          trend={livePnl}
          accent="violet"
        />
        <DashboardMetric
          icon={<Bot size={21} />}
          label="Çalışan Bot"
          value={runningBots.length}
          accent="blue"
        />
        <DashboardMetric
          icon={<Target size={21} />}
          label="Açık Pozisyon"
          value={Number(summary.open_positions ?? openPositions.length)}
          accent="gold"
        />
        <DashboardMetric
          icon={<Gauge size={21} />}
          label="Win Rate"
          value={`${winRate.toFixed(1)}%`}
          trend={winRate >= 50 ? 1 : winRate > 0 ? -1 : 0}
          accent="green"
        />
        <DashboardMetric
          icon={<Clock3 size={21} />}
          label="Günlük İşlem"
          value={totalTrades}
          accent="rose"
        />
      </div>

      <div className="dashboard-pro-grid">
        <div className="dashboard-pro-panel dashboard-bot-ranking">
          <div className="dashboard-panel-title">
            <div>
              <span>BOT PERFORMANSI</span>
              <h3>En İyi / En Zayıf Bot</h3>
            </div>
            <Bot size={20} />
          </div>

          <BotHighlight
            label="En İyi Bot"
            bot={bestBot}
            positive
            emptyText="Henüz bot performansı yok."
          />

          <BotHighlight
            label="Takip Edilecek Bot"
            bot={worstBot}
            positive={Number(worstBot?.total_pnl || 0) >= 0}
            emptyText="Karşılaştırma için daha fazla bot gerekli."
          />
        </div>

        <div className="dashboard-pro-panel dashboard-health-panel">
          <div className="dashboard-panel-title">
            <div>
              <span>SİSTEM SAĞLIĞI</span>
              <h3>Quantum Altyapısı</h3>
            </div>
            <ShieldCheck size={20} />
          </div>

          <HealthRow
            label="Market Data"
            value="ONLINE"
            detail="Gate.io veri akışı"
          />
          <HealthRow
            label="Bot Engine"
            value={runningBots.length > 0 ? "ACTIVE" : "READY"}
            detail={`${runningBots.length} çalışan bot`}
          />
          <HealthRow
            label="Risk Control"
            value="ACTIVE"
            detail="Günlük limitler açık"
          />
          <HealthRow
            label="Performance API"
            value={snapshot.performance ? "ONLINE" : "WAITING"}
            detail={
              snapshot.performance
                ? "Canlı istatistik geliyor"
                : "Endpoint veri bekliyor"
            }
            warning={!snapshot.performance}
          />
        </div>

        <div className="dashboard-pro-panel dashboard-trades-panel">
          <div className="dashboard-panel-title">
            <div>
              <span>SON HAREKETLER</span>
              <h3>Bot İşlem Akışı</h3>
            </div>
            <Activity size={20} />
          </div>

          <div className="dashboard-trades-list">
            {recentTrades.slice(-5).reverse().map((trade: any, index: number) => (
              <div
                key={`${trade.created_at || index}-${trade.symbol || ""}`}
                className="dashboard-trade-row"
              >
                <div className="dashboard-trade-side">
                  {String(trade.side || "").toUpperCase().includes("BUY") ? (
                    <TrendingUp size={16} />
                  ) : (
                    <TrendingDown size={16} />
                  )}
                </div>

                <div>
                  <strong>{trade.symbol || "-"}</strong>
                  <small>
                    {trade.bot_name || trade.strategy || "Quantum Bot"}
                  </small>
                </div>

                <div className="dashboard-trade-result">
                  <strong
                    className={
                      Number(trade.pnl || 0) >= 0
                        ? "is-positive"
                        : "is-negative"
                    }
                  >
                    {money(Number(trade.pnl || 0))}
                  </strong>
                  <small>{formatTime(trade.created_at)}</small>
                </div>
              </div>
            ))}

            {recentTrades.length === 0 && (
              <div className="dashboard-empty-state">
                Henüz günlük bot işlemi bulunmuyor.
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function DashboardMetric({
  icon,
  label,
  value,
  trend = 0,
  accent,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  trend?: number;
  accent: string;
}) {
  return (
    <div className={`dashboard-metric-card accent-${accent}`}>
      <div className="dashboard-metric-icon">{icon}</div>
      <div>
        <span>{label}</span>
        <strong
          className={
            trend > 0 ? "is-positive" : trend < 0 ? "is-negative" : ""
          }
        >
          {value}
        </strong>
      </div>
      <div className="dashboard-metric-shine" />
    </div>
  );
}

function BotHighlight({
  label,
  bot,
  positive,
  emptyText,
}: {
  label: string;
  bot?: RunningBot | null;
  positive: boolean;
  emptyText: string;
}) {
  if (!bot) {
    return <div className="dashboard-bot-empty">{emptyText}</div>;
  }

  return (
    <div className="dashboard-bot-highlight">
      <div>
        <span>{label}</span>
        <strong>{bot.name || bot.bot_id || "Bot"}</strong>
        <small>
          {bot.symbol || "AUTO"} · {bot.strategy || "STRATEGY"}
        </small>
      </div>

      <div className={positive ? "is-positive" : "is-negative"}>
        <strong>{money(Number(bot.total_pnl || 0))}</strong>
        <small>{bot.last_action || bot.position_status || "WAITING"}</small>
      </div>
    </div>
  );
}

function HealthRow({
  label,
  value,
  detail,
  warning = false,
}: {
  label: string;
  value: string;
  detail: string;
  warning?: boolean;
}) {
  return (
    <div className="dashboard-health-row">
      <span className={`dashboard-health-dot ${warning ? "is-warning" : ""}`} />
      <div>
        <strong>{label}</strong>
        <small>{detail}</small>
      </div>
      <b className={warning ? "is-warning" : ""}>{value}</b>
    </div>
  );
}

function money(value: number) {
  const safeValue = Number.isFinite(value) ? value : 0;
  return `${safeValue >= 0 ? "+" : "-"}$${Math.abs(safeValue).toFixed(4)}`;
}

function formatTime(value: string | undefined) {
  if (!value) return "--:--";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "--:--";

  return date.toLocaleTimeString("tr-TR", {
    hour: "2-digit",
    minute: "2-digit",
  });
}
