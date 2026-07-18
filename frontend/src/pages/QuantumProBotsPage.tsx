import { useEffect, useMemo, useState } from "react";
import { Play, RefreshCcw, Shield, Square, XCircle } from "lucide-react";
import TradingViewWidget from "../components/TradingViewWidget";
import {
  getQuantumProBots,
  runQuantumProCycle,
  startQuantumProBot,
  stopQuantumProBot,
} from "../services/quantumProBotService";

type Draft = {
  symbol: string;
  amount: number;
  leverage: number;
  tp: number;
  sl: number;
  mode: "PAPER" | "LIVE";
};

export default function QuantumProBotsPage() {
  const [mode, setMode] = useState("PAPER");
  const [templates, setTemplates] = useState<any[]>([]);
  const [running, setRunning] = useState<any[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [target, setTarget] = useState(15);
  const [loss, setLoss] = useState(3);
  const [compound, setCompound] = useState(true);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void load();
    const interval = setInterval(() => void load(), 3000);
    return () => clearInterval(interval);
  }, []);

  async function load() {
    const data = await getQuantumProBots();
    setMode(data.mode || "PAPER");
    setTemplates(data.templates || []);
    setRunning(data.running || []);
    setDrafts((current) => {
      const next = { ...current };
      for (const bot of data.templates || []) {
        next[bot.id] ||= {
          symbol: bot.market === "FUTURES" ? "BTCUSDT" : "ETHUSDT",
          amount: 30,
          leverage: bot.market === "FUTURES" ? 3 : 1,
          tp: Number(bot.tp ?? 0.7),
          sl: Number(bot.sl ?? 0.9),
          mode: "PAPER",
        };
      }
      return next;
    });
  }

  function patch(id: string, values: Partial<Draft>) {
    setDrafts((current) => ({
      ...current,
      [id]: { ...current[id], ...values },
    }));
  }

  async function start(bot: any) {
    const d = drafts[bot.id];
    const result = await startQuantumProBot({
      bot_id: bot.id,
      balance: Number(d.amount),
      target_percent: Number(target),
      max_loss_percent: Number(loss),
      compound,
      execution_mode: d.mode,
      leverage: bot.market === "FUTURES" ? Number(d.leverage) : 1,
      symbol: d.symbol,
      tp_percent: Number(d.tp),
      sl_percent: Number(d.sl),
    } as any);

    setMessage(result.error || `${result.bot?.name || bot.name} başlatıldı.`);
    await load();
  }

  async function stop(id: number) {
    const result = await stopQuantumProBot(id);
    setMessage(result.error || "Bot manuel kapatıldı.");
    await load();
  }

  async function cycle() {
    const result = await runQuantumProCycle();
    setMessage(result.message || "Cycle tamamlandı.");
    await load();
  }

  const totalPnl = useMemo(
    () => running.reduce((sum, bot) => sum + Number(bot.total_pnl || 0), 0),
    [running],
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-4 rounded-3xl border border-white/10 bg-[#070b1f] p-6 xl:flex-row xl:items-center">
        <div>
          <h2 className="text-2xl font-bold">QuantumEdge Pro Bots</h2>
          <p className="mt-1 text-slate-400">
            Her botta canlı TradingView, coin, işlem tutarı, kaldıraç, TP/SL ve Gate.io modu.
          </p>
        </div>
        <div className="flex gap-3">
          <span className="rounded-xl bg-yellow-500/20 px-4 py-3 text-sm font-bold text-yellow-300">Motor: {mode}</span>
          <button onClick={() => void cycle()} className="flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-3 font-bold text-black">
            <RefreshCcw size={18}/> Cycle
          </button>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-4 xl:grid-cols-5">
        <Metric label="Toplam Bot" value={templates.length}/>
        <Metric label="Çalışan" value={running.filter((b) => b.status === "RUNNING").length}/>
        <Metric label="Açık Pozisyon" value={running.filter((b) => b.position_status === "OPEN").length}/>
        <Metric label="Toplam PnL" value={`$${totalPnl.toFixed(4)}`} tone={totalPnl >= 0 ? "positive" : "negative"}/>
        <Metric label="Gate Modu" value="PAPER / LIVE"/>
      </section>

      <section className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {templates.map((bot) => {
          const d = drafts[bot.id] || { symbol:"BTCUSDT", amount:30, leverage:3, tp:bot.tp, sl:bot.sl, mode:"PAPER" };
          const active = running.filter((x) => x.bot_id === bot.id && x.status === "RUNNING");
          return (
            <article key={bot.id} className="rounded-3xl border border-white/10 bg-[#070b1f] p-5">
              <div className="flex items-start justify-between gap-3">
                <div><h3 className="text-xl font-bold">{bot.name}</h3><p className="text-sm text-slate-400">{bot.market} · Risk: {bot.risk}</p></div>
                <Shield className="text-cyan-300"/>
              </div>

              <div className="mt-4 h-[360px] overflow-hidden rounded-2xl">
                <TradingViewWidget symbol={d.symbol}/>
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3">
                <TextField label="Coin" value={d.symbol} onChange={(v)=>patch(bot.id,{symbol:v.toUpperCase()})}/>
                <NumberField label="İşlem Tutarı (USDT)" value={d.amount} onChange={(v)=>patch(bot.id,{amount:v})}/>
                <NumberField label="Kaldıraç" value={bot.market === "SPOT" ? 1 : d.leverage} disabled={bot.market === "SPOT"} onChange={(v)=>patch(bot.id,{leverage:v})}/>
                <NumberField label="TP %" value={d.tp} step={0.05} onChange={(v)=>patch(bot.id,{tp:v})}/>
                <NumberField label="SL %" value={d.sl} step={0.05} onChange={(v)=>patch(bot.id,{sl:v})}/>
                <SelectField label="Emir Modu" value={d.mode} options={["PAPER","LIVE"]} onChange={(v)=>patch(bot.id,{mode:v as Draft["mode"]})}/>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-3">
                <NumberField label="Günlük Hedef %" value={target} onChange={setTarget}/>
                <NumberField label="Maksimum Zarar %" value={loss} onChange={setLoss}/>
              </div>

              <label className="mt-3 flex items-center justify-between rounded-xl border border-white/10 bg-white/5 p-3 text-sm">
                Compound <input type="checkbox" checked={compound} onChange={(e)=>setCompound(e.target.checked)}/>
              </label>

              <button onClick={()=>void start(bot)} className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-green-500 py-3 font-bold text-black">
                <Play size={17}/> Başlat
              </button>

              {active.map((rb) => {
                const pnl = Number(rb.total_pnl || rb.unrealized_pnl || 0);
                return <div key={rb.id} className="mt-4 rounded-2xl border border-white/10 bg-black/25 p-4">
                  <div className="flex items-center justify-between"><b>#{rb.id} {rb.symbol}</b><span className={pnl>=0?"text-emerald-400":"text-red-400"}>{pnl>=0?"+":""}${pnl.toFixed(4)}</span></div>
                  <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
                    <Mini label="Entry" value={format(rb.entry_price)}/><Mini label="Current" value={format(rb.current_price)}/>
                    <Mini label="TP" value={`${rb.tp_percent}%`}/><Mini label="SL" value={`${rb.sl_percent}%`}/>
                    <Mini label="Tutar" value={`$${rb.trade_amount}`}/><Mini label="Kaldıraç" value={`${rb.leverage || 1}x`}/>
                    <Mini label="İşlem" value={rb.trade_count}/><Mini label="Aksiyon" value={rb.last_action}/>
                  </div>
                  <button onClick={()=>void stop(rb.id)} className="mt-3 flex items-center gap-2 rounded-xl bg-red-500/20 px-4 py-2 font-bold text-red-300">
                    <XCircle size={16}/> Manuel Kapat
                  </button>
                </div>
              })}
            </article>
          );
        })}
      </section>

      {message && <div className="rounded-xl border border-white/10 bg-white/5 p-4 text-sm">{message}</div>}
    </div>
  );
}

