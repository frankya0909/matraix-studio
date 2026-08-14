import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ConfigOptions, RunSummary } from "../lib/api";
import StatCard from "../components/StatCard";
import Badge from "../components/Badge";

const PIPELINE = [
  { key: "prepare", label: "解析配置", desc: "校验任务与模型配置" },
  { key: "sample", label: "Persona 采样", desc: "按策略采样目标人群" },
  { key: "fan_out", label: "动态扇出", desc: "每个 persona 一个试次" },
  { key: "run_trial", label: "Deep Agent 试次", desc: "deepagents 执行问卷/对话" },
  { key: "aggregate", label: "聚合报告", desc: "分布统计 + 子群切分" },
];

export default function Dashboard() {
  const [cfg, setCfg] = useState<ConfigOptions | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [tasks, setTasks] = useState<{ task_id: string; name: string; env: string }[]>([]);

  useEffect(() => {
    api.config().then(setCfg).catch(() => {});
    api.runs().then((r) => setRuns(r.items)).catch(() => {});
    api.tasks().then((t) => setTasks(t.items.map((i) => ({ task_id: i.task_id, name: i.name, env: i.env })))).catch(() => {});
  }, []);

  const poolCount = cfg?.persona_pools.reduce((acc, p) => acc + p.count, 0) ?? 0;
  const doneRuns = runs.filter((r) => r.status === "done").length;

  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">MatrAIx Studio</h1>
          <p className="text-sm text-slate-400 mt-1">
            Simulate before reality —— 基于 LangGraph · LangSmith · Deep Agents 的 persona 仿真平台
          </p>
        </div>
        <Link to="/tasks" className="btn-primary">＋ 新建仿真</Link>
      </div>

      <div className="grid grid-cols-4 gap-4 mt-8">
        <StatCard title="Persona 池" value={poolCount.toLocaleString()} hint={cfg?.persona_pools.map((p) => p.name).join(" · ")} accent />
        <StatCard title="仿真任务" value={tasks.length} hint="Survey + Chat 环境" />
        <StatCard title="历史运行" value={runs.length} hint={`${doneRuns} 次已完成`} />
        <StatCard
          title="LLM 模式"
          value={cfg?.llm_ready ? cfg.model : "Mock"}
          hint={cfg?.llm_ready ? "OpenAI 兼容接口" : "未配置 key，smoke 模式"}
        />
      </div>

      <div className="card p-6 mt-8">
        <h2 className="text-base font-semibold text-white mb-1">LangGraph 仿真流水线</h2>
        <p className="text-xs text-slate-500 mb-5">每个运行 = 一条可追踪的图：LangSmith 全链路追踪，SSE 实时进度</p>
        <div className="flex items-start gap-0">
          {PIPELINE.map((step, i) => (
            <div key={step.key} className="flex-1 flex items-start">
              <div className="flex flex-col items-center flex-1">
                <div className="w-9 h-9 rounded-full bg-base-800 border border-accent-500/60 text-accent-400 flex items-center justify-center text-xs font-mono">
                  {i + 1}
                </div>
                <div className="text-sm text-white mt-2">{step.label}</div>
                <div className="text-[11px] text-slate-500 mt-1 text-center px-2">{step.desc}</div>
              </div>
              {i < PIPELINE.length - 1 && <div className="w-8 h-px bg-base-700 mt-5 shrink-0" />}
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 mt-6">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-white mb-3">最近运行</h3>
          {runs.length === 0 ? (
            <p className="text-sm text-slate-500">还没有运行记录，去任务库发起第一次仿真 →</p>
          ) : (
            <ul className="space-y-2">
              {runs.slice(0, 5).map((r) => (
                <li key={r.run_id}>
                  <Link to={`/runs/${r.run_id}`} className="flex items-center justify-between py-1.5 px-2 rounded-lg hover:bg-base-800">
                    <span className="text-sm text-slate-300 truncate">{r.name}</span>
                    <Badge kind={r.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-white mb-3">任务一览</h3>
          <ul className="space-y-2">
            {tasks.map((t) => (
              <li key={t.task_id}>
                <Link to="/tasks" className="flex items-center justify-between py-1.5 px-2 rounded-lg hover:bg-base-800">
                  <span className="text-sm text-slate-300 truncate">{t.name}</span>
                  <Badge kind={t.env} />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
