import { Newspaper, Radio } from "lucide-react";

type NewsItem = {
  title: string;
  category: string;
  impact: string;
  sentiment: string;
  source?: string;
};

export default function NewsPanel({ news }: { news: NewsItem[] }) {
  return (
    <div className="dashboard-content-panel">
      <div className="dashboard-content-title">
        <div>
          <span>MARKET FEED</span>
          <h3>Latest News</h3>
        </div>
        <Newspaper size={20} />
      </div>

      <div className="dashboard-news-list">
        {news.slice(0, 6).map((item, index) => (
          <div key={index} className="dashboard-news-row">
            <div className="dashboard-news-icon">
              <Radio size={15} />
            </div>

            <div>
              <div className="dashboard-news-meta">
                <span>{item.category || "MARKET"}</span>
                <small>{item.source || "LIVE FEED"}</small>
              </div>
              <h4>{item.title}</h4>
              <p>
                Impact: {item.impact} · Sentiment: {item.sentiment}
              </p>
            </div>
          </div>
        ))}

        {news.length === 0 && (
          <div className="dashboard-empty-state">
            Haber akışı bekleniyor.
          </div>
        )}
      </div>
    </div>
  );
}
