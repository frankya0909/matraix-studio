const STYLES: Record<string, string> = {
  done: "bg-emerald-900/60 text-emerald-300 border border-emerald-700",
  error: "bg-red-900/60 text-red-300 border border-red-700",
  running: "bg-accent-600/40 text-accent-400 border border-accent-500",
  created: "bg-slate-800 text-slate-300 border border-slate-700",
  aggregating: "bg-cyan-900/60 text-cyan-300 border border-cyan-700",
  survey: "bg-violet-900/50 text-violet-300 border border-violet-700",
  chat: "bg-sky-900/50 text-sky-300 border border-sky-700",
};

export default function Badge({ kind, label }: { kind: string; label?: string }) {
  return <span className={`chip ${STYLES[kind] ?? STYLES.created}`}>{label ?? kind}</span>;
}
