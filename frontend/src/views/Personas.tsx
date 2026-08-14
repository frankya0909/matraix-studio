import { useEffect, useMemo, useState } from "react";
import { api, PersonaDetail, PersonaItem } from "../lib/api";
import Badge from "../components/Badge";

const SOURCE_LABEL: Record<string, string> = {
  wiki: "维基百科",
  amazon: "亚马逊评论",
  stackoverflow: "Stack Overflow",
  prism: "PRISM",
  gss: "GSS 调查",
  real_human_survey: "真人问卷",
  synthetic: "合成",
};

export default function Personas() {
  const [total, setTotal] = useState(0);
  const [items, setItems] = useState<PersonaItem[]>([]);
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<PersonaDetail | null>(null);
  const [systemPrompt, setSystemPrompt] = useState<string | null>(null);
  const limit = 60;

  useEffect(() => {
    api.personas({ q, limit, offset }).then((r) => {
      setTotal(r.total);
      setItems(r.items);
    });
  }, [q, offset]);

  useEffect(() => {
    if (!selected) return;
    api.personaNarrative(selected.persona_id).then((r) => setSystemPrompt(r.system_prompt));
  }, [selected]);

  const pages = useMemo(() => Math.max(1, Math.ceil(total / limit)), [total]);

  return (
    <div className="p-8 max-w-6xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Persona 探索</h1>
          <p className="text-sm text-slate-400 mt-1">1290 维 persona 池 · 点击卡片查看身份叙事与注入提示词</p>
        </div>
        <input
          className="input w-64"
          placeholder="搜索名字…"
          value={q}
          onChange={(e) => { setQ(e.target.value); setOffset(0); }}
        />
      </div>

      <div className="grid grid-cols-3 gap-3 mt-6">
        {items.map((p) => (
          <button
            key={p.persona_id}
            onClick={() => api.persona(p.persona_id).then(setSelected)}
            className="card p-4 text-left hover:border-accent-500/60 transition-colors"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs text-accent-400">#{p.persona_id}</span>
              <Badge kind="survey" label={SOURCE_LABEL[p.source] ?? p.source} />
            </div>
            <div className="text-white font-medium mt-2">{p.display_name}</div>
            <div className="text-xs text-slate-400 mt-1.5 leading-relaxed line-clamp-2">{p.summary}</div>
            <div className="text-[11px] text-slate-600 mt-2">{p.dimension_count} 个维度</div>
          </button>
        ))}
      </div>

      <div className="flex items-center justify-center gap-3 mt-6">
        <button className="btn-ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>上一页</button>
        <span className="text-xs text-slate-500">
          {offset / limit + 1} / {pages} · 共 {total} 人
        </span>
        <button className="btn-ghost" disabled={offset + limit >= total} onClick={() => setOffset(offset + limit)}>下一页</button>
      </div>

      {selected && (
        <div className="fixed inset-0 bg-black/60 z-40 flex justify-end" onClick={() => setSelected(null)}>
          <div className="w-[560px] h-full bg-base-900 border-l border-base-700 overflow-y-auto p-6" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-accent-400">#{selected.persona_id} · {selected.version}</div>
                <h2 className="text-xl font-bold text-white mt-1">{selected.display_name}</h2>
                <div className="text-xs text-slate-400 mt-1">{selected.summary}</div>
              </div>
              <button className="btn-ghost" onClick={() => setSelected(null)}>✕</button>
            </div>

            <div className="mt-5">
              <h3 className="label">维度叙事（{selected.dimension_count} 维）</h3>
              <div className="space-y-3">
                {selected.narrative_sections.map((s) => (
                  <pre key={s.slice(0, 30)} className="text-xs text-slate-300 font-mono whitespace-pre-wrap bg-base-850 rounded-lg p-3 border border-base-700">
                    {s}
                  </pre>
                ))}
              </div>
            </div>

            <div className="mt-5">
              <h3 className="label">身份注入 System Prompt</h3>
              <pre className="text-xs text-slate-300 font-mono whitespace-pre-wrap bg-base-850 rounded-lg p-3 border border-base-700 max-h-80 overflow-y-auto">
                {systemPrompt ?? "加载中…"}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
