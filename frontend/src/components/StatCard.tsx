export default function StatCard({
  title,
  value,
  hint,
  accent = false,
}: {
  title: string;
  value: string | number;
  hint?: string;
  accent?: boolean;
}) {
  return (
    <div className={`card p-5 ${accent ? "border-accent-500/50" : ""}`}>
      <div className="text-xs text-slate-400">{title}</div>
      <div className={`text-3xl font-bold mt-2 ${accent ? "text-accent-400" : "text-white"}`}>{value}</div>
      {hint && <div className="text-xs text-slate-500 mt-1">{hint}</div>}
    </div>
  );
}
