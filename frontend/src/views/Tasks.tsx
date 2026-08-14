import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ConfigOptions, TaskDetail, TaskSummary } from "../lib/api";
import Badge from "../components/Badge";

function RunConfigPanel({ task, cfg, onClose }: { task: TaskDetail; cfg: ConfigOptions | null; onClose: () => void }) {
  const [n, setN] = useState(task.defaults.sample_size);
  const [seed, setSeed] = useState(42);
  const [mode, setMode] = useState<string>(task.defaults.mode);
  const [fields, setFields] = useState<string[]>(task.defaults.fields);
  const [use1m, setUse1m] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  const start = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await api.createRun({
        task_id: task.task_id,
        sampling: { n, seed, mode, fields: mode === "stratified" ? fields : [], filters: task.defaults.filters, use_1m: use1m },
      });
      navigate(`/runs/${res.run_id}`);
    } catch (e: any) {
      setError(String(e?.message ?? e));
      setBusy(false);
    }
  };

  const has1m = cfg?.persona_pools.some((p) => p.id === "matraix-persona-1m") ?? false;
  const stratFields = ["age_bracket", "region", "socioeconomic_band", "gender_identity", "domain"];

  return (
    <div className="fixed inset-0 bg-black/60 z-40 flex items-center justify-center" onClick={onClose}>
      <div className="w-[480px] card p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-lg font-bold text-white">{task.name}</h2>
            <p className="text-xs text-slate-400 mt-1">配置仿真参数，启动 LangGraph 运行</p>
          </div>
          <button className="btn-ghost" onClick={onClose}>✕</button>
        </div>

        <div className="mt-5 space-y-4">
          <div>
            <label className="label">Persona 数量</label>
            <input type="number" min={1} max={1000} className="input w-full" value={n}
              onChange={(e) => setN(Number(e.target.value))} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">随机种子</label>
              <input type="number" className="input w-full" value={seed}
                onChange={(e) => setSeed(Number(e.target.value))} />
            </div>
            <div>
              <label className="label">采样模式</label>
              <select className="input w-full" value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="random">随机</option>
                <option value="stratified">分层（按字段）</option>
              </select>
            </div>
          </div>
          {mode === "stratified" && (
            <div>
              <label className="label">分层字段（可多选）</label>
              <div className="flex flex-wrap gap-2">
                {stratFields.map((f) => (
                  <button key={f}
                    className={`chip border ${fields.includes(f) ? "bg-accent-600/30 text-accent-400 border-accent-500" : "bg-base-850 text-slate-400 border-base-700"}`}
                    onClick={() => setFields((prev) => prev.includes(f) ? prev.filter((x) => x !== f) : [...prev, f])}>
                    {f}
                  </button>
                ))}
              </div>
            </div>
          )}
          {has1m && (
            <label className="flex items-center gap-2 text-sm text-slate-300">
              <input type="checkbox" checked={use1m} onChange={(e) => setUse1m(e.target.checked)} />
              从 Persona 1M 池采样（{cfg?.persona_pools.find((p) => p.id === "matraix-persona-1m")?.count.toLocaleString()} 人）
            </label>
          )}
          <div className="text-xs text-slate-500">
            模型：<span className="font-mono text-slate-300">{cfg?.llm_ready ? cfg.model : "mock（未配置 API key）"}</span>
          </div>
          {error && <div className="text-xs text-red-400">{error}</div>}
        </div>

        <button className="btn-primary w-full mt-6" disabled={busy} onClick={start}>
          {busy ? "启动中…" : "▶ 启动仿真"}
        </button>
      </div>
    </div>
  );
}

export default function Tasks() {
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [cfg, setCfg] = useState<ConfigOptions | null>(null);
  const [selected, setSelected] = useState<TaskDetail | null>(null);

  useEffect(() => {
    api.tasks().then((r) => setTasks(r.items));
    api.config().then(setCfg).catch(() => {});
  }, []);

  const open = (id: string) => {
    api.task(id).then((t) => setSelected(t));
  };

  return (
    <div className="p-8 max-w-6xl">
      <h1 className="text-2xl font-bold text-white">任务库</h1>
      <p className="text-sm text-slate-400 mt-1">选择任务 → 配置人群 → 启动 persona 仿真</p>

      <div className="grid grid-cols-2 gap-4 mt-6">
        {tasks.map((t) => (
          <div key={t.task_id} className="card p-5 hover:border-accent-500/60 transition-colors">
            <div className="flex items-center justify-between">
              <Badge kind={t.env} />
              <span className="font-mono text-[11px] text-slate-500">{t.task_id}</span>
            </div>
            <h3 className="text-white font-semibold mt-3">{t.name}</h3>
            <p className="text-xs text-slate-400 mt-1.5 leading-relaxed">{t.description}</p>
            <div className="flex items-center justify-between mt-4">
              <span className="text-[11px] text-slate-500">
                默认 {t.defaults.sample_size} 人 · {t.defaults.mode === "stratified" ? "分层采样" : "随机采样"}
              </span>
              <button className="btn-ghost" onClick={() => open(t.task_id)}>配置运行</button>
            </div>
          </div>
        ))}
      </div>

      {selected && <RunConfigPanel task={selected} cfg={cfg} onClose={() => setSelected(null)} />}
    </div>
  );
}
