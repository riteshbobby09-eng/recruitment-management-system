import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { FileUp, History as HistoryIcon, LayoutDashboard, Settings as SettingsIcon, Users } from "lucide-react";
import { api, type SettingsStatus } from "./api";
import Dashboard from "./pages/Dashboard";
import NewAnalysis from "./pages/NewAnalysis";
import CaseDetail from "./pages/CaseDetail";
import Candidates from "./pages/Candidates";
import History from "./pages/History";
import Settings from "./pages/Settings";
import { JobsProvider } from "./components/jobs";
import { IsAdminContext } from "./components/role";

function useSystemStatus() {
  const [status, setStatus] = useState<SettingsStatus | null>(null);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    let timer: number;
    const poll = () =>
      api.settings()
        .then((s) => { setStatus(s); setOffline(false); timer = window.setTimeout(poll, s.models_loaded ? 30000 : 3000); })
        .catch(() => { setOffline(true); timer = window.setTimeout(poll, 5000); });
    poll();
    return () => window.clearTimeout(timer);
  }, []);
  return { status, offline };
}

function useRole() {
  // undefined = still checking; null = no password gate; otherwise the signed-in login name.
  const [user, setUser] = useState<string | null | undefined>(undefined);
  useEffect(() => { api.whoami().then(setUser); }, []);
  return { known: user !== undefined, isAdmin: user === null || user === "admin" };
}

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/new", label: "Upload JD & Resume", icon: FileUp },
  { to: "/candidates", label: "Candidate reports", icon: Users },
  { to: "/history", label: "Evaluation history", icon: HistoryIcon },
  { to: "/settings", label: "Settings", icon: SettingsIcon, adminOnly: true },
];

export default function App() {
  const { status, offline } = useSystemStatus();
  const role = useRole();
  const nav = NAV.filter((item) => !item.adminOnly || (role.known && role.isAdmin));
  return (
    <IsAdminContext.Provider value={role.known && role.isAdmin}>
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">R</span>
          <span className="nav-text">Recruit Hub<br /><small>JD–Resume Intelligence</small></span>
        </div>
        <nav aria-label="Main">
          {nav.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} title={label}><Icon size={17} aria-hidden="true" /><span className="nav-text">{label}</span></NavLink>
          ))}
        </nav>
        {/* Recruiters see a plain notice only when something needs attention; nothing when all is well. */}
        <div className="system">
          {offline && <Indicator ok={false} label="Service unavailable — please refresh shortly" />}
          {!offline && status && !status.models_loaded && <Indicator ok={false} label="Starting up…" />}
          {!offline && status && !status.llm.key_present && <Indicator ok={false} label="Ask AI unavailable" />}
          {!offline && status && !status.calendar.connected && <Indicator ok={false} label="Interview invites unavailable" />}
        </div>
      </aside>
      <main className="content">
        <JobsProvider>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/new" element={<NewAnalysis modelsLoaded={!!status?.models_loaded} />} />
            <Route path="/candidates" element={<Candidates />} />
            <Route path="/history" element={<History />} />
            <Route path="/cases/:id" element={<CaseDetail status={status} />} />
            <Route path="/settings" element={!role.known ? null : role.isAdmin ? <Settings /> : <Navigate to="/" replace />} />
          </Routes>
        </JobsProvider>
      </main>
    </div>
    </IsAdminContext.Provider>
  );
}

function Indicator({ ok, label }: { ok: boolean; label: string }) {
  return <div className="indicator" title={label}><span className={`dot ${ok ? "dot-ok" : "dot-off"}`} /><span className="nav-text">{label}</span></div>;
}
