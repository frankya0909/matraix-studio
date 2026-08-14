import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api, ConfigOptions } from "../lib/api";

const NAV = [
  { to: "/", label: "仪表盘", icon: "◈" },
  { to: "/personas", label: "Persona 探索", icon: "☺" },
  { to: "/tasks", label: "任务库", icon: "▤" },
  { to: "/runs", label: "仿真运行", icon: "▶" },
];

function StatusChip({ cfg }: { cfg: ConfigOptions | null }) {
  if (!cfg) return <span className="chip bg-base-800 text-slate-400">连接中…</span>;
  if (cfg.llm_ready)
    return <span className="chip bg-emerald-900/60 text-emerald-300 border border-emerald-700">LLM: {cfg.model}</span>;
  return (
    <span className="chip bg-amber-900/60 text-amber-300 border border-amber-700" title="未配置 OPENAI_API_KEY，运行将使用 mock 模式">
      Mock 模式
    </span>
  );
}

export default function Layout() {
  const [cfg, setCfg] = useState<ConfigOptions | null>(null);

  useEffect(() => {
    api.config().then(setCfg).catch(() => setCfg(null));
  }, []);

  return (
    <div className="min-h-screen flex">
      <aside className="w-52 shrink-0 border-r border-base-700 bg-base-900 flex flex-col">
        <div className="px-5 py-5 border-b border-base-700">
          <div className="text-lg font-bold text-white tracking-wide">MatrAIx <span className="text-accent-400">Studio</span></div>
          <div className="text-[11px] text-slate-500 mt-0.5">Persona 仿真平台 · LangGraph</div>
        </div>
        <nav className="flex-1 py-3 space-y-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 px-5 py-2.5 text-sm transition-colors ${
                  isActive
                    ? "bg-base-800 text-white border-r-2 border-accent-500"
                    : "text-slate-400 hover:text-slate-200 hover:bg-base-850"
                }`
              }
            >
              <span className="w-4 text-center">{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="px-5 py-4 border-t border-base-700 space-y-2">
          <StatusChip cfg={cfg} />
          {cfg && (
            <div className="text-[11px] text-slate-500">
              LangSmith: {cfg.langsmith_enabled ? "已接入 ✓" : "未配置"}
              <br />
              Provider: {cfg.provider}
            </div>
          )}
        </div>
      </aside>
      <main className="flex-1 min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
