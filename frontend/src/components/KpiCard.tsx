"use client";
export default function KpiCard({ title, value, unit, color = "cyan", icon }: {
  title: string; value: any; unit?: string; color?: string; icon?: React.ReactNode;
}) {
  const colors: Record<string, string> = {
    cyan: "text-cyan-400 border-cyan-500/30", red: "text-red-400 border-red-500/30",
    green: "text-green-400 border-green-500/30", amber: "text-amber-400 border-amber-500/30",
    purple: "text-purple-400 border-purple-500/30",
  };
  return (
    <div className={`glass card-hover p-4 border ${colors[color]}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs text-slate-400 uppercase tracking-wide">{title}</span>
        {icon}
      </div>
      <div className={`text-2xl md:text-3xl font-bold mt-2 ${colors[color].split(" ")[0]}`}>
        {value}<span className="text-sm text-slate-500 ml-1">{unit}</span>
      </div>
    </div>
  );
}
