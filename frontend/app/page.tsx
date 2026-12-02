"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { RankedBars, StatusDistribution } from "@/components/charts";
import { IconArrowRight, IconFlask, IconPlus } from "@/components/icons";
import { Card, CardHeader, Empty, ErrorBanner, LinkButton, PageHeader, Skeleton, StatusBadge } from "@/components/ui";
import { api, type Stats } from "@/lib/api";
import { ms, timeAgo } from "@/lib/format";

const EVENT_TEXT: Record<string, string> = {
  "case.submitted": "submitted",
  "decision.recorded": "decision recorded",
  "review.recorded": "reviewed",
};

function Kpi({ label, value, sub, accent }: { label: string; value: React.ReactNode; sub?: React.ReactNode; accent?: string }) {
  return (
    <Card className="px-5 py-4">
      <div className="flex items-center gap-2 text-[13px] text-slate-500">
        {accent && <span className="h-2 w-2 rounded-full" style={{ background: accent }} />}
        {label}
      </div>
      <div className="mt-2 text-[28px] leading-none font-semibold tracking-tight text-slate-900">{value}</div>
      {sub && <div className="mt-2 text-xs text-slate-500">{sub}</div>}
    </Card>
  );
}

export default function Overview() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.stats().then(
      (s) => (setStats(s), setError(null)),
      (e) => setError(e.message),
    );
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <>
      <PageHeader
        title="Onboarding overview"
        subtitle="Every vendor submission, the automated decision and what is waiting on whom."
        actions={
          <>
            <LinkButton href="/scenarios" variant="secondary">
              <IconFlask size={15} /> Demo scenarios
            </LinkButton>
            <LinkButton href="/submit">
              <IconPlus size={15} /> New submission
            </LinkButton>
          </>
        }
      />
      {error && <div className="mb-5"><ErrorBanner message={error} onRetry={load} /></div>}

      {!stats ? (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-[104px]" />)}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Kpi label="Total cases" value={stats.total} sub={`${stats.today} today${stats.processing ? ` · ${stats.processing} processing` : ""}`} />
            <Kpi label="Approved" value={stats.approved} accent="var(--color-good)" sub="Ready for vendor activation" />
            <Kpi
              label="Pending"
              value={stats.pending}
              accent="var(--color-warning)"
              sub={`${stats.pending_vendor} awaiting vendor · ${stats.pending_review} in review`}
            />
            <Kpi label="Rejected" value={stats.rejected} accent="var(--color-critical)" sub="Hard-failure policy" />
            <Kpi label="Avg. processing time" value={ms(stats.avg_processing_ms)} sub={`Submission to decision · ${stats.vendor_master_size} vendors in master`} />
          </div>

          {stats.total === 0 && (
            <Card className="mt-5 flex flex-wrap items-center justify-between gap-4 border-dashed px-6 py-5">
              <div>
                <p className="font-medium text-slate-900">No onboarding cases yet</p>
                <p className="text-sm text-slate-500">Run a prepared demo scenario, or submit a vendor through the form with real files.</p>
              </div>
              <div className="flex gap-2">
                <LinkButton href="/scenarios" variant="secondary">Run a scenario</LinkButton>
                <LinkButton href="/submit">New submission</LinkButton>
              </div>
            </Card>
          )}

          <div className="mt-5 grid gap-5 lg:grid-cols-5">
            <Card className="lg:col-span-3">
              <CardHeader title="Status distribution" subtitle="Completed cases by automated outcome" />
              <div className="px-5 py-5">
                <StatusDistribution
                  counts={{
                    approved: stats.approved,
                    pending_vendor: stats.pending_vendor,
                    pending_review: stats.pending_review,
                    rejected: stats.rejected,
                  }}
                />
              </div>
            </Card>
            <Card className="lg:col-span-2">
              <CardHeader title="Most frequent issues" subtitle="Failed checks across all cases" />
              <div className="px-5 py-5">
                <RankedBars rows={stats.top_issues.map((t) => ({ label: t.title, value: t.count, hint: t.code }))} />
              </div>
            </Card>
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader
                title="Recent submissions"
                action={
                  <Link href="/cases" className="flex items-center gap-1 text-[13px] font-medium text-brand-600 hover:text-brand-700">
                    All cases <IconArrowRight size={14} />
                  </Link>
                }
              />
              {stats.recent_cases.length === 0 ? (
                <Empty title="Nothing submitted yet" />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {stats.recent_cases.map((c) => (
                    <li key={c.id}>
                      <Link href={`/cases/${c.id}`} className="flex items-center gap-4 px-5 py-3 hover:bg-slate-50">
                        <span className="w-20 shrink-0 font-mono text-xs text-slate-500">{c.ref}</span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-slate-900">{c.legal_name}</span>
                          <span className="block truncate text-xs text-slate-500">
                            {[c.city, c.state].filter(Boolean).join(", ") || "—"} · {c.source === "demo-scenario" ? "demo scenario" : "web form"}
                          </span>
                        </span>
                        <span className="hidden w-24 text-right text-xs text-slate-500 sm:block">{timeAgo(c.created_at)}</span>
                        <span className="w-36 text-right">
                          <StatusBadge status={c.status} owner={c.pending_owner} />
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card>
              <CardHeader title="Recent activity" subtitle="From the audit trail" />
              {stats.activity.length === 0 ? (
                <Empty title="No activity yet" />
              ) : (
                <ol className="space-y-0 px-5 py-3">
                  {stats.activity.map((a, i) => (
                    <li key={i} className="flex gap-3 py-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300" />
                      <div className="min-w-0 text-[13px]">
                        <Link href={`/cases/${a.case_id}`} className="font-medium text-slate-900 hover:text-brand-600">
                          {a.ref}
                        </Link>{" "}
                        <span className="text-slate-600">
                          {EVENT_TEXT[a.event] ?? a.event}
                          {a.event === "decision.recorded" && a.details?.status ? ` · ${String(a.details.status).toLowerCase()}` : ""}
                          {a.event === "review.recorded" ? ` by ${a.actor}` : ""}
                        </span>
                        <div className="truncate text-xs text-slate-400">
                          {a.legal_name} · {timeAgo(a.at)}
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </Card>
          </div>
        </>
      )}
    </>
  );
}
