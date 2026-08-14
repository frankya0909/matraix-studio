import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, RunReport, subscribeRun, TaskDetail, TrialResult } from "../lib/api";
import Badge from "../components/Badge";

const STEPS = [
  { key: "prepare", label: "解析配置" },
  { key: "sample", label: "Persona 采样" },
  { key: "fan_out", label: "动态扇出" },
  { key: "run_trial", label: "Deep Agent 试次" },
  { key: "aggregate", label: "聚合报告" },
  { key: "finalize", label: "收尾" },
];

const STATUS_LABEL: Record<string, string> = {
  created: "已创建", running: "运行中", aggregating: "聚合中", done: "完成", error: "失败",
};

function TrialCard({ trial, task, open, expanded, onToggle }: {
  trial: TrialResult; task: TaskDetail | null; open: boolean; expanded: boolean; onToggle: () => void;
}) {
  return (
    <div className={`card p-4 transition-colors ${open ? "border-accent-500/60" : ""}`}>
      <button className="w-full text-left flex items-center justify-between gap-3" onClick={onToggle}>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-accent-400 truncate">#{trial.persona_id}</span>
            <span className="text-sm text-white truncate">{trial.display_name}</span>
          </div>
          {trial.error && <div className="text-xs text-red-400 mt-0.5 truncate">{trial.error}</div>}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {Object.entries(trial.rewards)
            .filter(([k]) => k !== "notes")
            .map(([k, v]) => (
              <span key={k} className="chip bg-base-850 text-slate-300 border border-base-700 text-[11px] font-mono">
                {k} {typeof v === "number" ? v.toFixed(2) : v}
              </span>
            ))}
          <Badge kind={trial.status} label={trial.status === "done" ? "完成" : trial.status} />
          <span className="text-slate-600 text-xs">{expanded ? "▲" : "▼"}</span>
        </div>
      </button>

      {expanded && (
        <div className="mt-4 space-y-4">
          {task?.env === "survey" && trial.artifact?.answers && (
            <div>
              <h4 className="label">问卷作答</h4>
              <ul className="space-y-1.5">
                {Object.entries(trial.artifact.answers as Record<string, unknown>).map(([qid, val]) => {
                  const q = task.questionnaire?.questions.find((x) => x.id === qid);
                  const label = Array.isArray(val)
                    ? val.map((v) => q?.options.find((o) => o.id === v)?.label ?? String(v)).join("、")
                    : q?.options.find((o) => o.id === val)?.label ?? String(val);
                  return (
                    <li key={qid} className="text-xs text-slate-300">
                      <span className="text-slate-500">{q?.prompt ?? qid}：</span>{label}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
          {task?.env === "chat" && (
            <div>
              <h4 className="label">对话记录</h4>
              <ul className="space-y-2 max-h-72 overflow-y-auto">
                {((trial.artifact?.transcript as { role: string; content: string }[]) ?? []).map((m, i) => (
                  <li key={i} className={`text-xs leading-relaxed ${m.role === "user" ? "text-accent-300" : "text-slate-300"}`}>
                    <span className={`font-mono ${m.role === "user" ? "text-accent-500" : "text-sky-500"}`}>
                      [{m.role}]
                    </span>{" "}
                    {m.content}
                  </li>
                ))}
              </ul>
              {trial.artifact?.summary && (
                <div className="text-xs text-slate-400 mt-2">
                  <span className="text-slate-500">摘要：</span>{trial.artifact.summary}
                </div>
              )}
            </div>
          )}
          {trial.trajectory.length > 0 && (
            <div>
              <h4 className="label">Agent 轨迹（{trial.trajectory.length} 步）</h4>
              <ol className="space-y-1.5 max-h-64 overflow-y-auto">
                {trial.trajectory.map((m, i) => (
                  <li key={i} className="text-xs text-slate-400 leading-relaxed">
                    <span className="font-mono text-slate-600">{i + 1}. [{m.role}]</span>{" "}
                    {m.content && <span className="text-slate-300">{String(m.content).slice(0, 160)}</span>}
                    {m.tool_calls?.map((tc) => (
                      <span key={tc.name + i} className="font-mono text-violet-400"> ⚙ {tc.name}</span>
                    ))}
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function RunDetail() {
  const { runId = "" } = useParams();
  const [run, setRun] = useState<{ name: string; task_id: string; env: string; status: string; langsmith_url: string | null; created_at: string } | null>(null);
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [report, setReport] = useState<RunReport | null>(null);
  const [trials, setTrials] = useState<Record<string, TrialResult>>({});
  const [steps, setSteps] = useState<Record<string, string>>({});
  const [nTrialsDone, setNTrialsDone] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let closed = false;
    Promise.all([api.run(runId), api.trials(runId)]).then(([r, t]) => {
      if (closed) return;
      setRun(r);
      setReport(r.report ?? null);
      setTrials(Object.fromEntries(t.items.map((x) => [x.trial_id, x])));
      setNTrialsDone(t.items.filter((x) => x.status === "done").length);
      api.task(r.task_id).then(setTask).catch(() => {});
    });
    const close = subscribeRun(
      runId,
      (ev) => {
        const p = ev.payload;
        if (ev.type === "node") {
          setSteps((s) => ({ ...s, [p.node]: JSON.stringify(p.detail ?? {}) }));
        } else if (ev.type === "trial_start") {
          setSteps((s) => ({ ...s, fan_out: s.fan_out ?? "扇出中" }));
        } else if (ev.type === "trial_done") {
          setTrials((t) => ({ ...t, [p.trial.trial_id]: p.trial }));
          if (p.trial.status === "done") setNTrialsDone((x) => x + 1);
        } else if (ev.type === "run_done") {
          setReport(p.report);
          setSteps((s) => ({ ...s, finalize: "完成" }));
          setRun((r) => (r ? { ...r, status: "done", langsmith_url: p.langsmith_url ?? r.langsmith_url } : r));
        } else if (ev.type === "run_error") {
          setError(p.error);
          setRun((r) => (r ? { ...r, status: "error" } : r));
        }
      },
      () => {
        // 流结束：兜底刷新一次完整状态
        api.run(runId).then((r) => {
          if (!closed) { setRun(r); setReport(r.report ?? null); }
        });
      }
    );
    return () => { closed = true; close(); };
  }, [runId]);

  const stepStatus = useMemo(() => {
    const out: Record<string, "pending" | "active" | "done"> = {};
    const keys = STEPS.map((s) => s.key);
    keys.forEach((k, i) => {
      if (k in steps) out[k] = "done";
      else if (i > 0 && out[keys[i - 1]] === "done") out[k] = "active";
      else out[k] = "pending";
    });
    if (run?.status === "done") keys.forEach((k) => (out[k] = "done"));
    return out;
  }, [steps, run?.status]);

  if (!run) {
    return <div className="p-8 text-slate-400 text-sm">加载中…</div>;
  }

  const ordered = Object.values(trials);

  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-start justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-white">{run.name}</h1>
            <Badge kind={run.status} label={STATUS_LABEL[run.status] ?? run.status} />
          </div>
          <div className="text-xs text-slate-500 mt-2 font-mono">{runId}</div>
        </div>
        <div className="flex items-center gap-2">
          {run.langsmith_url && (
            <a href={run.langsmith_url} target="_blank" rel="noreferrer" className="btn-ghost">LangSmith 追踪 ↗</a>
          )}
          <Link to="/runs" className="btn-ghost">← 返回列表</Link>
        </div>
      </div>

      {/* 图节点进度 */}
      <div className="card p-5 mt-6">
        <h2 className="text-sm font-semibold text-white mb-4">LangGraph 节点进度</h2>
        <div className="flex items-start">
          {STEPS.map((s, i) => {
            const st = stepStatus[s.key];
            return (
              <div key={s.key} className="flex-1 flex items-start">
                <div className="flex flex-col items-center flex-1">
                  <div className={`w-8 h-8 rounded-full border flex items-center justify-center text-xs font-mono ${
                    st === "done" ? "bg-emerald-900/60 border-emerald-600 text-emerald-300"
                    : st === "active" ? "bg-accent-600/30 border-accent-500 text-accent-400 animate-pulse"
                    : "bg-base-850 border-base-700 text-slate-600"
                  }`}>
                    {st === "done" ? "✓" : i + 1}
                  </div>
                  <div className={`text-xs mt-1.5 ${st === "pending" ? "text-slate-600" : "text-slate-300"}`}>{s.label}</div>
                </div>
                {i < STEPS.length - 1 && (
                  <div className={`w-6 h-px mt-4 shrink-0 ${stepStatus[STEPS[i + 1].key] !== "pending" ? "bg-emerald-700" : "bg-base-700"}`} />
                )}
              </div>
            );
          })}
        </div>
        {error && <div className="text-xs text-red-400 mt-4">{error}</div>}
      </div>

      {/* 试次列表 */}
      <div className="mt-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-white">
            试次（{nTrialsDone}{report ? ` / ${report.n_personas}` : ""} 完成）
          </h2>
          {run.status !== "done" && run.status !== "error" && (
            <span className="text-xs text-accent-400 animate-pulse">● 实时接收事件中</span>
          )}
        </div>
        <div className="space-y-2">
          {ordered.map((t) => (
            <TrialCard key={t.trial_id} trial={t} task={task} open={expanded === t.trial_id}
              expanded={expanded === t.trial_id} onToggle={() => setExpanded(expanded === t.trial_id ? null : t.trial_id)} />
          ))}
          {ordered.length === 0 && (
            <div className="card p-10 text-center text-sm text-slate-500">
              {run.status === "done" || run.status === "error" ? "无试次结果" : "等待试次启动…"}
            </div>
          )}
        </div>
      </div>

      {/* 聚合报告 */}
      {report && (
        <div className="mt-8 space-y-6">
          <h2 className="text-sm font-semibold text-white">聚合报告</h2>

          <div className="grid grid-cols-4 gap-3">
            <div className="card p-4">
              <div className="text-xs text-slate-500">Persona 数</div>
              <div className="text-xl font-bold text-white mt-1">{report.n_personas}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">完成</div>
              <div className="text-xl font-bold text-emerald-300 mt-1">{report.n_done}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">失败</div>
              <div className="text-xl font-bold text-red-300 mt-1">{report.n_error}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs text-slate-500">平均总分</div>
              <div className="text-xl font-bold text-accent-400 mt-1 font-mono">
                {report.rewards.overall ? report.rewards.overall.mean.toFixed(2) : "-"}
              </div>
            </div>
          </div>

          {/* 裁判分维度统计 */}
          <div className="card p-5">
            <h3 className="label">裁判分维度（mean / min / max）</h3>
            <div className="grid grid-cols-3 gap-3 mt-3">
              {Object.entries(report.rewards).map(([dim, s]) => (
                <div key={dim} className="bg-base-850 rounded-lg p-3 border border-base-700">
                  <div className="text-xs text-slate-400">{dim}</div>
                  <div className="font-mono text-sm text-white mt-1">
                    {s.mean.toFixed(2)} <span className="text-slate-600">/ {s.min.toFixed(2)} / {s.max.toFixed(2)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* 问卷分布 / 对话摘要 */}
          {report.env === "survey" && report.distributions && (
            <div className="space-y-4">
              {Object.entries(report.distributions).map(([qid, d]) => (
                <div key={qid} className="card p-5">
                  <h3 className="text-sm text-slate-300">{d.prompt}</h3>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {d.type === "choice" ? `${d.n_answered} / ${d.n} 人作答` : `${d.answers.length} 条回答`}
                  </div>
                  {d.type === "choice" ? (
                    <div className="h-56 mt-3">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={d.options.map((o) => ({ name: d.labels[o] ?? o, 数量: d.counts[o] ?? 0 }))} layout="vertical" margin={{ left: 8 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
                          <XAxis type="number" stroke="#475569" tick={{ fontSize: 11, fill: "#94a3b8" }} allowDecimals={false} />
                          <YAxis type="category" dataKey="name" stroke="#475569" tick={{ fontSize: 11, fill: "#cbd5e1" }} width={130} />
                          <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }} />
                          <Bar dataKey="数量" fill="#818cf8" radius={[0, 3, 3, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <ul className="mt-3 space-y-1.5 max-h-48 overflow-y-auto">
                      {d.answers.map((a, i) => (
                        <li key={i} className="text-xs text-slate-300 bg-base-850 rounded-lg px-3 py-2 border border-base-700">{a}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}

          {report.env === "chat" && report.chat && (
            <div className="card p-5">
              <h3 className="label">对话摘要</h3>
              <ul className="space-y-2 mt-3">
                {report.chat.summaries.map((s) => (
                  <li key={s.persona_id} className="text-xs leading-relaxed">
                    <span className="text-accent-400 font-mono">#{s.persona_id}</span>{" "}
                    <span className="text-slate-300">{s.display_name}：</span>
                    <span className="text-slate-400">{s.summary}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* 子群切分 */}
          {report.subgroups?.map((sg) => (
            <div key={sg.field} className="card p-5">
              <h3 className="label">子群对比 · {sg.field}</h3>
              <div className="h-56 mt-3">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={sg.groups.map((g) => ({ name: g.value, 平均分: g.mean_overall, 人数: g.n }))} layout="vertical" margin={{ left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
                    <XAxis type="number" domain={[0, 1]} stroke="#475569" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis type="category" dataKey="name" stroke="#475569" tick={{ fontSize: 11, fill: "#cbd5e1" }} width={130} />
                    <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }} />
                    <Bar dataKey="平均分" fill="#34d399" radius={[0, 3, 3, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
