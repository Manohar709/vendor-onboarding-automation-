"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type Health } from "@/lib/api";
import { cx } from "@/lib/format";
import { IconBook, IconDatabase, IconFlask, IconGrid, IconList, IconPlus } from "./icons";

const NAV = [
  { href: "/", label: "Overview", icon: IconGrid },
  { href: "/submit", label: "New submission", icon: IconPlus },
  { href: "/cases", label: "Cases", icon: IconList },
  { href: "/scenarios", label: "Demo scenarios", icon: IconFlask },
  { href: "/vendors", label: "Vendor master", icon: IconDatabase },
  { href: "/policy", label: "Onboarding policy", icon: IconBook },
];

function SystemStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api.health().then(
        (h) => alive && (setHealth(h), setDown(false)),
        () => alive && setDown(true),
      );
    load();
    const t = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  const dot = (ok: boolean) => <span className={cx("h-1.5 w-1.5 rounded-full", ok ? "bg-emerald-400" : "bg-red-400")} />;
  return (
    <div className="space-y-1.5 rounded-lg bg-white/5 p-3 text-[11.5px] text-slate-400">
      <div className="mb-1 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">System</div>
      <div className="flex items-center gap-2">{dot(!down && !!health)} API {down ? "unreachable" : health ? `· ${health.database}` : "…"}</div>
      <div className="flex items-center gap-2">{dot(!down && !!health)} OCR · RapidOCR</div>
      <div className="flex items-center gap-2" title="Explanations fall back to deterministic templates when no LLM is configured">
        <span className={cx("h-1.5 w-1.5 rounded-full", health?.llm.startsWith("gemini") ? "bg-emerald-400" : "bg-slate-500")} />
        LLM · {health ? (health.llm.startsWith("gemini") ? "Gemini" : "templates only") : "…"}
      </div>
      {health && <div className="pt-1 text-[10.5px] text-slate-500">Policy {health.policy_version}</div>}
    </div>
  );
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col bg-ink px-3 py-5 text-slate-300 md:flex">
        <Link href="/" className="mb-7 flex items-center gap-2.5 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-500 text-white">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M4 20V9l8-5 8 5v11" />
              <path d="M9 20v-6h6v6" />
              <path d="m9.5 10.5 1.8 1.8 3.2-3.3" />
            </svg>
          </span>
          <span>
            <span className="block text-[15px] font-semibold tracking-tight text-white">VendorGate</span>
            <span className="block text-[11px] text-slate-400">Vendor onboarding ops</span>
          </span>
        </Link>
        <nav className="flex-1 space-y-0.5">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={cx(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] transition-colors",
                  active ? "bg-white/10 font-medium text-white" : "hover:bg-white/5 hover:text-white",
                )}
              >
                <Icon size={16} className={active ? "text-brand-100" : "text-slate-500"} />
                {label}
              </Link>
            );
          })}
        </nav>
        <SystemStatus />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex h-12 items-center justify-between border-b border-slate-200 bg-white/90 px-6 backdrop-blur md:px-8">
          <div className="flex items-center gap-2 md:hidden">
            <span className="text-sm font-semibold">VendorGate</span>
          </div>
          <nav className="flex gap-3 text-xs md:hidden">
            {NAV.slice(0, 4).map((n) => (
              <Link key={n.href} href={n.href} className="text-slate-600">
                {n.label.split(" ")[0]}
              </Link>
            ))}
          </nav>
          <div className="hidden text-[13px] text-slate-500 md:block">Procurement · Vendor onboarding (India)</div>
          <span className="rounded-full bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700 ring-1 ring-red-200 ring-inset">
            Synthetic demo data
          </span>
        </header>
        <main className="mx-auto w-full max-w-[1320px] flex-1 px-6 py-7 md:px-8">{children}</main>
      </div>
    </div>
  );
}
