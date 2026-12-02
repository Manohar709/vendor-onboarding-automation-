"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AuditTrail, ChecksTable, ComparisonTable, DocumentsPanel, FollowUpCard, IssueList, ReviewPanel, Timeline } from "@/components/case";
import { IconAlert, IconCheck, IconClock, IconUser, IconX, Spinner } from "@/components/icons";
import { Card, CardHeader, ErrorBanner, ResultIcon, Skeleton, StatusBadge, Tag } from "@/components/ui";
import { api, type CaseDetail, type Check, type Step } from "@/lib/api";
import { cx, dateTime, ms } from "@/lib/format";

type Live = { status: CaseDetail["status"]; steps: Step[]; checks: Check[]; decision_reason: string | null; pending_owner: CaseDetail["pending_owner"] };

const TABS = ["Summary", "Field comparison", "All checks", "Documents & extraction", "Audit trail"] as const;

function DecisionBanner({ data }: { data: CaseDetail }) {
  const key = data.status === "PENDING" ? `PENDING_${data.pending_owner ?? "REVIEW"}` : data.status;
  const conf = {
    APPROVED: { cls: "border-emerald-200 bg-emerald-50", icon: <IconCheck size={20} />, iconCls: "bg-emerald-600 text-white", title: "Approved", next: "All required checks passed. A reviewer can activate this vendor in the vendor master." },
    REJECTED: { cls: "border-red-200 bg-red-50", icon: <IconX size={20} />, iconCls: "bg-red-600 text-white", title: "Rejected", next: "A hard-failure rule was triggered. Confirm and send the rejection notice; do not create the vendor." },
    PENDING_VENDOR: { cls: "border-amber-200 bg-amber-50", icon: <IconClock size={20} />, iconCls: "bg-amber-400 text-slate-900", title: "Pending — awaiting vendor", next: "Send the follow-up request below. The vendor resubmits and the case is processed again." },
    PENDING_REVIEW: { cls: "border-orange-200 bg-orange-50", icon: <IconUser size={20} />, iconCls: "bg-orange-400 text-slate-900", title: "Pending — manual review", next: "Not auto-approved. A procurement reviewer must examine the flagged items and record a review." },
  }[key] ?? { cls: "border-slate-200 bg-slate-50", icon: <IconAlert size={20} />, iconCls: "bg-slate-600 text-white", title: data.status, next: "" };
  const rule = data.steps.find((s) => s.key === "decision")?.output?.rule as string | undefined;
  return (
    <div className={cx("vg-enter rounded-xl border px-5 py-4", conf.cls)}>
      <div className="flex gap-4">
        <span className={cx("flex h-10 w-10 shrink-0 items-center justify-center rounded-full", conf.iconCls)}>{conf.icon}</span>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-slate-900">{conf.title}</h2>
            {rule && <Tag>{rule}</Tag>}
            {data.policy_version && <Tag>policy {data.policy_version}</Tag>}
          </div>
          <p className="mt-1 text-[14px] text-slate-800">{data.decision_reason}</p>
          <p className="mt-2 text-[13px] text-slate-600">
            <span className="font-medium text-slate-700">Next action: </span>
            {conf.next}
          </p>
        </div>
      </div>
    </div>
  );
}

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<CaseDetail | null>(null);
  const [live, setLive] = useState<Live | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Summary");
  const esRef = useRef<EventSource | null>(null);

  const load = useCallback(() => {
    api.case(id).then(
      (d) => (setData(d), setError(null)),
      (e) => setError(e.message),
    );
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // Live progress via Server-Sent Events while the case is processing.
  const processing = data?.status === "PROCESSING";
  useEffect(() => {
    if (!processing) return;
    let poll: ReturnType<typeof setInterval> | null = null;
    const es = new EventSource(api.streamUrl(id));
    esRef.current = es;
    es.addEventListener("progress", (ev) => setLive(JSON.parse((ev as MessageEvent).data)));
    es.addEventListener("done", () => {
      es.close();
      load();
    });
    es.onerror = () => {
      // Fall back to polling if the stream drops.
      es.close();
      if (!poll) poll = setInterval(load, 1200);
    };
    return () => {
      es.close();
      if (poll) clearInterval(poll);
    };
  }, [processing, id, load]);

  if (error && !data) return <ErrorBanner message={error} onRetry={load} />;
  if (!data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-80" />
        <div className="grid gap-5 lg:grid-cols-[340px_1fr]">
          <Skeleton className="h-[520px]" />
          <Skeleton className="h-[520px]" />
        </div>
      </div>
    );
  }

  const steps = processing && live ? live.steps : data.steps;
  const checks = processing && live ? live.checks : data.checks;
  const done = !processing;
  const totalMs = data.processing_ms;

  return (
    <>
      <div className="mb-5">
        <Link href="/cases" className="text-[13px] text-slate-500 hover:text-slate-700">← Cases</Link>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-[22px] font-semibold tracking-tight text-slate-900">{data.legal_name}</h1>
              <StatusBadge status={processing && live ? live.status : data.status} owner={processing && live ? live.pending_owner : data.pending_owner} size="lg" />
              {data.review_state === "REVIEWED" && <Tag tone="brand">Human-reviewed</Tag>}
            </div>
            <p className="mt-1 text-[13px] text-slate-500">
              <span className="font-mono">{data.ref}</span> · submitted {dateTime(data.created_at)} via{" "}
              {data.source === "demo-scenario" ? `demo scenario “${data.scenario_key}”` : "vendor web form"}
              {totalMs != null && ` · processed in ${ms(totalMs)}`}
            </p>
          </div>
        </div>
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-[340px_1fr]">
        {/* Live processing view */}
        <Card className="lg:sticky lg:top-16">
          <CardHeader
            title="Processing run"
            subtitle={processing ? "Live — each stage updates as it executes" : "Completed pipeline execution"}
            action={processing ? <Spinner size={16} className="text-brand-600" /> : undefined}
          />
          <div className="px-5 pt-5 pb-1">
            <Timeline steps={steps} live={processing} />
          </div>
        </Card>

        <div className="min-w-0 space-y-5">
          {processing ? (
            <Card>
              <CardHeader title="Live check feed" subtitle={`${checks.length} checks recorded so far — the decision is made only after all stages finish`} />
              <ul className="max-h-[560px] divide-y divide-slate-100 overflow-auto">
                {[...checks].reverse().map((c) => (
                  <li key={`${c.code}-${c.seq}`} className="vg-enter flex items-start gap-3 px-5 py-2.5">
                    <ResultIcon result={c.result} />
                    <div className="min-w-0">
                      <div className="text-[13px] font-medium text-slate-800">{c.title}</div>
                      <div className="text-[12.5px] text-slate-600">{c.message}</div>
                    </div>
                  </li>
                ))}
                {checks.length === 0 && (
                  <li className="flex items-center gap-2 px-5 py-6 text-[13px] text-slate-500">
                    <Spinner size={14} /> Starting pipeline…
                  </li>
                )}
              </ul>
            </Card>
          ) : (
            <>
              <DecisionBanner data={data} />
              <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
                {TABS.map((t) => (
                  <button
                    key={t}
                    onClick={() => setTab(t)}
                    className={cx(
                      "-mb-px border-b-2 px-3 py-2 text-[13.5px] whitespace-nowrap transition-colors",
                      tab === t ? "border-brand-600 font-medium text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800",
                    )}
                  >
                    {t}
                    {t === "All checks" && <span className="ml-1.5 text-[11px] text-slate-400">{checks.filter((c) => c.result !== "SKIP").length}</span>}
                  </button>
                ))}
              </div>

              {tab === "Summary" && (
                <>
                  <Card>
                    <CardHeader title="Why this decision" subtitle="Failed and flagged checks, with the values that were compared" />
                    <div className="px-5 py-4">
                      <IssueList checks={checks} />
                    </div>
                  </Card>
                  {data.follow_up && <FollowUpCard followUp={data.follow_up} status={data.status} />}
                  {data.reviewer_summary && (
                    <Card>
                      <CardHeader title="Reviewer summary" subtitle={data.llm_used ? "AI-polished from deterministic findings" : "Generated from deterministic findings"} />
                      <pre className="px-5 py-4 font-sans text-[13px] leading-relaxed whitespace-pre-wrap text-slate-700">{data.reviewer_summary}</pre>
                    </Card>
                  )}
                  {done && <ReviewPanel data={data} onUpdated={setData} />}
                </>
              )}
              {tab === "Field comparison" && (
                <Card>
                  <CardHeader title="Field-by-field comparison" subtitle="What the vendor declared vs what each document says" />
                  <div className="px-5 py-4"><ComparisonTable rows={data.comparison} /></div>
                </Card>
              )}
              {tab === "All checks" && (
                <Card>
                  <CardHeader title="All checks" subtitle="Grouped by validation layer" />
                  <div className="px-5 py-4"><ChecksTable checks={checks} /></div>
                </Card>
              )}
              {tab === "Documents & extraction" && (
                <Card>
                  <CardHeader title="Documents & extracted fields" subtitle="Text layer is read directly; scanned pages and images go through OCR" />
                  <div className="px-5 py-4"><DocumentsPanel docs={data.documents} fields={data.fields} /></div>
                </Card>
              )}
              {tab === "Audit trail" && (
                <Card>
                  <CardHeader title="Audit trail" subtitle="Every stage, decision and human action, in order" />
                  <div className="px-6 py-5"><AuditTrail events={data.audit} /></div>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}
