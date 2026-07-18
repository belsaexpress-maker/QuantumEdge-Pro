import {
  Bot,
  Brain,
  ChevronDown,
  RefreshCcw,
  Radio,
  ShieldCheck,
  UserCircle,
} from "lucide-react";

export default function BrandHeader({
  onRefresh,
  user,
  isLoggedIn,
}: {
  onRefresh?: () => void;
  user?: any;
  isLoggedIn?: boolean;
}) {
  return (
    <div className="quantum-header-shell">
      <div className="quantum-header-grid" />
      <div className="quantum-header-beam" />

      <div className="relative z-10 flex flex-col gap-6 xl:flex-row xl:items-center xl:justify-between">
        <div className="flex items-center gap-5">
          <div className="quantum-logo-orbit">
            <span className="quantum-logo-ring quantum-logo-ring-one" />
            <span className="quantum-logo-ring quantum-logo-ring-two" />
            <span className="quantum-logo-line" />
            <strong>Q</strong>
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="quantum-logo-text text-4xl font-black tracking-wider md:text-6xl">
                QUANTUM
              </h1>

              <span className="quantum-pro-badge">PRO</span>
            </div>

            <h2 className="quantum-gold-text mt-[-4px] text-4xl font-black tracking-[0.18em] md:text-6xl">
              EDGE
            </h2>

            <p className="quantum-tagline">
              AI <span>•</span> TRADING <span>•</span> INTELLIGENCE
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:min-w-[520px]">
          <StatusBox icon={<Radio size={24} />} title="GATE.IO" value="LIVE" />
          <StatusBox icon={<Brain size={24} />} title="AI ENGINE" value="ACTIVE" />
          <StatusBox icon={<Bot size={24} />} title="BOT ENGINE" value="READY" />
        </div>
      </div>

      <div className="relative z-10 mt-5 flex flex-col justify-between gap-3 border-t border-cyan-400/20 pt-4 md:flex-row md:items-center">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Badge icon={<ShieldCheck size={16} />} text="Risk Control Active" />
          <Badge icon={<Brain size={16} />} text="Quantum AI Online" />
          <Badge icon={<Radio size={16} />} text="Real-Time Market Data" />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button onClick={onRefresh} className="quantum-refresh-button">
            <RefreshCcw size={16} />
            Refresh
          </button>

          <div className="quantum-user-chip">
            <UserCircle size={22} className="text-cyan-300" />
            <div>
              <p>{isLoggedIn ? "PRO ACCOUNT" : "GUEST MODE"}</p>
              <strong>{isLoggedIn ? user?.email || "Quantum Edge" : "Quantum Edge"}</strong>
            </div>
            <ChevronDown size={16} className="text-slate-400" />
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusBox({
  icon,
  title,
  value,
}: {
  icon: React.ReactNode;
  title: string;
  value: string;
}) {
  return (
    <div className="quantum-status-box">
      <div className="quantum-status-icon">{icon}</div>
      <div>
        <p>{title}</p>
        <span>● {value}</span>
      </div>
    </div>
  );
}

function Badge({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <span className="quantum-live-badge">
      {icon}
      {text}
    </span>
  );
}
