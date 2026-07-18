import {
  Bell,
  Bot,
  Brain,
  BookOpen,
  LayoutDashboard,
  LineChart,
  LogIn,
  LogOut,
  Newspaper,
  ScanSearch,
  Settings,
  Shield,
  Sparkles,
  FlaskConical,
  Target,
  TerminalSquare,
  Wallet,
  WalletCards,
  UserCircle,
} from "lucide-react";

export type Page =
  | "dashboard"
  | "markets"
  | "portfolio"
  | "ai"
  | "playbook"
  | "scanner"
  | "opportunities"
  | "intelligence"
  | "paper"
  | "trading"
  | "bots"
  | "quantum_pro"
  | "strategy_lab"
  | "pine_bot_lab"
  | "news"
  | "alerts"
  | "settings"
  | "profile"
  | "login";

function MenuItem({
  icon,
  label,
  active = false,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  active?: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`quantum-menu-item ${active ? "is-active" : ""}`}
    >
      <span className="quantum-menu-icon">{icon}</span>
      <span className="quantum-menu-label">{label}</span>
      <span className="quantum-menu-glow" />
    </button>
  );
}

export default function Sidebar({
  currentPage,
  onPageChange,
  onLogout,
  user,
  isLoggedIn,
}: {
  currentPage: Page;
  onPageChange: (page: Page) => void;
  onLogout: () => void;
  user: any;
  isLoggedIn: boolean;
}) {
  return (
    <aside className="quantum-sidebar">
      <div className="quantum-sidebar-brand">
        <div className="quantum-sidebar-logo">Q</div>
        <div>
          <h1>Quantum Edge</h1>
          <p>Ultimate Trading Platform</p>
        </div>
      </div>

      <nav className="quantum-sidebar-nav">
        <MenuItem icon={<LayoutDashboard size={18} />} label="Dashboard" active={currentPage === "dashboard"} onClick={() => onPageChange("dashboard")} />
        <MenuItem icon={<LineChart size={18} />} label="Markets" active={currentPage === "markets"} onClick={() => onPageChange("markets")} />
        <MenuItem icon={<Wallet size={18} />} label="Portfolio" active={currentPage === "portfolio"} onClick={() => onPageChange("portfolio")} />
        <MenuItem icon={<Brain size={18} />} label="AI Signals" active={currentPage === "ai"} onClick={() => onPageChange("ai")} />
        <MenuItem icon={<BookOpen size={18} />} label="AI Playbook" active={currentPage === "playbook"} onClick={() => onPageChange("playbook")} />
        <MenuItem icon={<ScanSearch size={18} />} label="AI Scanner" active={currentPage === "scanner"} onClick={() => onPageChange("scanner")} />
        <MenuItem icon={<Target size={18} />} label="Opportunities" active={currentPage === "opportunities"} onClick={() => onPageChange("opportunities")} />
        <MenuItem icon={<Sparkles size={18} />} label="Market Intelligence" active={currentPage === "intelligence"} onClick={() => onPageChange("intelligence")} />
        <MenuItem icon={<WalletCards size={18} />} label="Paper Trading" active={currentPage === "paper"} onClick={() => onPageChange("paper")} />
        <MenuItem icon={<TerminalSquare size={18} />} label="Trading Console" active={currentPage === "trading"} onClick={() => onPageChange("trading")} />
        <MenuItem icon={<Bot size={18} />} label="Bots" active={currentPage === "bots"} onClick={() => onPageChange("bots")} />
        <MenuItem icon={<Shield size={18} />} label="Quantum Pro Bots" active={currentPage === "quantum_pro"} onClick={() => onPageChange("quantum_pro")} />
        <MenuItem icon={<FlaskConical size={18} />} label="Strategy Lab" active={currentPage === "strategy_lab"} onClick={() => onPageChange("strategy_lab")} />
        <MenuItem icon={<LineChart size={18} />} label="Pine Bot Lab" active={currentPage === "pine_bot_lab"} onClick={() => onPageChange("pine_bot_lab")} />
        <MenuItem icon={<Newspaper size={18} />} label="News" active={currentPage === "news"} onClick={() => onPageChange("news")} />
        <MenuItem icon={<Bell size={18} />} label="Alerts" active={currentPage === "alerts"} onClick={() => onPageChange("alerts")} />
        <MenuItem icon={<UserCircle size={18} />} label="Profile" active={currentPage === "profile"} onClick={() => onPageChange("profile")} />
        <MenuItem icon={<Settings size={18} />} label="Settings" active={currentPage === "settings"} onClick={() => onPageChange("settings")} />
      </nav>

      <button
        type="button"
        onClick={() => isLoggedIn && onPageChange("profile")}
        className="quantum-sidebar-account w-full text-left"
      >
        <span className={`quantum-status-dot ${isLoggedIn ? "is-online" : ""}`} />
        <div>
          <p>{isLoggedIn ? "Logged in" : "Guest Mode"}</p>
          <h3>{isLoggedIn ? user?.email : "Arayüz herkese açık"}</h3>
          <small>Bot işlemleri ve gerçek emirler için giriş gerekir.</small>
        </div>
      </button>

      {isLoggedIn ? (
        <button onClick={onLogout} className="quantum-auth-button is-logout">
          <LogOut size={18} />
          Çıkış Yap
        </button>
      ) : (
        <button onClick={() => onPageChange("login")} className="quantum-auth-button">
          <LogIn size={18} />
          Giriş Yap
        </button>
      )}
    </aside>
  );
}
