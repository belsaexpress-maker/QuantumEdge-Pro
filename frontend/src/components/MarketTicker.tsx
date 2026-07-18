export default function MarketTicker({ market }: { market: any }) {
  const crypto = market?.crypto || [];

  const btc = find(crypto, "BTCUSDT");
  const eth = find(crypto, "ETHUSDT");
  const bnb = find(crypto, "BNBUSDT");
  const sol = find(crypto, "SOLUSDT");
  const items = [btc, eth, bnb, sol].filter(Boolean);

  return (
    <div className="market-ticker-v3">
      <div className="market-ticker-track">
        {items.map((item: any) => (
          <TickerItem key={item.symbol} item={item} />
        ))}

        {items.length === 0 && (
          <div className="market-ticker-empty">
            <span className="dashboard-live-dot" />
            Canlı market verisi bekleniyor...
          </div>
        )}
      </div>
    </div>
  );
}

function TickerItem({ item }: { item: any }) {
  const positive = Number(item.change_24h || 0) >= 0;

  return (
    <div className="market-ticker-item">
      <div>
        <strong>{item.symbol}</strong>
        <small>{item.name}</small>
      </div>

      <div>
        <strong>${formatNumber(item.price)}</strong>
        <small className={positive ? "is-positive" : "is-negative"}>
          {positive ? "▲" : "▼"} {Number(item.change_24h || 0).toFixed(2)}%
        </small>
      </div>
    </div>
  );
}

function find(list: any[], symbol: string) {
  return list.find((item) => item.symbol === symbol);
}

function formatNumber(value: number) {
  if (!value) return "0";
  if (Math.abs(value) < 0.01) return value.toFixed(8);
  if (Math.abs(value) < 1) return value.toFixed(6);

  return Number(value).toLocaleString(undefined, {
    maximumFractionDigits: 2,
  });
}