function Metric({label,value,tone}:{label:string;value:any;tone?:"positive"|"negative"}){return <div className="rounded-2xl border border-white/10 bg-[#070b1f] p-4"><small className="text-slate-400">{label}</small><strong className={`mt-2 block text-xl ${tone==="positive"?"text-emerald-400":tone==="negative"?"text-red-400":""}`}>{value}</strong></div>}
function Mini({label,value}:{label:string;value:any}){return <div className="rounded-xl bg-white/5 p-3"><small className="block text-slate-400">{label}</small><b>{String(value ?? "-")}</b></div>}
function TextField({label,value,onChange}:{label:string;value:string;onChange:(v:string)=>void}){return <label className="rounded-xl border border-white/10 bg-white/5 p-3 text-sm"><span className="block text-slate-400">{label}</span><input className="mt-2 w-full bg-transparent font-bold outline-none" value={value} onChange={(e)=>onChange(e.target.value)}/></label>}
function NumberField({label,value,onChange,step=1,disabled=false}:{label:string;value:number;onChange:(v:number)=>void;step?:number;disabled?:boolean}){return <label className="rounded-xl border border-white/10 bg-white/5 p-3 text-sm"><span className="block text-slate-400">{label}</span><input disabled={disabled} type="number" step={step} className="mt-2 w-full bg-transparent font-bold outline-none disabled:opacity-40" value={value} onChange={(e)=>onChange(Number(e.target.value))}/></label>}
function SelectField({label,value,options,onChange}:{label:string;value:string;options:string[];onChange:(v:string)=>void}){return <label className="rounded-xl border border-white/10 bg-white/5 p-3 text-sm"><span className="block text-slate-400">{label}</span><select className="mt-2 w-full bg-[#0b1024] font-bold" value={value} onChange={(e)=>onChange(e.target.value)}>{options.map(x=><option key={x}>{x}</option>)}</select></label>}
function format(v:any){const n=Number(v||0);return n>=1000?n.toLocaleString("en-US",{maximumFractionDigits:2}):n.toFixed(6)}
