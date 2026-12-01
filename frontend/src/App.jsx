import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api } from "./api";
import { ChartIcon, ChatIcon, GaugeIcon, LibraryIcon, PromptIcon, PulseIcon } from "./components/Icons";
import AskPage from "./pages/AskPage";
import EvaluationPage from "./pages/EvaluationPage";
import LibraryPage from "./pages/LibraryPage";
import MonitoringPage from "./pages/MonitoringPage";
import PromptsPage from "./pages/PromptsPage";
import SystemPage from "./pages/SystemPage";

const LINKS = [
  { to: "/", label: "Ask", icon: ChatIcon, end: true },
  { to: "/library", label: "Library", icon: LibraryIcon },
  { to: "/evaluation", label: "Evaluation", icon: ChartIcon },
  { to: "/monitoring", label: "Monitoring", icon: GaugeIcon },
  { to: "/prompts", label: "Prompts", icon: PromptIcon },
  { to: "/system", label: "System", icon: PulseIcon },
];

export default function App() {
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    let timer;
    const poll = () => api.status().then((s) => {
      setStatus(s);
      setOffline(false);
      if (["embedder", "reranker", "llm"].some((k) => s[k] === "pending" || s[k] === "loading")) timer = setTimeout(poll, 2500);
    }).catch(() => { setOffline(true); timer = setTimeout(poll, 5000); });
    poll();
    return () => clearTimeout(timer);
  }, []);

  const ready = status && ["embedder", "reranker", "llm"].every((k) => status[k] === "ready");
  const failed = status && ["embedder", "reranker", "llm"].some((k) => status[k] === "error");
  const notStarted = status && !status.started_at;
  return (
    <div className="app">
      <nav className="sidebar">
        <div className="brand">StructRAG<small>structure-aware document QA</small></div>
        {LINKS.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
            <Icon /> {label}
          </NavLink>
        ))}
        <div className="sidebar-footer">
          {offline ? (
            <span><span className="dot error" /> API offline</span>
          ) : ready ? (
            <span><span className="dot ready" /> Models ready</span>
          ) : failed ? (
            <span title="See the System page"><span className="dot error" /> Model problem</span>
          ) : notStarted ? (
            <span><span className="dot" /> Models load on first question</span>
          ) : (
            <span><span className="dot loading" /> Loading models…</span>
          )}
        </div>
      </nav>
      <main className="main">
        <Routes>
          <Route path="/" element={<AskPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/evaluation" element={<EvaluationPage />} />
          <Route path="/monitoring" element={<MonitoringPage />} />
          <Route path="/prompts" element={<PromptsPage />} />
          <Route path="/system" element={<SystemPage status={status} />} />
        </Routes>
      </main>
    </div>
  );
}
