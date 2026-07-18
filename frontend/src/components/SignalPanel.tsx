import { BrainCircuit, ChevronRight } from "lucide-react";
import type { MarketItem } from "../types/market";

export default function SignalPanel({ items }: { items: MarketItem[] }) {
  return (
    <div className="dashboard-content-panel">
      <div className="dashboard-content-title">
        <div>
          <span>QUANTUM AI</span>
          <h3>Signal Center</h3>
        </div>
        <BrainCircuit size={20} />
      </div>

      <div className="dashboard-signal-list">
        {items.slice(0, 7).map((item) => {
          const change = Number(item.change_24h || 0);
          const signal = String(item.signal || "WAIT").toUpperCase();

          return (
            <div key={item.symbol} className="dashboard-signal-row">
              <div>
                <strong>{item.symbol}</strong>
                <small className={change >= 0 ? "is-positive" : "is-negative"}>
                  {change >= 0 ? "+" : ""}
                  {change.toFixed(2)}%
                </small>
              </div>

              <span className={`dashboard-signal-badge signal-${signal.toLowerCase()}`}>
                {signal}
              </span>

              <ChevronRight size={16} />
            </div>
          );
        })}

        {items.length === 0 && (
          <div className="dashboard-empty-state">AI sinyalleri bekleniyor.</div>
        )}
      </div>
    </div>
  );
}
