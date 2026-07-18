import { useEffect, useMemo, useState } from "react";
import { Bot, Play, RefreshCcw, Square, XCircle, Save } from "lucide-react";
import TradingViewWidget from "../components/TradingViewWidget";
import { getPineBots } from "../services/pineBotLabService";
import {
  closeStrategyBotPosition,
  restartStrategyBot,
  startStrategyBot,
  stopStrategyBot,
  type StrategyBot,
  type StrategyBotConfig,
} from "../services/strategyLabService";
import "./PineBotLabPage.css";

const base: StrategyBotConfig = {
  amount_usd: 15,
  leverage: 3,
  tp_percent: 1,
  sl_percent: 2,
  symbol_mode: "AUTO",
  scan_interval_seconds: 5,
  execution_mode: "PAPER",
  coin_cooldown_seconds: 180,
  recent_coin_limit: 6,
};

export default function PineBotLabPage() {
  const [bots,setBots]=useState<StrategyBot[]>([]);
  const [drafts,setDrafts]=useState<Record<string,StrategyBotConfig>>({});
  const [busy,setBusy]=useState<string|null>(null);
  const [error,setError]=useState("");

  async function load(){
    try{
      const rows=await getPineBots();
      setBots(rows);
      setDrafts(cur=>{
        const next={...cur};
        rows.forEach(b=>next[b.id] ||= {
          ...base,
          amount_usd:b.amount_usd || 15,
          leverage:b.leverage || 3,
          tp_percent:b.tp_percent || 1,
          sl_percent:b.sl_percent || 2,
          symbol_mode:b.position?.contract || b.last_contract || "AUTO",
          execution_mode:b.execution_mode || "PAPER",
        });
        return next;
      });
      setError("");
    }catch(e:any){setError(e?.response?.data?.detail||e?.message||"Yükleme hatası")}
  }

  useEffect(()=>{void load();const t=setInterval(()=>void load(),4000);return()=>clearInterval(t)},[]);

  function patch(id:string,p:Partial<StrategyBotConfig>){setDrafts(c=>({...c,[id]:{...(c[id]||base),...p}}))}

  async function start(b:StrategyBot){setBusy(b.id);try{await startStrategyBot(b.id,drafts[b.id]||base);await load()}catch(e:any){setError(e?.response?.data?.detail||e?.message)}finally{setBusy(null)}}
  async function apply(b:StrategyBot){setBusy(b.id);try{await restartStrategyBot(b.id,drafts[b.id]||base);await load()}catch(e:any){setError(e?.response?.data?.detail||e?.message)}finally{setBusy(null)}}
  async function stop(b:StrategyBot){setBusy(b.id);try{await stopStrategyBot(b.id);await load()}catch(e:any){setError(e?.response?.data?.detail||e?.message)}finally{setBusy(null)}}
  async function close(b:StrategyBot){setBusy(b.id);try{await closeStrategyBotPosition(b.id);await load()}catch(e:any){setError(e?.response?.data?.detail||e?.message)}finally{setBusy(null)}}

  const running=useMemo(()=>bots.filter(b=>b.status==="running").length,[bots]);
  const totalPnl=useMemo(()=>bots.reduce((s,b)=>s+Number(b.realized_pnl||0)+Number(b.position?.unrealized_pnl||0),0),[bots]);

  return <div className="pine-lab-page">
    <header className="pine-lab-header">
      <div><span>PINE BOT LAB PRO</span><h2>5 Pine Stratejisi · TradingView + Gate Kontrolleri</h2><p>Her bot için coin, tutar, kaldıraç, TP/SL, PAPER/LIVE ve manuel kapatma.</p></div>
      <button onClick={()=>void load()}><RefreshCcw size={17}/> Yenile</button>
    </header>

    <div className="pine-lab-summary">
      <div><small>Toplam Bot</small><strong>{bots.length}</strong></div>
      <div><small>Çalışan</small><strong>{running}</strong></div>
      <div><small>Toplam PnL</small><strong className={totalPnl>=0?"positive":"negative"}>{totalPnl>=0?"+":""}${totalPnl.toFixed(4)}</strong></div>
      <div><small>Grafik</small><strong>TradingView · Gate.io</strong></div>
    </div>

    {error&&<div className="pine-lab-error">{error}</div>}

    <section className="pine-bot-list">
      {bots.map(bot=>{
        const d=drafts[bot.id]||base;
        const p=bot.position;
        const chartSymbol=(p?.contract || d.symbol_mode || "BTC_USDT").replace("_","");
        return <article className="pine-bot-card" key={bot.id}>
          <div className="pine-card-head">
            <div className="pine-title"><span><Bot size={19}/></span><div><h3>{bot.name}</h3><small>{bot.strategy_type}</small></div></div>
            <b className={bot.status==="running"?"run":"stop"}>{bot.status==="running"?"ÇALIŞIYOR":"DURDU"}</b>
          </div>
          <p className="pine-desc">{bot.description}</p>

          <div style={{height:430,overflow:"hidden",borderRadius:16,margin:"14px 0"}}>
            <TradingViewWidget symbol={chartSymbol}/>
          </div>

          <div className="pine-metrics pine-metrics-primary">
            <Metric label="Coin" value={(p?.contract||d.symbol_mode||"-").replace("_","/")}/>
            <Metric label="Yön" value={p?.side||"WAIT"}/>
            <Metric label="Giriş" value={p?fmt(p.entry_price):"-"}/>
            <Metric label="Güncel" value={p?fmt(p.current_price):"-"}/>
            <Metric label="Açık PnL" value={p?`${p.unrealized_pnl>=0?"+":""}$${p.unrealized_pnl.toFixed(6)}`:"$0.000000"} tone={p?.unrealized_pnl>=0?"positive":"negative"}/>
            <Metric label="ROI" value={p?`${p.roi_percent>=0?"+":""}${p.roi_percent.toFixed(2)}%`:"0.00%"}/>
          </div>

          <div className="pine-control-grid">
            <Text label="Coin / AUTO" value={d.symbol_mode} onChange={v=>patch(bot.id,{symbol_mode:v.toUpperCase()})}/>
            <Num label="Tutar USDT" value={d.amount_usd} onChange={v=>patch(bot.id,{amount_usd:v})}/>
            <Num label="Kaldıraç" value={d.leverage} onChange={v=>patch(bot.id,{leverage:v})}/>
            <Num label="TP %" value={d.tp_percent} step={0.05} onChange={v=>patch(bot.id,{tp_percent:v})}/>
            <Num label="SL %" value={d.sl_percent} step={0.05} onChange={v=>patch(bot.id,{sl_percent:v})}/>
            <label className="pine-field"><small>Emir Modu</small><select value={d.execution_mode} onChange={e=>patch(bot.id,{execution_mode:e.target.value as "PAPER"|"LIVE"})}><option>PAPER</option><option>LIVE</option></select></label>
          </div>

          <div className="pine-actions">
            {bot.status==="running"?<>
              <button onClick={()=>void apply(bot)} disabled={busy===bot.id}><Save size={16}/> Ayarları Uygula</button>
              <button onClick={()=>void stop(bot)} disabled={busy===bot.id}><Square size={16}/> Durdur</button>
              {p&&<button className="danger" onClick={()=>void close(bot)} disabled={busy===bot.id}><XCircle size={16}/> Manuel Kapat</button>}
            </>:<button className="primary" onClick={()=>void start(bot)} disabled={busy===bot.id}><Play size={16}/> Başlat</button>}
          </div>
        </article>
      })}
    </section>
  </div>
}
function Metric({label,value,tone="neutral"}:{label:string;value:string;tone?:"positive"|"negative"|"neutral"}){return <div className={`pine-metric ${tone}`}><small>{label}</small><strong>{value}</strong></div>}
function Text({label,value,onChange}:{label:string;value:string;onChange:(v:string)=>void}){return <label className="pine-field"><small>{label}</small><input value={value} onChange={e=>onChange(e.target.value)}/></label>}
function Num({label,value,onChange,step=1}:{label:string;value:number;onChange:(v:number)=>void;step?:number}){return <label className="pine-field"><small>{label}</small><input type="number" step={step} value={value} onChange={e=>onChange(Number(e.target.value))}/></label>}
function fmt(v:number){return v>=1000?v.toLocaleString("en-US",{maximumFractionDigits:2}):v.toFixed(8)}
