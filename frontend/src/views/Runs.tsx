import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, RunSummary } from "../lib/api";
import Badge from "../components/Badge";

const STATUS_LABEL: Record<string, string> = {
  created: "已创建",
  running: "运行中",
  aggregating: "聚合中",
  done: "完成",
  error: "失败",
};

function timeAgo(iso: string | null): string {
  if (!iso) return "-";
  const ms = Date.now() - new Date(iso).getTime();
  if (ms < 60_000) return "刚刚";
  if (ms < 3_600_000) return `${Math.floor(ms / 60_000)} 分钟前`;
  if (ms < 86_400_000) return `${Math.floor(ms / 3_600_000)} 小时前`;
  return new Date(iso).toLocaleDateString("zh-CN");
}

export default function Runs() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    api.runs().then((r) => setRuns(r.items));
  }, [tick]);

  // 有运行中的任务时轮询
  useEffect(() => {
    if (!runs.some((r) => r.status === "running" || r.status === "created" || r.status === "aggregating")) return;
    const t = setInterval(() => setTick((x) => x + 1), 2500);
    return () => clearInterval(t);
  }, [runs]);

  return (
    <div className="p-8 max-w-6xl">
      <h1 className="text-2xl font-bold text-white">仿真运行</h1>
      <p className="text-sm text-slate-400 mt-1">LangGraph 运行记录 · 点击查看实时图进度、试次轨迹与报告</p>

      {runs.length === 0 ? (
        <div className="card p-12 mt-6 text-center text-slate-500 text-sm">
          暂无运行记录 —— 去 <Link to="/tasks" className="text-accent-400">任务库</Link> 发起第一次仿真
        </div>
      ) : (
        <table className="w-full mt-6 text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 border-b border-base-700">
              <th className="py-2.5 px-3">运行</th>
              <th className="py-2.5 px-3">环境</th>
              <th className="py-2.5 px-3">状态</th>
              <th className="py-2.5 px-3">样本</th>
              <th className="py-2.5 px-3">平均分</th>
              <th className="py-2.5 px-3">时间</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.run_id} className="border-b border-base-800 hover:bg-base-850">
                <td className="py-2.5 px-3">
                  <Link to={`/runs/${r.run_id}`} className="text-white hover:text-accent-400">{r.name}</Link>
                  <div className="font-mono text-[11px] text-slate-600">{r.run_id}</div>
                </td>
                <td className="py-2.5 px-3"><Badge kind={r.env} /></td>
                <td className="py-2.5 px-3"><Badge kind={r.status} label={STATUS_LABEL[r.status] ?? r.status} /></td>
                <td className="py-2.5 px-3 text-slate-300">{r.report?.n_personas ?? "-"} 人</td>
                <td className="py-2.5 px-3 font-mono text-slate-300">
                  {r.report?.rewards?.overall ? r.report.rewards.overall.mean.toFixed(2) : "-"}
                </td>
                <td className="py-2.5 px-3 text-xs text-slate-500">{timeAgo(r.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
