import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bot,
  Play,
  RefreshCcw,
  Save,
  Square,
  XCircle,
} from "lucide-react";

import "./StrategyLabPage.css";
import TradingViewWidget from "../components/TradingViewWidget";

import {
  closeStrategyBotPosition,
  getGateioTestnetOrderBook,
  getGateioTestnetTickers,
  getStrategyBots,
  getStrategyTrades,
  restartStrategyBot,
  startStrategyBot,
  stopAllStrategyBots,
  stopStrategyBot,
  type GateioOrderBook,
  type GateioTicker,
  type PaperTrade,
  type StrategyBot,
  type StrategyBotConfig,
} from "../services/strategyLabService";

type DraftMap = Record<string, StrategyBotConfig>;

const DEFAULT_CONFIG: StrategyBotConfig = {
  amount_usd: 1,
  leverage: 3,
  tp_percent: 1,
  sl_percent: 3,
  symbol_mode: "AUTO",
  scan_interval_seconds: 5,
  execution_mode: "PAPER",
  coin_cooldown_seconds: 180,
  recent_coin_limit: 6,
};

export default function StrategyLabPage() {
  const [bots, setBots] = useState<StrategyBot[]>([]);
  const [drafts, setDrafts] = useState<DraftMap>({});
  const [trades, setTrades] = useState<PaperTrade[]>([]);
  const [tickers, setTickers] = useState<GateioTicker[]>([]);
  const [orderBook, setOrderBook] = useState<GateioOrderBook | null>(null);
  const [selectedContract, setSelectedContract] = useState("BTC_USDT");
  const [loading, setLoading] = useState(false);
  const [busyBot, setBusyBot] = useState<string | null>(null);
  const [message, setMessage] = useState("");

  const syncDrafts = useCallback((rows: StrategyBot[]) => {
    setDrafts((current) => {
      const next = { ...current };

      for (const bot of rows) {
        if (!next[bot.id]) {
          next[bot.id] = {
            amount_usd: bot.amount_usd,
            leverage: bot.leverage,
            tp_percent: bot.tp_percent,
            sl_percent: bot.sl_percent,
            symbol_mode: bot.symbol_mode || "AUTO",
            scan_interval_seconds: Math.max(
              5,
              bot.scan_interval_seconds || 5,
            ),
            execution_mode: bot.execution_mode || "PAPER",
            coin_cooldown_seconds:
              (bot as any).coin_cooldown_seconds ?? 180,
            recent_coin_limit:
              (bot as any).recent_coin_limit ?? 6,
          };
        }
      }

      return next;
    });
  }, []);

  const loadCore = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);

    try {
      const [botRows, tradeRows] = await Promise.all([
        getStrategyBots(),
        getStrategyTrades(),
      ]);
      setBots(botRows);
      setTrades(tradeRows);
      syncDrafts(botRows);
      if (!silent) setMessage("");
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      if (!silent) setLoading(false);
    }
  }, [syncDrafts]);

  const loadMarket = useCallback(async () => {
    try {
      const response = await getGateioTestnetTickers(60);
      setTickers(response.tickers);

      const contract =
        response.tickers[0]?.contract || selectedContract;
      setSelectedContract(contract);

      const book = await getGateioTestnetOrderBook(contract);
      setOrderBook(book.order_book);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    }
  }, [selectedContract]);

  useEffect(() => {
    void loadCore();
    void loadMarket();

    const botTimer = window.setInterval(() => {
      void loadCore(true);
    }, 3000);

    const marketTimer = window.setInterval(() => {
      void loadMarket();
    }, 8000);

    return () => {
      window.clearInterval(botTimer);
      window.clearInterval(marketTimer);
    };
  }, [loadCore, loadMarket]);

  const runningCount = useMemo(
    () => bots.filter((bot) => bot.status === "running").length,
    [bots],
  );

  const totalPnl = useMemo(
    () => bots.reduce((sum, bot) => sum + bot.realized_pnl, 0),
    [bots],
  );

  function patchDraft(
    botId: string,
    patch: Partial<StrategyBotConfig>,
  ) {
    setDrafts((current) => ({
      ...current,
      [botId]: {
        ...(current[botId] || DEFAULT_CONFIG),
        ...patch,
      },
    }));
  }

  async function start(bot: StrategyBot) {
    const config = drafts[bot.id] || DEFAULT_CONFIG;
    setBusyBot(bot.id);
    setMessage("");

    try {
      await startStrategyBot(bot.id, config);
      await loadCore(true);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      setBusyBot(null);
    }
  }

  async function applyRunning(bot: StrategyBot) {
    const config = drafts[bot.id] || DEFAULT_CONFIG;
    setBusyBot(bot.id);
    setMessage("");

    try {
      await restartStrategyBot(bot.id, config);
      await loadCore(true);
      setMessage(`${bot.name} yeni ayarlarla yeniden başlatıldı.`);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      setBusyBot(null);
    }
  }

  async function stop(bot: StrategyBot) {
    setBusyBot(bot.id);
    setMessage("");

    try {
      await stopStrategyBot(bot.id);
      await loadCore(true);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      setBusyBot(null);
    }
  }

  async function manualClose(bot: StrategyBot) {
    setBusyBot(bot.id);
    setMessage("");

    try {
      await closeStrategyBotPosition(bot.id);
      await loadCore(true);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      setBusyBot(null);
    }
  }

  async function stopAll() {
    setLoading(true);

    try {
      await stopAllStrategyBots();
      await loadCore(true);
    } catch (error: unknown) {
      setMessage(errorMessage(error));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="strategy-manual-page">
      <header className="strategy-manual-header">
        <div>
          <span>QUANTUMEDGE STRATEGY LAB</span>
          <h2>Manuel Bot Kontrol Merkezi</h2>
          <p>
            Tutar, kaldıraç, TP, SL, tarama ve PAPER/LIVE modunu her
            bot için ayrı belirle.
          </p>
        </div>

        <div className="strategy-header-actions">
          <button onClick={() => void loadCore()} disabled={loading}>
            <RefreshCcw size={17} className={loading ? "spin" : ""} />
            Yenile
          </button>
          <button className="danger" onClick={() => void stopAll()}>
            <Square size={17} />
            Tümünü Durdur
          </button>
        </div>
      </header>

      <div className="strategy-summary-grid">
        <Summary label="Çalışan Bot" value={String(runningCount)} />
        <Summary label="Toplam Bot" value={String(bots.length)} />
        <Summary label="Toplam PnL" value={usd(totalPnl)} />
        <Summary label="Canlı Coin" value={String(tickers.length)} />
      </div>

      {message && <div className="strategy-message">{message}</div>}

      <section className="strategy-bot-grid">
        {bots.map((bot) => {
          const draft = drafts[bot.id] || DEFAULT_CONFIG;
          const isBusy = busyBot === bot.id;

          return (
            <article className="strategy-bot-card" key={bot.id}>
              <div className="strategy-card-top">
                <div className="strategy-card-title">
                  <span><Bot size={18} /></span>
                  <div>
                    <h3>{bot.name}</h3>
                    <small>{bot.strategy_type}</small>
                  </div>
                </div>
                <strong
                  className={
                    bot.status === "running"
                      ? "running"
                      : "stopped"
                  }
                >
                  {bot.status === "running" ? "ÇALIŞIYOR" : "DURDU"}
                </strong>
              </div>

              <p className="strategy-description">{bot.description}</p>
              <div style={{display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12}}>
                {bot.score != null && <small><b>Puan:</b> {bot.score}</small>}
                {bot.timeframe && <small><b>Zaman:</b> {bot.timeframe}</small>}
                {bot.supported_symbols?.length ? <small><b>Coin:</b> {bot.supported_symbols.join(", ")}</small> : null}
              </div>

              <div style={{ margin: "16px 0", height: 390, overflow: "hidden", borderRadius: 18 }}>
                <TradingViewWidget symbol={(bot.position?.contract || draft.symbol_mode || "BTC_USDT").replace("_", "")} />
              </div>

              <div className="strategy-metrics">
                <Metric label="PnL" value={usd(bot.realized_pnl)} />
                <Metric
                  label="ROI"
                  value={`%${bot.realized_roi_percent.toFixed(2)}`}
                />
                <Metric label="İşlem" value={String(bot.trades_count)} />
                <Metric label="Win" value={`%${bot.win_rate.toFixed(0)}`} />
              </div>

              <div className="strategy-fields">
                <NumberField
                  label="Tutar (USDT)"
                  value={draft.amount_usd}
                  min={1}
                  step={1}
                  onChange={(value) =>
                    patchDraft(bot.id, { amount_usd: value })
                  }
                />
                <SelectField
                  label="Kaldıraç"
                  value={String(draft.leverage)}
                  options={["1", "2", "3", "5", "7", "10", "15", "20"]}
                  onChange={(value) =>
                    patchDraft(bot.id, { leverage: Number(value) })
                  }
                />
                <NumberField
                  label="TP %"
                  value={draft.tp_percent}
                  min={0.1}
                  step={0.1}
                  onChange={(value) =>
                    patchDraft(bot.id, { tp_percent: value })
                  }
                />
                <NumberField
                  label="SL %"
                  value={draft.sl_percent}
                  min={0.1}
                  step={0.1}
                  onChange={(value) =>
                    patchDraft(bot.id, { sl_percent: value })
                  }
                />
                <NumberField
                  label="Tarama (sn)"
                  value={draft.scan_interval_seconds}
                  min={1}
                  max={60}
                  step={1}
                  onChange={(value) =>
                    patchDraft(bot.id, {
                      scan_interval_seconds: Math.max(5, value),
                    })
                  }
                />
                <NumberField
                  label="Coin Bekleme (sn)"
                  value={draft.coin_cooldown_seconds}
                  min={0}
                  max={86400}
                  step={30}
                  onChange={(value) =>
                    patchDraft(bot.id, {
                      coin_cooldown_seconds: value,
                    })
                  }
                />
                <NumberField
                  label="Son Coin Hafızası"
                  value={draft.recent_coin_limit}
                  min={1}
                  max={30}
                  step={1}
                  onChange={(value) =>
                    patchDraft(bot.id, {
                      recent_coin_limit: value,
                    })
                  }
                />
                <SelectField
                  label="Mod"
                  value={draft.execution_mode}
                  options={["PAPER", "LIVE"]}
                  onChange={(value) =>
                    patchDraft(bot.id, {
                      execution_mode: value as "PAPER" | "LIVE",
                    })
                  }
                />
              </div>

              <label className="strategy-symbol-field">
                <span>Coin</span>
                <input
                  value={draft.symbol_mode}
                  onChange={(event) =>
                    patchDraft(bot.id, {
                      symbol_mode: event.target.value.toUpperCase(),
                    })
                  }
                  placeholder="AUTO veya BTC_USDT"
                />
              </label>

              {bot.position && (
                <section className="strategy-position-panel">
                  <div className="strategy-position-header">
                    <div>
                      <span className="strategy-position-kicker">AÇIK POZİSYON</span>
                      <strong>{bot.position.contract.replace("_", "/")}</strong>
                    </div>
                    <span
                      className={`strategy-side-badge ${
                        bot.position.side.toLowerCase() === "long"
                          ? "long"
                          : "short"
                      }`}
                    >
                      {bot.position.side}
                    </span>
                  </div>

                  <div className="strategy-position-price-grid">
                    <PositionMetric
                      label="Giriş Fiyatı"
                      value={formatPrice(bot.position.entry_price)}
                    />
                    <PositionMetric
                      label="Güncel Fiyat"
                      value={formatPrice(bot.position.current_price)}
                    />
                  </div>

                  <div className="strategy-position-result-grid">
                    <PositionMetric
                      label="Açık PnL"
                      value={usd(bot.position.unrealized_pnl)}
                      tone={bot.position.unrealized_pnl >= 0 ? "positive" : "negative"}
                      prominent
                    />
                    <PositionMetric
                      label="ROI"
                      value={`${bot.position.roi_percent >= 0 ? "+" : ""}${bot.position.roi_percent.toFixed(2)}%`}
                      tone={bot.position.roi_percent >= 0 ? "positive" : "negative"}
                      prominent
                    />
                  </div>

                  <div className="strategy-position-footer">
                    <span>Yön: <b>{bot.position.side}</b></span>
                    <span>Kaldıraç: <b>{draft.leverage}x</b></span>
                    <span>Tutar: <b>{draft.amount_usd} USDT</b></span>
                  </div>
                </section>
              )}

              <div className="strategy-card-actions">
                {bot.status === "running" ? (
                  <>
                    <button
                      className="apply"
                      disabled={isBusy}
                      onClick={() => void applyRunning(bot)}
                    >
                      <Save size={16} />
                      Ayarları Uygula
                    </button>
                    <button
                      className="stop"
                      disabled={isBusy}
                      onClick={() => void stop(bot)}
                    >
                      <Square size={16} />
                      Durdur
                    </button>
                  </>
                ) : (
                  <button
                    className="start"
                    disabled={isBusy}
                    onClick={() => void start(bot)}
                  >
                    <Play size={16} />
                    Başlat
                  </button>
                )}

                {bot.position && (
                  <button
                    className="close"
                    disabled={isBusy}
                    onClick={() => void manualClose(bot)}
                  >
                    <XCircle size={16} />
                    Manuel Kapat
                  </button>
                )}
              </div>

              <div className="strategy-card-footer">
                <span>
                  Son veri: {formatTime(bot.last_market_at)}
                </span>
                <span>
                  Sinyal: {bot.last_signal || "WAIT"}
                </span>
              </div>

              {bot.last_error && (
                <div className="strategy-error">{bot.last_error}</div>
              )}
            </article>
          );
        })}
      </section>

      <section className="strategy-bottom-grid">
        <div className="strategy-table-card">
          <h3>Binance Safe60 Coin Tarayıcı</h3>
          <div className="strategy-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Coin</th>
                  <th>Fiyat</th>
                  <th>24s</th>
                  <th>Skor</th>
                  <th>Sinyal</th>
                </tr>
              </thead>
              <tbody>
                {tickers.map((ticker) => (
                  <tr
                    key={ticker.contract}
                    onClick={() => setSelectedContract(ticker.contract)}
                  >
                    <td>{ticker.contract}</td>
                    <td>{formatPrice(ticker.last)}</td>
                    <td
                      className={
                        ticker.change_percentage >= 0
                          ? "positive"
                          : "negative"
                      }
                    >
                      %{ticker.change_percentage.toFixed(2)}
                    </td>
                    <td>{ticker.opportunity_score.toFixed(1)}</td>
                    <td>{ticker.signal}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="strategy-orderbook-card">
          <h3>{orderBook?.contract || selectedContract}</h3>
          <strong>{formatPrice(orderBook?.mid || 0)}</strong>
          <Row label="Best Bid" value={formatPrice(orderBook?.best_bid || 0)} />
          <Row label="Best Ask" value={formatPrice(orderBook?.best_ask || 0)} />
          <Row
            label="Spread"
            value={`%${(orderBook?.spread_percent || 0).toFixed(4)}`}
          />
          <Row
            label="Book Imbalance"
            value={(orderBook?.book_imbalance || 0).toFixed(4)}
          />
        </div>
      </section>

      <section className="strategy-table-card">
        <h3>Son İşlemler</h3>
        {trades.length === 0 ? (
          <p className="strategy-empty">Henüz kapanmış işlem yok.</p>
        ) : (
          <div className="strategy-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Bot</th>
                  <th>Coin</th>
                  <th>Yön</th>
                  <th>PnL</th>
                  <th>ROI</th>
                  <th>Neden</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((trade) => (
                  <tr key={trade.id}>
                    <td>{trade.bot_id}</td>
                    <td>{trade.contract}</td>
                    <td>{trade.side}</td>
                    <td>{usd(trade.pnl)}</td>
                    <td>%{trade.pnl_percent.toFixed(2)}</td>
                    <td>{trade.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function Summary({ label, value }: { label: string; value: string }) {
  return (
    <div className="strategy-summary-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function PositionMetric({
  label,
  value,
  tone,
  prominent = false,
}: {
  label: string;
  value: string;
  tone?: "positive" | "negative";
  prominent?: boolean;
}) {
  return (
    <div className={`strategy-position-metric ${prominent ? "prominent" : ""}`}>
      <span>{label}</span>
      <strong className={tone || ""}>{value}</strong>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="strategy-metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function NumberField({
  label,
  value,
  onChange,
  min,
  max,
  step,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <label className="strategy-input">
      <span>{label}</span>
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}

function SelectField({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="strategy-input">
      <span>{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option value={option} key={option}>
            {option}
          </option>
        ))}
      </select>
    </label>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="strategy-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function usd(value: number): string {
  const numeric = Number(value || 0);
  return `${numeric >= 0 ? "+" : "-"}$${Math.abs(numeric).toFixed(6)}`;
}

function formatPrice(value: number): string {
  const numeric = Number(value || 0);
  if (!numeric) return "-";
  if (numeric < 0.001) return numeric.toFixed(8);
  if (numeric < 1) return numeric.toFixed(6);
  return numeric.toLocaleString("en-US", {
    maximumFractionDigits: 6,
  });
}

function formatTime(value?: number | null): string {
  if (!value) return "-";
  return new Date(value * 1000).toLocaleTimeString("tr-TR");
}

function errorMessage(error: unknown): string {
  const anyError = error as any;
  const detail = anyError?.response?.data?.detail;

  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item: any) => item?.msg || "Hata").join(" | ");
  }

  return anyError?.message || "İşlem başarısız.";
}
