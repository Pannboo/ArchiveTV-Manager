import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api, ApiError, type Meta } from "./api";
import { MetaContext } from "./ui";
import Dashboard from "./pages/Dashboard";
import Discovery from "./pages/Discovery";
import Review from "./pages/Review";
import Catalogue from "./pages/Catalogue";
import Item from "./pages/Item";
import Channels from "./pages/Channels";
import ChannelPage from "./pages/Channel";
import Schedule from "./pages/Schedule";
import Catchup from "./pages/Catchup";
import Sources from "./pages/Sources";
import Settings from "./pages/Settings";
import Packs from "./pages/Packs";

const NAV: { group?: string; links: [string, string][] }[] = [
  { links: [["/", "Dashboard"]] },
  { group: "Content", links: [["/review", "Review queue"], ["/catalogue", "Catalogue"], ["/discovery", "Discovery sources"], ["/sources", "Playback sources"]] },
  { group: "Broadcast", links: [["/channels", "Channels"], ["/packs", "Channel packs"], ["/schedule", "Schedule"], ["/catchup", "Catch-up"]] },
  { group: "System", links: [["/settings", "Settings"]] },
];

/** Items waiting in the review queue, refreshed every minute. */
function usePendingCount(): number | null {
  const [n, setN] = useState<number | null>(null);
  useEffect(() => {
    const load = () => api.get<{ total: number }>("/media?status=PENDING_REVIEW&limit=1").then((r) => setN(r.total)).catch(() => {});
    load();
    const h = setInterval(load, 60000);
    return () => clearInterval(h);
  }, []);
  return n;
}

function Sidebar({ user, onSignOut }: { user: string; onSignOut: () => void }) {
  const pending = usePendingCount();
  return (
    <aside className="side">
      <NavLink className="brand" to="/">ArchiveTV<small>Manager</small></NavLink>
      <nav aria-label="Main">
        {NAV.map((g, i) => (
          <div key={i}>
            {g.group && <div className="group">{g.group}</div>}
            {g.links.map(([to, name]) => (
              <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "on" : "")}>
                <span>{name}</span>
                {to === "/review" && !!pending && <span className="badge" title="Waiting for review">{pending > 999 ? "999+" : pending}</span>}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="who"><span>{user}</span><button onClick={onSignOut}>Sign out</button></div>
    </aside>
  );
}

function Shell({ user, onSignOut, children }: { user: string; onSignOut: () => void; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  return (
    <div className={`shell${open ? " open" : ""}`}>
      <Sidebar user={user} onSignOut={onSignOut} />
      {open && <div className="scrim" onClick={() => setOpen(false)} aria-hidden="true" />}
      <div>
        <div className="topbar">
          <button onClick={() => setOpen(!open)} aria-label="Menu" aria-expanded={open}>☰</button>
          <b>ArchiveTV</b>
        </div>
        <main>{children}</main>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState<string | null | undefined>(undefined);
  const [meta, setMeta] = useState<Meta | null>(null);

  useEffect(() => {
    api.get<{ user: string }>("/auth/me").then((r) => setUser(r.user)).catch(() => setUser(null));
    const out = () => setUser(null);
    window.addEventListener("atv:unauthorised", out);
    return () => window.removeEventListener("atv:unauthorised", out);
  }, []);
  useEffect(() => {
    if (user) api.get<Meta>("/meta").then(setMeta).catch(() => setMeta(null));
  }, [user]);

  if (user === undefined) return null;
  if (user === null) return <Login onLogin={setUser} />;
  if (!meta) return <p className="muted" style={{ padding: 20 }}>Loading…</p>;

  return (
    <MetaContext.Provider value={meta}>
      <Shell user={user} onSignOut={async () => { await api.post("/auth/logout"); setUser(null); }}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/discovery" element={<Discovery />} />
          <Route path="/review" element={<Review />} />
          <Route path="/catalogue" element={<Catalogue />} />
          <Route path="/items/:id" element={<Item />} />
          <Route path="/channels" element={<Channels />} />
          <Route path="/channels/:id" element={<ChannelPage />} />
          <Route path="/packs" element={<Packs />} />
          <Route path="/schedule" element={<Schedule />} />
          <Route path="/catchup" element={<Catchup />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Shell>
    </MetaContext.Provider>
  );
}

function Login({ onLogin }: { onLogin: (u: string) => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const r = await api.post<{ user: string }>("/auth/login", { username, password });
      onLogin(r.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "sign-in failed");
    }
  };
  return (
    <div className="panel login">
      <h1>ArchiveTV Manager</h1>
      <p className="muted small">Sign in to manage channels, discovery and review.</p>
      {error && <div className="flash error">{error}</div>}
      <form onSubmit={submit}>
        <label>Username<br /><input type="text" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label>
        <label>Password<br /><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required autoFocus /></label>
        <p><button className="primary">Sign in</button></p>
      </form>
    </div>
  );
}
