"use client";

import { useState } from "react";
import { IconCheck, IconClock, IconUser, IconX } from "./icons";

/* Status distribution — a tall segmented bar (part-to-whole, ≤ 6 parts).
   Status colours are reserved and always paired with an icon + label in the legend. */
const SEGMENTS = [
  { key: "approved", label: "Approved", color: "var(--color-good)", ink: "#ffffff", icon: IconCheck },
  { key: "pending_vendor", label: "Pending · vendor action", color: "var(--color-warning)", ink: "#0b0b0b", icon: IconClock },
  { key: "pending_review", label: "Pending · manual review", color: "var(--color-serious)", ink: "#0b0b0b", icon: IconUser },
  { key: "rejected", label: "Rejected", color: "var(--color-critical)", ink: "#ffffff", icon: IconX },
] as const;

export function StatusDistribution({ counts }: { counts: Record<string, number> }) {
  const [hover, setHover] = useState<string | null>(null);
  const total = SEGMENTS.reduce((s, x) => s + (counts[x.key] || 0), 0);
  if (!total) {
    return <div className="flex h-14 items-center justify-center rounded-md bg-slate-50 text-[13px] text-slate-400">No completed cases yet</div>;
  }
  const parts = SEGMENTS.map((s) => ({ ...s, n: counts[s.key] || 0 })).filter((s) => s.n > 0);
  return (
    <div>
      <div className="relative flex h-14 w-full gap-[2px]" role="img" aria-label={parts.map((p) => `${p.label}: ${p.n}`).join(", ")}>
        {parts.map((p, i) => {
          const share = p.n / total;
          return (
            <div
              key={p.key}
              onMouseEnter={() => setHover(p.key)}
              onMouseLeave={() => setHover(null)}
              className="relative flex items-center justify-center transition-opacity"
              style={{
                flexGrow: share,
                flexBasis: 0,
                minWidth: 6,
                background: p.color,
                opacity: hover && hover !== p.key ? 0.55 : 1,
                borderTopLeftRadius: i === 0 ? 4 : 0,
                borderBottomLeftRadius: i === 0 ? 4 : 0,
                borderTopRightRadius: i === parts.length - 1 ? 4 : 0,
                borderBottomRightRadius: i === parts.length - 1 ? 4 : 0,
              }}
            >
              {share >= 0.1 && (
                <span className="tnum text-[13px] font-semibold" style={{ color: p.ink }}>
                  {Math.round(share * 100)}%
                </span>
              )}
              {hover === p.key && (
                <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 -translate-x-1/2 rounded-md bg-slate-900 px-2.5 py-1.5 text-xs whitespace-nowrap text-white shadow-lg">
                  <span className="font-medium">{p.label}</span>
                  <span className="tnum ml-2 text-slate-300">
                    {p.n} · {Math.round(share * 100)}%
                  </span>
                </div>
              )}
            </div>
          );
        })}
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2">
        {SEGMENTS.map((s) => {
          const n = counts[s.key] || 0;
          const Icon = s.icon;
          return (
            <li key={s.key} className="flex items-center justify-between gap-2 text-[13px]" onMouseEnter={() => setHover(s.key)} onMouseLeave={() => setHover(null)}>
              <span className="flex items-center gap-2 text-slate-600">
                <span className="flex h-4 w-4 items-center justify-center rounded-sm" style={{ background: s.color, color: s.ink }}>
                  <Icon size={10} />
                </span>
                {s.label}
              </span>
              <span className="tnum font-medium text-slate-900">
                {n} <span className="font-normal text-slate-400">({total ? Math.round((n / total) * 100) : 0}%)</span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* Top issues — ranked horizontal bars, one hue, largest first, figures beside the bars. */
export function RankedBars({ rows }: { rows: { label: string; value: number; hint?: string }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  if (!rows.length) {
    return <div className="py-6 text-center text-[13px] text-slate-400">No failed checks recorded yet</div>;
  }
  const max = Math.max(...rows.map((r) => r.value));
  return (
    <ul className="space-y-3">
      {rows.map((r, i) => (
        <li key={r.label} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} title={r.hint}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-[13px]">
            <span className="truncate text-slate-700">{r.label}</span>
            <span className="tnum shrink-0 font-medium text-slate-900">{r.value}</span>
          </div>
          <div className="h-2 w-full rounded-full bg-slate-100">
            <div
              className="h-2 rounded-full transition-[width,background-color]"
              style={{ width: `${Math.max(4, (r.value / max) * 100)}%`, background: hover === i ? "var(--color-brand-700)" : "var(--color-brand-500)" }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}
