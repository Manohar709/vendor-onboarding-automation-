"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { IconPlus, IconSearch } from "@/components/icons";
import { Card, Empty, ErrorBanner, LinkButton, PageHeader, Skeleton, StatusBadge, Tag } from "@/components/ui";
import { api, type CaseSummary } from "@/lib/api";
import { cx, dateTime, ms } from "@/lib/format";

const FILTERS = [
  { v: "", l: "All" },
  { v: "APPROVED", l: "Approved" },
  { v: "PENDING_VENDOR", l: "Pending · vendor" },
  { v: "PENDING_REVIEW", l: "Pending · review" },
  { v: "REJECTED", l: "Rejected" },
  { v: "PROCESSING", l: "Processing" },
];

export default function CasesPage() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<CaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const t = setTimeout(() => {
      api.cases({ status, q: q.trim() || undefined }).then(
        (r) => alive && (setRows(r), setError(null)),
        (e) => alive && setError(e.message),
      );
    }, 200);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [status, q]);

  return (
    <>
      <PageHeader
        title="Cases"
        subtitle="Every onboarding submission and its processing outcome."
        actions={<LinkButton href="/submit"><IconPlus size={15} /> New submission</LinkButton>}
      />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3">
          <div className="relative w-full max-w-xs">
            <IconSearch size={15} className="absolute top-1/2 left-3 -translate-y-1/2 text-slate-400" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search company or case ref…"
              aria-label="Search cases"
              className="h-9 w-full rounded-lg border border-slate-300 pr-3 pl-9 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
            />
          </div>
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter by status">
            {FILTERS.map((f) => (
              <button
                key={f.v}
                role="tab"
                aria-selected={status === f.v}
                onClick={() => setStatus(f.v)}
                className={cx(
                  "rounded-full px-3 py-1 text-[12.5px] transition-colors",
                  status === f.v ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200",
                )}
              >
                {f.l}
              </button>
            ))}
          </div>
        </div>
        {error && <div className="p-4"><ErrorBanner message={error} /></div>}
        {!rows ? (
          <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : rows.length === 0 ? (
          <Empty title={q || status ? "No cases match these filters" : "No cases yet"}>
            {q || status ? "Try clearing the search or filter." : "Submit a vendor or run a demo scenario to create the first case."}
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-slate-200 text-[11.5px] tracking-wide text-slate-500 uppercase">
                  <th className="px-4 py-2.5 font-medium">Case</th>
                  <th className="px-4 py-2.5 font-medium">Vendor</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Reason</th>
                  <th className="px-4 py-2.5 font-medium">Submitted</th>
                  <th className="px-4 py-2.5 text-right font-medium">Run time</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="px-4 py-3 align-top">
                      <Link href={`/cases/${c.id}`} className="font-mono text-[12.5px] font-medium whitespace-nowrap text-brand-600 hover:underline">{c.ref}</Link>
                    </td>
                    <td className="px-4 py-3 align-top">
                      <Link href={`/cases/${c.id}`} className="font-medium text-slate-900 hover:text-brand-600">{c.legal_name}</Link>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-slate-500">
                        {[c.city, c.state].filter(Boolean).join(", ") || "—"}
                        {c.source === "demo-scenario" && <Tag>demo</Tag>}
                        {c.review_state === "REVIEWED" && <Tag tone="brand">reviewed</Tag>}
                      </div>
                    </td>
                    <td className="px-4 py-3 align-top"><StatusBadge status={c.status} owner={c.pending_owner} /></td>
                    <td className="max-w-[360px] px-4 py-3 align-top text-[12.5px] text-slate-600"><span className="line-clamp-2">{c.decision_reason ?? "—"}</span></td>
                    <td className="tnum px-4 py-3 align-top whitespace-nowrap text-slate-600">{dateTime(c.created_at)}</td>
                    <td className="tnum px-4 py-3 text-right align-top text-slate-600">{ms(c.processing_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
