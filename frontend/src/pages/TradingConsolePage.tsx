import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Eye,
  RefreshCcw,
  Send,
  ShieldCheck,
  Wallet,
} from "lucide-react";

import {
  executeTrade,
  getGateLiveConfig,
  getGateLiveSnapshot,
  testGateLiveReadConnection,
  type GateLiveConfig,
  type GateLiveSnapshot,
  activateEmergencyStop,
  getRiskConfig,
  getRiskStatus,
  resetEmergencyStop,
  runRiskPreflight,
  updateRiskConfig,
  type RiskConfig,
  type RiskPreflightResult,
  type RiskStatus,
  armManualLiveOrder,
  executeManualLiveOrder,
  getLiveOrderCapabilities,
  previewManualLiveOrder,
} from "../services/tradingService";

export default function TradingConsolePage() {
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [price, setPrice] = useState("65000");
  const [quantity, setQuantity] = useState("0.01");
  const [result, setResult] = useState<any>(null);

  const [config, setConfig] = useState<GateLiveConfig | null>(null);
  const [snapshot, setSnapshot] = useState<GateLiveSnapshot | null>(null);
  const [liveMessage, setLiveMessage] = useState("");
  const [loadingLive, setLoadingLive] = useState(false);

  const [riskConfig, setRiskConfig] = useState<RiskConfig | null>(null);
  const [riskStatus, setRiskStatus] = useState<RiskStatus | null>(null);
  const [preflight, setPreflight] = useState<RiskPreflightResult | null>(null);
  const [riskMessage, setRiskMessage] = useState("");
  const [riskLoading, setRiskLoading] = useState(false);

  const [riskMargin, setRiskMargin] = useState("3");
  const [riskLeverage, setRiskLeverage] = useState("3");
  const [riskStopLoss, setRiskStopLoss] = useState("2");
  const [riskTakeProfit, setRiskTakeProfit] = useState("1");
  const [riskRequestedPrice, setRiskRequestedPrice] = useState("65000");
  const [riskMarkPrice, setRiskMarkPrice] = useState("65000");
  const [riskBestBid, setRiskBestBid] = useState("64990");
  const [riskBestAsk, setRiskBestAsk] = useState("65010");

  const [liveCapabilities, setLiveCapabilities] = useState<any>(null);
  const [livePreview, setLivePreview] = useState<any>(null);
  const [liveArm, setLiveArm] = useState<any>(null);
  const [liveExecuteResult, setLiveExecuteResult] = useState<any>(null);
  const [liveOrderMessage, setLiveOrderMessage] = useState("");
  const [liveOrderLoading, setLiveOrderLoading] = useState(false);
  const [liveContract, setLiveContract] = useState("BTC_USDT");
  const [liveContracts, setLiveContracts] = useState("1");
  const [liveExpectedLeverage, setLiveExpectedLeverage] = useState("3");
  const [liveSl, setLiveSl] = useState("2");
  const [liveTp, setLiveTp] = useState("1");
  const [liveMaxSlippage, setLiveMaxSlippage] = useState("0.15");
  const [liveAcknowledgement, setLiveAcknowledgement] = useState("");
  const [liveConfirmationCode, setLiveConfirmationCode] = useState("");
  const [liveFinalConfirmation, setLiveFinalConfirmation] = useState("");

  useEffect(() => {
    void loadLiveConfiguration();
    void loadRiskManager();
    void loadLiveOrderCapabilities();
  }, []);

  async function loadLiveConfiguration() {
    setLiveMessage("");

    try {
      const data = await getGateLiveConfig();
      setConfig(data);

      if (data.configured) {
        await loadLiveSnapshot();
      }
    } catch (error: unknown) {
      setLiveMessage(extractErrorMessage(error));
    }
  }

  async function loadLiveSnapshot() {
    setLoadingLive(true);
    setLiveMessage("");

    try {
      const data = await getGateLiveSnapshot();
      setSnapshot(data);
      setLiveMessage("Gate.io canlı hesap verileri güncellendi.");
    } catch (error: unknown) {
      setSnapshot(null);
      setLiveMessage(extractErrorMessage(error));
    } finally {
      setLoadingLive(false);
    }
  }

  async function testLiveConnection() {
    setLoadingLive(true);
    setLiveMessage("");

    try {
      const data = await testGateLiveReadConnection();
      setLiveMessage(
        `Bağlantı başarılı · ${data.currency || "USDT"} kullanılabilir bakiye: ${
          data.available ?? "-"
        }`,
      );
      await loadLiveSnapshot();
    } catch (error: unknown) {
      setLiveMessage(extractErrorMessage(error));
      setLoadingLive(false);
    }
  }



  function liveOrderPayload() {
    return {
      contract: liveContract.trim().toUpperCase(),
      side,
      contracts: Number(liveContracts),
      expected_leverage: Number(liveExpectedLeverage),
      stop_loss_percent: Number(liveSl),
      take_profit_percent: Number(liveTp),
      max_slippage_percent: Number(liveMaxSlippage),
    } as const;
  }

  async function loadLiveOrderCapabilities() {
    try {
      setLiveCapabilities(await getLiveOrderCapabilities());
    } catch (error: unknown) {
      setLiveOrderMessage(extractErrorMessage(error));
    }
  }

  async function previewLiveOrder() {
    setLiveOrderLoading(true);
    setLiveOrderMessage("");
    setLiveArm(null);
    setLiveExecuteResult(null);
    try {
      setLivePreview(await previewManualLiveOrder(liveOrderPayload()));
    } catch (error: unknown) {
      setLivePreview(null);
      setLiveOrderMessage(extractErrorMessage(error));
    } finally {
      setLiveOrderLoading(false);
    }
  }

  async function armLiveOrder() {
    setLiveOrderLoading(true);
    setLiveOrderMessage("");
    try {
      const result = await armManualLiveOrder({
        ...liveOrderPayload(),
        acknowledgement: liveAcknowledgement,
      });
      setLiveArm(result);
      setLiveConfirmationCode(result.confirmation_code || "");
      setLiveOrderMessage(
        "Emir 90 saniyeliğine hazırlandı. Kod ve final onay gereklidir."
      );
    } catch (error: unknown) {
      setLiveArm(null);
      setLiveOrderMessage(extractErrorMessage(error));
    } finally {
      setLiveOrderLoading(false);
    }
  }

  async function executeLiveOrder() {
    if (!liveArm?.arm_token) {
      setLiveOrderMessage("Önce emri ARM et.");
      return;
    }

    setLiveOrderLoading(true);
    setLiveOrderMessage("");
    try {
      const result = await executeManualLiveOrder({
        arm_token: liveArm.arm_token,
        confirmation_code: liveConfirmationCode,
        final_confirmation: liveFinalConfirmation,
      });
      setLiveExecuteResult(result);
      setLiveArm(null);
      setLiveOrderMessage(
        "Canlı emir Gate.io'ya gönderildi. Gate.io hesabını hemen kontrol et."
      );
      await loadLiveSnapshot();
      await loadRiskManager();
    } catch (error: unknown) {
      setLiveExecuteResult(null);
      setLiveOrderMessage(extractErrorMessage(error));
    } finally {
      setLiveOrderLoading(false);
    }
  }

  async function loadRiskManager() {
    setRiskLoading(true);
    setRiskMessage("");

    try {
      const [configData, statusData] = await Promise.all([
        getRiskConfig(),
        getRiskStatus(),
      ]);
      setRiskConfig(configData);
      setRiskStatus(statusData);
    } catch (error: unknown) {
      setRiskMessage(extractErrorMessage(error));
    } finally {
      setRiskLoading(false);
    }
  }

  async function saveRiskConfig() {
    if (!riskConfig) return;
    setRiskLoading(true);
    setRiskMessage("");

    try {
      const updated = await updateRiskConfig(riskConfig);
      setRiskConfig(updated);
      setRiskMessage("Risk limitleri kaydedildi.");
      await loadRiskManager();
    } catch (error: unknown) {
      setRiskMessage(extractErrorMessage(error));
    } finally {
      setRiskLoading(false);
    }
  }

  async function checkRiskPreflight() {
    setRiskLoading(true);
    setRiskMessage("");

    try {
      const result = await runRiskPreflight({
        symbol: symbol.replace("USDT", "_USDT"),
        side,
        margin_usd: Number(riskMargin),
        leverage: Number(riskLeverage),
        stop_loss_percent: Number(riskStopLoss),
        take_profit_percent: Number(riskTakeProfit),
        requested_price: Number(riskRequestedPrice),
        mark_price: Number(riskMarkPrice),
        best_bid: Number(riskBestBid),
        best_ask: Number(riskBestAsk),
      });
      setPreflight(result);
    } catch (error: unknown) {
      setRiskMessage(extractErrorMessage(error));
    } finally {
      setRiskLoading(false);
    }
  }

  async function emergencyStop() {
    setRiskLoading(true);
    try {
      await activateEmergencyStop("Trading Console manuel acil durdurma");
      setRiskMessage("Acil risk kilidi etkinleştirildi.");
      await loadRiskManager();
    } catch (error: unknown) {
      setRiskMessage(extractErrorMessage(error));
    } finally {
      setRiskLoading(false);
    }
  }

  async function resetRiskLock() {
    const confirmation = window.prompt(
      "Risk kilidini sıfırlamak için RESET RISK LOCK yaz:"
    );
    if (!confirmation) return;

    setRiskLoading(true);
    try {
      await resetEmergencyStop(confirmation);
      setRiskMessage("Risk kilidi sıfırlandı.");
      await loadRiskManager();
    } catch (error: unknown) {
      setRiskMessage(extractErrorMessage(error));
    } finally {
      setRiskLoading(false);
    }
  }

  function patchRiskConfig(patch: Partial<RiskConfig>) {
    setRiskConfig((current) =>
      current ? { ...current, ...patch } : current
    );
  }

  async function submitTrade() {
    try {
      const data = await executeTrade({
        symbol,
        side,
        price: Number(price),
        quantity: Number(quantity),
      });

      setResult(data);
    } catch (error: unknown) {
      setResult({
        error: extractErrorMessage(error),
      });
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
        <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
          <div>
            <h2 className="text-2xl font-bold">Trading Console</h2>
            <p className="mt-1 text-slate-400">
              Paper emir motoru ve Gate.io canlı salt-okunur hesap kontrolü.
            </p>
          </div>

          <span className="inline-flex items-center gap-2 rounded-full border border-cyan-400/20 bg-cyan-500/10 px-4 py-2 text-sm font-bold text-cyan-200">
            <Eye size={16} />
            LIVE READ-ONLY
          </span>
        </div>
      </div>

      <div className="rounded-3xl border border-yellow-400/20 bg-yellow-400/10 p-5">
        <div className="flex items-center gap-3 text-yellow-300">
          <ShieldCheck />
          <strong>Aşama 1 Güvenlik Kilidi</strong>
        </div>
        <p className="mt-2 text-sm text-slate-300">
          Gate.io canlı hesabından yalnızca bakiye, pozisyon ve açık emir
          bilgileri okunur. Gerçek emir gönderme, emir iptali ve pozisyon
          kapatma bu sürümde bulunmaz.
        </p>
      </div>

      <section className="rounded-3xl border border-cyan-400/20 bg-[#070b1f] p-6">
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div>
            <h3 className="text-xl font-bold">Gate.io Live Account</h3>
            <p className="mt-1 text-sm text-slate-400">
              API anahtarı yalnızca backend tarafından kullanılır.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={loadingLive}
              onClick={() => void testLiveConnection()}
              className="flex items-center gap-2 rounded-xl border border-cyan-400/20 bg-cyan-500/10 px-4 py-2 text-sm font-bold text-cyan-200 disabled:opacity-50"
            >
              <Activity size={16} />
              Bağlantıyı Test Et
            </button>

            <button
              type="button"
              disabled={loadingLive}
              onClick={() => void loadLiveSnapshot()}
              className="flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2 text-sm font-bold text-black disabled:opacity-50"
            >
              <RefreshCcw
                size={16}
                className={loadingLive ? "animate-spin" : ""}
              />
              Yenile
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
          <LiveMetric
            label="API Durumu"
            value={
              config?.configured
                ? "Yapılandırıldı"
                : "Eksik"
            }
          />
          <LiveMetric
            label="Mod"
            value="READ-ONLY"
          />
          <LiveMetric
            label="Settle"
            value={config?.settle || "USDT"}
          />
          <LiveMetric
            label="Toplam Bakiye"
            value={money(snapshot?.account?.total)}
          />
          <LiveMetric
            label="Kullanılabilir"
            value={money(snapshot?.account?.available)}
          />
          <LiveMetric
            label="Açık PnL"
            value={money(snapshot?.account?.unrealised_pnl)}
            danger={Number(snapshot?.account?.unrealised_pnl || 0) < 0}
          />
        </div>

        {!config?.configured && (
          <div className="mt-4 flex items-start gap-3 rounded-2xl border border-orange-400/20 bg-orange-500/10 p-4 text-orange-200">
            <AlertTriangle size={20} className="mt-0.5 shrink-0" />
            <div>
              <strong>Gate.io API anahtarı eksik</strong>
              <p className="mt-1 text-sm text-slate-300">
                Backend `.env` dosyasına yalnızca Read yetkili API Key ve
                Secret ekle. Para çekme yetkisini kesinlikle açma.
              </p>
            </div>
          </div>
        )}

        {liveMessage && (
          <div className="mt-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-slate-200">
            {liveMessage}
          </div>
        )}
      </section>


      <section className="rounded-3xl border border-orange-400/20 bg-[#070b1f] p-6">
        <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
          <div>
            <h3 className="text-xl font-bold">Live Risk Manager — Aşama 2</h3>
            <p className="mt-1 text-sm text-slate-400">
              Olası emri canlı hesaba göndermeden önce bütün güvenlik
              kurallarına göre simüle eder.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={riskLoading}
              onClick={() => void loadRiskManager()}
              className="rounded-xl border border-white/10 bg-white/5 px-4 py-2 text-sm font-bold"
            >
              Risk Durumunu Yenile
            </button>
            <button
              type="button"
              disabled={riskLoading}
              onClick={() => void emergencyStop()}
              className="rounded-xl bg-red-600 px-4 py-2 text-sm font-bold hover:bg-red-500"
            >
              ACİL DURDUR
            </button>
            <button
              type="button"
              disabled={riskLoading}
              onClick={() => void resetRiskLock()}
              className="rounded-xl border border-yellow-400/20 bg-yellow-500/10 px-4 py-2 text-sm font-bold text-yellow-200"
            >
              Risk Kilidini Sıfırla
            </button>
          </div>
        </div>

        {riskStatus && (
          <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
            <LiveMetric
              label="Emergency Stop"
              value={riskStatus.runtime.emergency_stop ? "AKTİF" : "KAPALI"}
              danger={riskStatus.runtime.emergency_stop}
            />
            <LiveMetric
              label="Açık Pozisyon"
              value={`${riskStatus.open_positions}/${riskStatus.max_open_positions}`}
            />
            <LiveMetric
              label="Günlük PnL"
              value={`$${riskStatus.runtime.daily_realized_pnl.toFixed(4)}`}
              danger={riskStatus.runtime.daily_realized_pnl < 0}
            />
            <LiveMetric
              label="Kalan Zarar Limiti"
              value={`$${riskStatus.daily_loss_remaining_usd.toFixed(4)}`}
            />
            <LiveMetric
              label="Ardışık Zarar"
              value={String(riskStatus.runtime.consecutive_losses)}
              danger={
                riskStatus.runtime.consecutive_losses >=
                riskStatus.config.max_consecutive_losses
              }
            />
            <LiveMetric
              label="Gerçek Emir"
              value="KİLİTLİ"
            />
          </div>
        )}

        {riskConfig && (
          <>
            <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
              <RiskNumber
                label="Max Marjin"
                value={riskConfig.max_margin_per_trade_usd}
                onChange={(value) =>
                  patchRiskConfig({ max_margin_per_trade_usd: value })
                }
              />
              <RiskNumber
                label="Max Notional"
                value={riskConfig.max_notional_usd}
                onChange={(value) =>
                  patchRiskConfig({ max_notional_usd: value })
                }
              />
              <RiskNumber
                label="Max Kaldıraç"
                value={riskConfig.max_leverage}
                onChange={(value) =>
                  patchRiskConfig({ max_leverage: value })
                }
              />
              <RiskNumber
                label="Max Pozisyon"
                value={riskConfig.max_open_positions}
                onChange={(value) =>
                  patchRiskConfig({ max_open_positions: value })
                }
              />
              <RiskNumber
                label="Günlük Zarar"
                value={riskConfig.daily_loss_limit_usd}
                onChange={(value) =>
                  patchRiskConfig({ daily_loss_limit_usd: value })
                }
              />
              <RiskNumber
                label="Ardışık Zarar"
                value={riskConfig.max_consecutive_losses}
                onChange={(value) =>
                  patchRiskConfig({ max_consecutive_losses: value })
                }
              />
              <RiskNumber
                label="Cooldown sn"
                value={riskConfig.cooldown_seconds}
                onChange={(value) =>
                  patchRiskConfig({ cooldown_seconds: value })
                }
              />
              <RiskNumber
                label="Max Spread %"
                value={riskConfig.max_spread_percent}
                step={0.01}
                onChange={(value) =>
                  patchRiskConfig({ max_spread_percent: value })
                }
              />
              <RiskNumber
                label="Max Slippage %"
                value={riskConfig.max_slippage_percent}
                step={0.01}
                onChange={(value) =>
                  patchRiskConfig({ max_slippage_percent: value })
                }
              />
            </div>

            <button
              type="button"
              disabled={riskLoading}
              onClick={() => void saveRiskConfig()}
              className="mt-4 rounded-xl bg-orange-500 px-5 py-3 font-bold text-black"
            >
              Risk Limitlerini Kaydet
            </button>
          </>
        )}

        <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-[1fr_1fr]">
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <h4 className="font-bold">Emir Öncesi Simülasyon</h4>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <RiskInput label="Marjin USD" value={riskMargin} onChange={setRiskMargin} />
              <RiskInput label="Kaldıraç" value={riskLeverage} onChange={setRiskLeverage} />
              <RiskInput label="SL %" value={riskStopLoss} onChange={setRiskStopLoss} />
              <RiskInput label="TP %" value={riskTakeProfit} onChange={setRiskTakeProfit} />
              <RiskInput label="Emir Fiyatı" value={riskRequestedPrice} onChange={setRiskRequestedPrice} />
              <RiskInput label="Mark Fiyatı" value={riskMarkPrice} onChange={setRiskMarkPrice} />
              <RiskInput label="Best Bid" value={riskBestBid} onChange={setRiskBestBid} />
              <RiskInput label="Best Ask" value={riskBestAsk} onChange={setRiskBestAsk} />
            </div>
            <button
              type="button"
              disabled={riskLoading}
              onClick={() => void checkRiskPreflight()}
              className="mt-4 w-full rounded-xl bg-cyan-500 py-3 font-bold text-black"
            >
              Güvenlik Kontrolü Yap
            </button>
          </div>

          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <h4 className="font-bold">Preflight Sonucu</h4>
            {!preflight && (
              <p className="mt-3 text-sm text-slate-400">
                Henüz kontrol yapılmadı.
              </p>
            )}
            {preflight && (
              <div className="mt-3 space-y-3">
                <div
                  className={`rounded-xl p-3 font-bold ${
                    preflight.decision === "REJECT"
                      ? "bg-red-500/10 text-red-300"
                      : "bg-green-500/10 text-green-300"
                  }`}
                >
                  {preflight.decision}
                </div>
                <Row label="Notional" value={`$${preflight.notional_usd.toFixed(4)}`} />
                <Row label="Spread" value={preflight.spread_percent === null ? "-" : `%${preflight.spread_percent}`} />
                <Row label="Slippage" value={preflight.slippage_percent === null ? "-" : `%${preflight.slippage_percent}`} />
                {preflight.blockers.map((item, index) => (
                  <div key={`b-${index}`} className="rounded-xl bg-red-500/10 p-3 text-sm text-red-200">
                    {item}
                  </div>
                ))}
                {preflight.warnings.map((item, index) => (
                  <div key={`w-${index}`} className="rounded-xl bg-yellow-500/10 p-3 text-sm text-yellow-200">
                    {item}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {riskMessage && (
          <div className="mt-4 rounded-xl border border-white/10 bg-white/5 p-3 text-sm">
            {riskMessage}
          </div>
        )}
      </section>


      <section className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
        <LivePositions snapshot={snapshot} />
        <LiveOpenOrders snapshot={snapshot} />
      </section>


      <section className="rounded-3xl border border-red-400/25 bg-[#070b1f] p-6">
        <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
          <div>
            <h3 className="text-xl font-bold text-red-200">
              Manuel Canlı Emir — Aşama 3
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Tek bir Gate.io USDT futures IOC limit emri gönderir. Varsayılan
              olarak iki ayrı backend kilidi kapalıdır.
            </p>
          </div>
          <div className="rounded-xl border border-red-400/20 bg-red-500/10 px-4 py-2 text-sm">
            LIVE: {String(Boolean(liveCapabilities?.live_trading_enabled))} ·
            MANUAL: {String(Boolean(liveCapabilities?.manual_live_orders_enabled))}
          </div>
        </div>

        <div className="mt-4 rounded-2xl border border-yellow-400/20 bg-yellow-500/10 p-4 text-sm text-yellow-100">
          Koruyucu TP/SL henüz borsa tarafına otomatik yerleştirilmez. Bu ekran
          yalnızca minimum kontratla tek manuel doğrulama emri içindir.
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <div className="grid grid-cols-2 gap-3">
              <RiskInput label="Contract" value={liveContract} onChange={setLiveContract} type="text" />
              <RiskInput label="Kontrat Adedi" value={liveContracts} onChange={setLiveContracts} />
              <RiskInput label="Beklenen Kaldıraç" value={liveExpectedLeverage} onChange={setLiveExpectedLeverage} />
              <RiskInput label="Max Slippage %" value={liveMaxSlippage} onChange={setLiveMaxSlippage} />
              <RiskInput label="SL %" value={liveSl} onChange={setLiveSl} />
              <RiskInput label="TP %" value={liveTp} onChange={setLiveTp} />
            </div>

            <button
              type="button"
              disabled={liveOrderLoading}
              onClick={() => void previewLiveOrder()}
              className="mt-4 w-full rounded-xl bg-cyan-500 py-3 font-bold text-black"
            >
              1. Canlı Emir Önizlemesi
            </button>

            <input
              value={liveAcknowledgement}
              onChange={(event) => setLiveAcknowledgement(event.target.value)}
              placeholder="I UNDERSTAND LIVE ORDER RISK"
              className="mt-3 w-full rounded-xl border border-white/10 bg-black/30 px-4 py-3 outline-none"
            />

            <button
              type="button"
              disabled={liveOrderLoading}
              onClick={() => void armLiveOrder()}
              className="mt-3 w-full rounded-xl bg-orange-500 py-3 font-bold text-black"
            >
              2. Emri ARM Et
            </button>
          </div>

          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <h4 className="font-bold">Canlı Emir Son Kontrolü</h4>

            {livePreview && (
              <div className="mt-3 space-y-2">
                <Row label="Karar" value={livePreview.risk?.decision || "-"} />
                <Row label="Contract" value={livePreview.prepared_order?.contract || "-"} />
                <Row label="Signed Size" value={livePreview.prepared_order?.size ?? "-"} />
                <Row label="IOC Limit" value={livePreview.market?.limit_price || "-"} />
                <Row label="Tahmini Notional" value={`$${Number(livePreview.estimated_notional_usd || 0).toFixed(4)}`} />
                <Row label="Tahmini Marjin" value={`$${Number(livePreview.estimated_margin_usd || 0).toFixed(4)}`} />
                {(livePreview.risk?.blockers || []).map((item: string, index: number) => (
                  <div key={index} className="rounded-xl bg-red-500/10 p-3 text-sm text-red-200">
                    {item}
                  </div>
                ))}
              </div>
            )}

            {liveArm && (
              <div className="mt-4 rounded-xl border border-orange-400/20 bg-orange-500/10 p-3">
                <p className="text-xs text-slate-300">Tek kullanımlık kod</p>
                <strong className="text-2xl tracking-[0.2em]">
                  {liveArm.confirmation_code}
                </strong>
              </div>
            )}

            <input
              value={liveConfirmationCode}
              onChange={(event) => setLiveConfirmationCode(event.target.value)}
              placeholder="6 haneli onay kodu"
              className="mt-3 w-full rounded-xl border border-white/10 bg-black/30 px-4 py-3 outline-none"
            />
            <input
              value={liveFinalConfirmation}
              onChange={(event) => setLiveFinalConfirmation(event.target.value)}
              placeholder="EXECUTE ONE LIVE ORDER"
              className="mt-3 w-full rounded-xl border border-white/10 bg-black/30 px-4 py-3 outline-none"
            />

            <button
              type="button"
              disabled={liveOrderLoading || !liveArm}
              onClick={() => void executeLiveOrder()}
              className="mt-3 w-full rounded-xl bg-red-600 py-3 font-black hover:bg-red-500 disabled:opacity-40"
            >
              3. TEK CANLI EMRİ GÖNDER
            </button>

            {liveExecuteResult && (
              <pre className="mt-3 max-h-72 overflow-auto rounded-xl bg-black/40 p-3 text-xs">
                {JSON.stringify(liveExecuteResult, null, 2)}
              </pre>
            )}
          </div>
        </div>

        {liveOrderMessage && (
          <div className="mt-4 rounded-xl border border-white/10 bg-white/5 p-3 text-sm">
            {liveOrderMessage}
          </div>
        )}
      </section>


      <section className="grid grid-cols-1 gap-6 2xl:grid-cols-[420px_1fr]">
        <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
          <div className="mb-4 flex items-center gap-2">
            <Send size={19} className="text-emerald-300" />
            <h3 className="text-xl font-bold">Paper Order</h3>
          </div>

          <p className="mb-4 text-sm text-slate-400">
            Bu form mevcut sanal emir motorunu kullanır; Gate.io canlı hesabına
            emir göndermez.
          </p>

          <div className="space-y-3">
            <input
              className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 uppercase outline-none focus:border-cyan-400"
              value={symbol}
              onChange={(event) =>
                setSymbol(event.target.value.toUpperCase())
              }
            />

            <select
              className="w-full rounded-xl border border-white/10 bg-[#0b1024] px-4 py-3 outline-none focus:border-cyan-400"
              value={side}
              onChange={(event) =>
                setSide(event.target.value as "BUY" | "SELL")
              }
            >
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
            </select>

            <input
              className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 outline-none focus:border-cyan-400"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
              type="number"
              min="0"
            />

            <input
              className="w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 outline-none focus:border-cyan-400"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              type="number"
              min="0"
            />

            <button
              type="button"
              onClick={() => void submitTrade()}
              className={`flex w-full items-center justify-center gap-2 rounded-xl py-3 font-bold text-black ${
                side === "BUY"
                  ? "bg-green-500 hover:bg-green-400"
                  : "bg-red-500 hover:bg-red-400"
              }`}
            >
              <Send size={18} />
              Paper {side}
            </button>
          </div>
        </div>

        <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
          <h3 className="mb-4 text-xl font-bold">Paper Execution Result</h3>

          {!result && (
            <p className="text-slate-400">
              Henüz paper emir gönderilmedi.
            </p>
          )}

          {result?.error && (
            <div className="rounded-2xl border border-red-400/20 bg-red-500/10 p-4 text-red-300">
              {String(result.error)}
            </div>
          )}

          {result?.message && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-green-400/20 bg-green-500/10 p-4 text-green-300">
                {result.message}
              </div>

              {result.order && (
                <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <Row label="Order ID" value={`#${result.order.id}`} />
                  <Row label="Symbol" value={result.order.symbol} />
                  <Row label="Side" value={result.order.side} />
                  <Row label="Price" value={`$${result.order.price}`} />
                  <Row label="Quantity" value={result.order.quantity} />
                  <Row label="Value" value={`$${result.order.value}`} />
                  <Row label="Status" value={result.order.status} />
                </div>
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}


function RiskNumber({
  label,
  value,
  onChange,
  step = 1,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  step?: number;
}) {
  return (
    <label className="rounded-xl border border-white/10 bg-black/20 p-3">
      <span className="block text-xs text-slate-400">{label}</span>
      <input
        type="number"
        value={value}
        step={step}
        min="0"
        onChange={(event) => onChange(Number(event.target.value))}
        className="mt-2 w-full bg-transparent font-bold outline-none"
      />
    </label>
  );
}

function RiskInput({
  label,
  value,
  onChange,
  type = "number",
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "number";
}) {
  return (
    <label className="rounded-xl border border-white/10 bg-black/20 p-3">
      <span className="block text-xs text-slate-400">{label}</span>
      <input
        type={type}
        value={value}
        inputMode={type === "number" ? "decimal" : "text"}
        onChange={(event) => onChange(event.target.value)}
        className="mt-2 w-full bg-transparent font-bold outline-none"
      />
    </label>
  );
}

function LivePositions({
  snapshot,
}: {
  snapshot: GateLiveSnapshot | null;
}) {
  const positions = snapshot?.positions || [];

  return (
    <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
      <div className="mb-4 flex items-center gap-2">
        <Wallet size={19} className="text-cyan-300" />
        <h3 className="text-xl font-bold">Canlı Açık Pozisyonlar</h3>
      </div>

      {positions.length === 0 ? (
        <p className="text-slate-400">
          Açık canlı futures pozisyonu bulunmuyor.
        </p>
      ) : (
        <div className="space-y-3">
          {positions.map((position, index) => (
            <div
              key={`${position.contract || "position"}-${index}`}
              className="rounded-2xl border border-white/10 bg-white/5 p-4"
            >
              <div className="flex justify-between gap-3">
                <strong>{position.contract || "-"}</strong>
                <span
                  className={
                    Number(position.size || 0) >= 0
                      ? "text-green-400"
                      : "text-red-400"
                  }
                >
                  Size {String(position.size ?? "-")}
                </span>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                <Row
                  label="Entry"
                  value={String(position.entry_price ?? "-")}
                />
                <Row
                  label="Mark"
                  value={String(position.mark_price ?? "-")}
                />
                <Row
                  label="Leverage"
                  value={`${String(position.leverage ?? "-")}x`}
                />
                <Row
                  label="Liquidation"
                  value={String(position.liquidation_price ?? "-")}
                />
                <Row
                  label="Open PnL"
                  value={String(position.unrealised_pnl ?? "-")}
                />
                <Row
                  label="Mode"
                  value={String(position.mode ?? "-")}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function LiveOpenOrders({
  snapshot,
}: {
  snapshot: GateLiveSnapshot | null;
}) {
  const orders = snapshot?.open_orders || [];

  return (
    <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
      <div className="mb-4 flex items-center gap-2">
        <Activity size={19} className="text-violet-300" />
        <h3 className="text-xl font-bold">Canlı Açık Emirler</h3>
      </div>

      {orders.length === 0 ? (
        <p className="text-slate-400">
          Bekleyen canlı futures emri bulunmuyor.
        </p>
      ) : (
        <div className="space-y-3">
          {orders.map((order, index) => (
            <div
              key={String(order.id ?? index)}
              className="rounded-2xl border border-white/10 bg-white/5 p-4"
            >
              <Row label="Contract" value={String(order.contract ?? "-")} />
              <Row label="Size" value={String(order.size ?? "-")} />
              <Row label="Price" value={String(order.price ?? "-")} />
              <Row label="Left" value={String(order.left ?? "-")} />
              <Row label="Status" value={String(order.status ?? "-")} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function LiveMetric({
  label,
  value,
  danger = false,
}: {
  label: string;
  value: string;
  danger?: boolean;
}) {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <span className="text-xs text-slate-400">{label}</span>
      <strong
        className={`mt-2 block break-words ${
          danger ? "text-red-400" : "text-white"
        }`}
      >
        {value}
      </strong>
    </div>
  );
}

function Row({
  label,
  value,
}: {
  label: string;
  value: string | number;
}) {
  return (
    <div className="flex justify-between gap-3 border-b border-white/10 py-2 text-sm last:border-b-0">
      <span className="text-slate-400">{label}</span>
      <span className="break-all text-right font-semibold">{value}</span>
    </div>
  );
}

function money(value: unknown): string {
  const numeric = Number(value || 0);

  if (!Number.isFinite(numeric)) {
    return "-";
  }

  return `${numeric >= 0 ? "" : "-"}$${Math.abs(numeric).toFixed(4)}`;
}

function extractErrorMessage(error: unknown): string {
  const anyError = error as any;
  const detail = anyError?.response?.data?.detail;

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    return detail
      .map((item: any) => item?.msg || "Geçersiz alan.")
      .join(" | ");
  }

  return anyError?.message || "İşlem başarısız oldu.";
}
