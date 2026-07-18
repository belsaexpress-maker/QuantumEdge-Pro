import { useEffect, useState } from "react";
import {
  AlertTriangle,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import {
  armLiveClose,
  cancelLiveOrders,
  createLiveProtection,
  emergencyFlattenLive,
  executeLiveClose,
  getLiveAudit,
  getLiveCoreReadiness,
  previewLiveClose,
  syncLiveCore,
} from "../services/tradingService";

export default function LiveCorePage() {
  const [readiness, setReadiness] = useState<any>(null);
  const [snapshot, setSnapshot] = useState<any>(null);
  const [audit, setAudit] = useState<any[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const [contract, setContract] = useState("BTC_USDT");
  const [tp, setTp] = useState("1");
  const [sl, setSl] = useState("2");
  const [slippage, setSlippage] = useState("0.20");

  const [closePreview, setClosePreview] = useState<any>(null);
  const [closeArm, setCloseArm] = useState<any>(null);
  const [closeAck, setCloseAck] = useState("");
  const [closeCode, setCloseCode] = useState("");
  const [closeFinal, setCloseFinal] = useState("");

  useEffect(() => {
    void refreshAll();
  }, []);

  async function refreshAll() {
    setBusy(true);
    setMessage("");
    try {
      const [r, s, a] = await Promise.all([
        getLiveCoreReadiness(),
        syncLiveCore(),
        getLiveAudit(50),
      ]);
      setReadiness(r);
      setSnapshot(s.snapshot);
      setAudit(a.events || []);
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function protect() {
    setBusy(true);
    try {
      const result = await createLiveProtection({
        contract,
        take_profit_percent: Number(tp),
        stop_loss_percent: Number(sl),
      });
      setMessage(`TP/SL oluşturuldu: ${JSON.stringify(result)}`);
      await refreshAll();
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function previewClose() {
    setBusy(true);
    try {
      setClosePreview(
        await previewLiveClose({
          contract,
          max_slippage_percent: Number(slippage),
        }),
      );
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function armClose() {
    setBusy(true);
    try {
      const result = await armLiveClose({
        contract,
        max_slippage_percent: Number(slippage),
        acknowledgement: closeAck,
      });
      setCloseArm(result);
      setCloseCode(result.confirmation_code || "");
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function executeCloseNow() {
    if (!closeArm?.arm_token) return;
    setBusy(true);
    try {
      const result = await executeLiveClose({
        arm_token: closeArm.arm_token,
        confirmation_code: closeCode,
        final_confirmation: closeFinal,
      });
      setMessage(`Pozisyon kapatma gönderildi: ${JSON.stringify(result)}`);
      setCloseArm(null);
      await refreshAll();
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function cancelAll() {
    const confirmation = window.prompt(
      "Tüm açık emirleri iptal etmek için CANCEL LIVE ORDERS yaz:"
    );
    if (!confirmation) return;
    setBusy(true);
    try {
      await cancelLiveOrders({ confirmation });
      setMessage("Açık normal ve tetik emirlerin iptal talebi gönderildi.");
      await refreshAll();
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  async function flattenAll() {
    const confirmation = window.prompt(
      "Tüm açık pozisyonları kapatmak için EMERGENCY FLATTEN ALL yaz:"
    );
    if (!confirmation) return;
    setBusy(true);
    try {
      const result = await emergencyFlattenLive({
        confirmation,
        max_slippage_percent: Number(slippage),
      });
      setMessage(`Emergency sonuç: ${JSON.stringify(result)}`);
      await refreshAll();
    } catch (error: any) {
      setMessage(error?.response?.data?.detail || error?.message || "Hata");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-red-400/20 bg-[#070b1f] p-6">
        <div className="flex flex-col justify-between gap-4 xl:flex-row xl:items-center">
          <div>
            <span className="text-xs font-black tracking-[0.18em] text-red-300">
              QUANTUMEDGE LIVE CONTROL
            </span>
            <h2 className="mt-2 text-3xl font-black">Gate.io Live Core</h2>
            <p className="mt-2 text-slate-400">
              Canlı açılış, koruyucu emir, reduce-only kapatma, senkronizasyon
              ve acil durdurma merkezi.
            </p>
          </div>
          <button
            disabled={busy}
            onClick={() => void refreshAll()}
            className="flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-3 font-bold text-black"
          >
            <RefreshCcw size={18} className={busy ? "animate-spin" : ""} />
            Senkronize Et
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {[
          ["Live", readiness?.live_trading_enabled],
          ["Manual Open", readiness?.manual_open_enabled],
          ["Manual Close", readiness?.manual_close_enabled],
          ["TP/SL", readiness?.protective_orders_enabled],
          ["Emergency", readiness?.emergency_actions_enabled],
          ["Auto Bot", readiness?.automatic_bot_live_enabled],
        ].map(([label, enabled]) => (
          <div key={String(label)} className="rounded-2xl border border-white/10 bg-[#070b1f] p-4">
            <span className="text-xs text-slate-400">{String(label)}</span>
            <strong className={`mt-2 block ${enabled ? "text-green-400" : "text-red-400"}`}>
              {enabled ? "AÇIK" : "KİLİTLİ"}
            </strong>
          </div>
        ))}
      </div>

      <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
          <h3 className="text-xl font-bold">Pozisyon Koruması</h3>
          <p className="mt-1 text-sm text-slate-400">
            Açık pozisyona borsa tarafında reduce-only TP ve SL tetik emirleri kurar.
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Input label="Contract" value={contract} set={setContract} />
            <Input label="Max Slippage %" value={slippage} set={setSlippage} />
            <Input label="TP %" value={tp} set={setTp} />
            <Input label="SL %" value={sl} set={setSl} />
          </div>
          <button
            disabled={busy}
            onClick={() => void protect()}
            className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-green-500 py-3 font-black text-black"
          >
            <ShieldCheck size={18} />
            TP/SL KORUMASI KUR
          </button>
        </div>

        <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
          <h3 className="text-xl font-bold">Reduce-Only Güvenli Kapatma</h3>
          <button
            disabled={busy}
            onClick={() => void previewClose()}
            className="mt-4 w-full rounded-xl bg-cyan-500 py-3 font-bold text-black"
          >
            1. Kapatmayı Önizle
          </button>
          <input
            value={closeAck}
            onChange={(e) => setCloseAck(e.target.value)}
            placeholder="I UNDERSTAND REDUCE ONLY CLOSE"
            className="mt-3 w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3"
          />
          <button
            disabled={busy}
            onClick={() => void armClose()}
            className="mt-3 w-full rounded-xl bg-orange-500 py-3 font-bold text-black"
          >
            2. Kapatmayı ARM Et
          </button>
          {closeArm && (
            <div className="mt-3 rounded-xl bg-orange-500/10 p-3">
              Kod: <strong className="text-xl tracking-widest">{closeArm.confirmation_code}</strong>
            </div>
          )}
          <input
            value={closeCode}
            onChange={(e) => setCloseCode(e.target.value)}
            placeholder="Onay kodu"
            className="mt-3 w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3"
          />
          <input
            value={closeFinal}
            onChange={(e) => setCloseFinal(e.target.value)}
            placeholder="CLOSE LIVE POSITION"
            className="mt-3 w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3"
          />
          <button
            disabled={busy || !closeArm}
            onClick={() => void executeCloseNow()}
            className="mt-3 w-full rounded-xl bg-red-600 py-3 font-black disabled:opacity-40"
          >
            3. POZİSYONU KAPAT
          </button>
          {closePreview && (
            <pre className="mt-3 max-h-56 overflow-auto rounded-xl bg-black/30 p-3 text-xs">
              {JSON.stringify(closePreview, null, 2)}
            </pre>
          )}
        </div>
      </section>

      <section className="rounded-3xl border border-red-400/20 bg-red-500/5 p-6">
        <div className="flex items-center gap-3 text-red-300">
          <ShieldAlert />
          <h3 className="text-xl font-black">Acil İşlemler</h3>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          <button
            disabled={busy}
            onClick={() => void cancelAll()}
            className="flex items-center justify-center gap-2 rounded-xl border border-yellow-400/20 bg-yellow-500/10 py-3 font-bold text-yellow-200"
          >
            <XCircle size={18} />
            TÜM AÇIK EMİRLERİ İPTAL ET
          </button>
          <button
            disabled={busy}
            onClick={() => void flattenAll()}
            className="flex items-center justify-center gap-2 rounded-xl bg-red-700 py-3 font-black"
          >
            <AlertTriangle size={18} />
            TÜM POZİSYONLARI ACİL KAPAT
          </button>
        </div>
      </section>

      {message && (
        <div className="rounded-2xl border border-white/10 bg-white/5 p-4 text-sm break-all">
          {message}
        </div>
      )}

      <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <DataPanel title="Canlı Snapshot" value={snapshot} />
        <DataPanel title="Son Audit Olayları" value={audit} />
      </section>
    </div>
  );
}

function Input({
  label,
  value,
  set,
}: {
  label: string;
  value: string;
  set: (value: string) => void;
}) {
  return (
    <label className="rounded-xl border border-white/10 bg-white/5 p-3">
      <span className="block text-xs text-slate-400">{label}</span>
      <input
        value={value}
        onChange={(e) => set(e.target.value)}
        className="mt-2 w-full bg-transparent font-bold outline-none"
      />
    </label>
  );
}

function DataPanel({ title, value }: { title: string; value: any }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-[#070b1f] p-6">
      <h3 className="mb-3 text-xl font-bold">{title}</h3>
      <pre className="max-h-[480px] overflow-auto rounded-xl bg-black/30 p-3 text-xs">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  );
}
