import { Activity, ArrowDownRight, ArrowUpRight } from "lucide-react";
import type { MarketItem } from "../types/market";

export default function MarketCard({ item }: { item: MarketItem }) {
  const positive = Number(item.change_24h || 0) >= 0;

  return (
    <div className="market-v3-card">
      <div className="market-v3-card-top">
        <div className="market-v3-symbol">
          <span>
            <Activity size={17} />
          </span>
          <div>
            <h3>{item.symbol}</h3>
            <p>{item.name}</p>
          </div>
        </div>

        <div className={`market-v3-change ${positive ? "is-positive" : "is-negative"}`}>
          {positive ? <ArrowUpRight size={15} /> : <ArrowDownRight size={15} />}
          {Number(item.change_24h || 0).toFixed(2)}%
        </div>
      </div>

      <div className="market-v3-price">
        ${formatPrice(Number(item.price || 0))}
      </div>

      <div className="market-v3-footer">
        <span>AI SIGNAL</span>
        <strong>{item.signal || "WAIT"}</strong>
      </div>

      <div className="market-v3-glow" />
    </div>
  );
}

function formatPrice(value: number) {
  if (!value) return "0";
  if (Math.abs(value) < 0.01) return value.toFixed(8);
  if (Math.abs(value) < 1) return value.toFixed(6);

  return value.toLocaleString(undefined, {
    maximumFractionDigits: 2,
  });
}
