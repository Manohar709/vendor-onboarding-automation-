"use client";

import { useState } from "react";
import { api, type AuditEvent, type CaseDetail, type Check, type ComparisonRow, type DocumentInfo, type FieldInfo, type FollowUp, type Step } from "@/lib/api";
import { cx, dateTime, DOC_SHORT, FIELD_LABELS, kb, ms, pct } from "@/lib/format";
import { IconCopy, IconEye, IconFile, IconInfo, IconMail, IconScan } from "./icons";
import { Button, Card, CardHeader, Empty, ErrorBanner, OutcomeTag, ResultIcon, StepIcon, Tag } from "./ui";

/* ------------------------------------------------------------------ timeline */
export function Timeline({ steps, live }: { steps: Step[]; live: boolean }) {
  return (
    <ol className="relative">
      {steps.map((s, i) => {
        const last = i === steps.length - 1;
        return (
          <li key={s.key} className="relative flex gap-3 pb-5">
            {!last && (
              <span
                className={cx(
                  "absolute top-7 left-[13px] h-[calc(100%-28px)] w-0.5",
                  s.status === "QUEUED" || s.status === "RUNNING" ? "bg-slate-200" : "bg-slate-300",
                )}
              />
            )}
            <StepIcon status={s.status} />
            <div className="min-w-0 flex-1 pt-0.5">
              <div className="flex items-baseline justify-between gap-2">
                <span className={cx("text-[13.5px] font-medium", s.status === "QUEUED" ? "text-slate-400" : "text-slate-900")}>
                  <span className="mr-1.5 text-slate-400 tnum">{s.seq}.</span>
                  {s.name}
                </span>
                <span className="tnum shrink-0 text-[11px] text-slate-400">
                  {s.status === "RUNNING" ? (live ? "running…" : "") : s.duration_ms != null ? ms(s.duration_ms) : ""}
                </span>
              </div>
              {s.summary && <p className="vg-enter mt-0.5 text-[12.5px] leading-snug text-slate-600">{s.summary}</p>}
              {s.status === "RUNNING" && s.key === "extraction" && (
                <p className="mt-0.5 text-[12px] text-brand-600">Reading documents — scanned pages go through OCR…</p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/* ------------------------------------------------------------------ compare */
export function CompareCard({ check }: { check: Check }) {
  const c = check.details?.compare;
  if (!c) return null;
  const bad = check.result === "FAIL";
  return (
    <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto_1fr] sm:items-stretch">
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
        <div className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">{c.a_label}</div>
        <div className="mt-0.5 font-mono text-[13px] break-words text-slate-900">{c.a_value ?? "—"}</div>
      </div>
      <div className="flex items-center justify-center">
        <span className={cx("rounded-full px-2 py-0.5 text-[11px] font-semibold", bad ? "bg-red-100 text-red-700" : check.result === "WARN" ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-700")}>
          {c.verdict === "MATCH" ? "=" : "≠"} {c.verdict.toLowerCase()}
          {c.score != null && c.verdict !== "MATCH" ? ` · ${c.score.toFixed(2)}` : ""}
        </span>
      </div>
      <div className={cx("rounded-lg border px-3 py-2", bad ? "border-red-200 bg-red-50" : "border-slate-200 bg-slate-50")}>
        <div className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">{c.b_label}</div>
        <div className="mt-0.5 font-mono text-[13px] break-words text-slate-900">{c.b_value ?? "—"}</div>
      </div>
      {c.normalized && c.verdict !== "MATCH" && (
        <div className="text-[11.5px] text-slate-500 sm:col-span-3">
          After normalisation: <span className="font-mono">{c.normalized[0]}</span> vs <span className="font-mono">{c.normalized[1]}</span>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ issues */
export function IssueList({ checks }: { checks: Check[] }) {
  const issues = checks.filter((c) => c.result === "FAIL" || c.result === "WARN");
  const order = { REJECT: 0, PENDING_VENDOR: 1, PENDING_REVIEW: 2, NONE: 3 };
  issues.sort((a, b) => order[a.outcome] - order[b.outcome] || a.seq - b.seq);
  if (!issues.length) {
    return (
      <div className="flex items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
        <ResultIcon result="PASS" /> No failed checks. Every check that ran passed.
      </div>
    );
  }
  return (
    <ul className="space-y-3">
      {issues.map((c) => (
        <li key={`${c.code}-${c.seq}`} className="vg-enter rounded-lg border border-slate-200 px-4 py-3">
          <div className="flex items-start gap-3">
            <ResultIcon result={c.result} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium text-slate-900">{c.title}</span>
                <OutcomeTag outcome={c.outcome} />
                <span className="font-mono text-[10.5px] text-slate-400">{c.code}</span>
              </div>
              <p className="mt-1 text-[13px] text-slate-700">{c.message}</p>
              <CompareCard check={c} />
              {c.rationale && (
                <p className="mt-2 flex gap-1.5 text-[12px] text-slate-500">
                  <IconInfo size={13} className="mt-0.5 shrink-0" /> Why this policy: {c.rationale}
                </p>
              )}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------ all checks */
const CATEGORY_LABEL: Record<string, string> = {
  COMPLETENESS: "A · Submission completeness",
  DOCUMENT: "B · Document processing",
  FIELD: "C · Field format validation",
  CONSISTENCY: "D · Cross-document consistency",
  DUPLICATE: "E · Duplicate detection",
  SYSTEM: "System",
};

export function ChecksTable({ checks }: { checks: Check[] }) {
  const [showSkipped, setShowSkipped] = useState(false);
  const groups = Object.keys(CATEGORY_LABEL)
    .map((cat) => ({ cat, items: checks.filter((c) => c.category === cat && (showSkipped || c.result !== "SKIP")) }))
    .filter((g) => g.items.length);
  const skipped = checks.filter((c) => c.result === "SKIP").length;
  return (
    <div>
      <div className="mb-3 flex items-center justify-between text-[13px] text-slate-500">
        <span>
          {checks.filter((c) => c.result === "PASS").length} passed · {checks.filter((c) => c.result === "FAIL").length} failed ·{" "}
          {checks.filter((c) => c.result === "WARN").length} warnings · {skipped} not run
        </span>
        {skipped > 0 && (
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={showSkipped} onChange={(e) => setShowSkipped(e.target.checked)} /> Show checks not run
          </label>
        )}
      </div>
      <div className="space-y-5">
        {groups.map((g) => (
          <div key={g.cat}>
            <h3 className="mb-2 text-[12px] font-semibold tracking-wide text-slate-500 uppercase">{CATEGORY_LABEL[g.cat]}</h3>
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {g.items.map((c) => (
                <li key={`${c.code}-${c.seq}`} className="flex items-start gap-3 px-3 py-2.5">
                  <ResultIcon result={c.result} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-[13px]">
                      <span className="font-medium text-slate-800">{c.title}</span>
                      {c.result === "FAIL" && <OutcomeTag outcome={c.outcome} />}
                    </div>
                    <p className="text-[12.5px] text-slate-600">{c.message}</p>
                  </div>
                  <span className="hidden shrink-0 font-mono text-[10.5px] text-slate-400 sm:block">{c.code}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="mt-4 text-[12px] text-slate-500">
        Format checks validate structure and checksums only. No government registry, bank or sanctions service was queried.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ comparison */
const ID_ROWS = new Set(["GSTIN", "PAN", "CIN", "Bank account", "IFSC"]);

function CellView({ cell, mono }: { cell: ComparisonRow["COI"]; mono: boolean }) {
  if (!cell) return <span className="text-slate-300">—</span>;
  return (
    <div>
      <div className={cx("text-[12.5px] break-words text-slate-800", mono && "font-mono text-[12px]")}>{cell.value}</div>
      <div className="mt-0.5 flex items-center gap-1 text-[10.5px] text-slate-400">
        {cell.method === "ocr" ? <IconScan size={10} /> : null}
        {cell.method} · p.{cell.page} · {pct(cell.confidence)}
      </div>
    </div>
  );
}

export function ComparisonTable({ rows }: { rows: ComparisonRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] table-fixed text-left text-[13px]">
        <thead>
          <tr className="border-b border-slate-200 text-[11.5px] tracking-wide text-slate-500 uppercase">
            <th className="w-[92px] py-2 pr-3 font-medium">Field</th>
            <th className="py-2 pr-3 font-medium">Submitted (form)</th>
            <th className="py-2 pr-3 font-medium">Incorp. cert.</th>
            <th className="py-2 pr-3 font-medium">GST certificate</th>
            <th className="py-2 pr-3 font-medium">Bank proof</th>
            <th className="w-[84px] py-2 font-medium">Result</th>
          </tr>
        </thead>
        <tbody className="align-top">
          {rows.map((r) => (
            <tr key={r.field} className={cx("border-b border-slate-100", r.status === "FAIL" && "bg-red-50/50")}>
              <td className="py-2.5 pr-3 font-medium text-slate-700">{r.field}</td>
              <td className={cx("py-2.5 pr-3 text-[12.5px] break-words text-slate-800", ID_ROWS.has(r.field) && "font-mono text-[12px]")}>{r.form || <span className="text-slate-300">—</span>}</td>
              <td className="py-2.5 pr-3"><CellView cell={r.COI} mono={ID_ROWS.has(r.field)} /></td>
              <td className="py-2.5 pr-3"><CellView cell={r.GST_CERT} mono={ID_ROWS.has(r.field)} /></td>
              <td className="py-2.5 pr-3"><CellView cell={r.BANK_PROOF} mono={ID_ROWS.has(r.field)} /></td>
              <td className="py-2.5">
                <span className="flex items-center gap-1.5 text-[12px] text-slate-600">
                  <ResultIcon result={r.status} size={12} />
                  {{ PASS: "Match", FAIL: "Mismatch", WARN: "Partial", SKIP: "n/a" }[r.status]}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-[12px] text-slate-500">
        Bank account, PAN and GSTIN values are masked. Each extracted value shows how it was read (text layer or OCR), its page and its confidence.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ documents */
const DOC_ID_FIELDS = new Set(["cin", "pan", "gstin", "account_number", "ifsc"]);
export function DocumentsPanel({ docs, fields }: { docs: DocumentInfo[]; fields: FieldInfo[] }) {
  if (!docs.length) return <Empty title="No documents were uploaded" />;
  return (
    <div className="space-y-4">
      {docs.map((d) => {
        const f = fields.filter((x) => x.document_id === d.id);
        const wrongSlot = d.detected_type && d.detected_type !== d.slot;
        return (
          <div key={d.id} className="flex flex-col rounded-lg border border-slate-200">
            <div className="flex items-start gap-3 border-b border-slate-100 px-4 py-3">
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                <IconFile size={16} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium text-slate-900">{d.slot_label}</div>
                <div className="truncate text-[11.5px] text-slate-500" title={d.original_filename}>
                  {d.original_filename} · {kb(d.size_bytes)}
                </div>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5 px-4 pt-3">
              <Tag tone={d.status === "PROCESSED" ? "slate" : "violet"}>{d.status.toLowerCase()}</Tag>
              {d.extraction_method && (
                <Tag tone="brand">
                  {d.extraction_method === "ocr" ? <IconScan size={10} /> : null}
                  {d.extraction_method}
                </Tag>
              )}
              {d.ocr_confidence != null && <Tag>OCR conf. {pct(d.ocr_confidence)}</Tag>}
              {d.pages != null && <Tag>{d.pages} page{d.pages === 1 ? "" : "s"}</Tag>}
              {d.detected_type && <Tag tone={wrongSlot ? "violet" : "slate"}>detected: {DOC_SHORT[d.detected_type] ?? d.detected_type.toLowerCase()}</Tag>}
            </div>
            {(d.upload_error || d.error) && <p className="mx-4 mt-2 rounded bg-red-50 px-2 py-1.5 text-[12px] text-red-700">{d.upload_error || d.error}</p>}
            <dl className="grid flex-1 gap-x-6 gap-y-2 px-4 py-3 sm:grid-cols-2">
              {f.length === 0 && <p className="text-[12px] text-slate-400">No fields extracted.</p>}
              {f.map((x) => (
                <div key={x.field} className="grid grid-cols-[120px_1fr] gap-2 text-[12.5px]">
                  <dt className="text-slate-500">{FIELD_LABELS[x.field] ?? x.field}</dt>
                  <dd className="min-w-0">
                    <span className={cx("break-words text-slate-800", DOC_ID_FIELDS.has(x.field) && "font-mono text-[12px]")}>{x.value}</span>
                    <span className="ml-1.5 text-[10.5px] text-slate-400" title={x.snippet ?? undefined}>
                      {pct(x.confidence)}
                      {x.method === "llm-assisted" ? " · LLM-located" : ""}
                    </span>
                  </dd>
                </div>
              ))}
            </dl>
            {d.has_file && (
              <a
                href={api.documentUrl(d.id)}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-center gap-1.5 border-t border-slate-100 py-2 text-[12.5px] font-medium text-brand-600 hover:bg-slate-50"
              >
                <IconEye size={14} /> View original file
              </a>
            )}
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ follow-up */
export function FollowUpCard({ followUp, status }: { followUp: FollowUp; status: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(`Subject: ${followUp.subject}\n\n${followUp.body}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return (
    <Card>
      <CardHeader
        title={status === "APPROVED" ? "Vendor notification" : status === "REJECTED" ? "Rejection notice" : "Follow-up request to vendor"}
        subtitle={`Draft — not sent · generated by ${followUp.generated_by}${followUp.requires_reviewer_approval ? " · requires reviewer approval before sending" : ""}`}
        action={
          <Button variant="secondary" size="sm" onClick={copy}>
            <IconCopy size={13} /> {copied ? "Copied" : "Copy"}
          </Button>
        }
      />
      <div className="px-5 py-4">
        <div className="mb-3 flex items-center gap-2 text-[13px]">
          <IconMail size={14} className="text-slate-400" />
          <span className="font-medium text-slate-900">{followUp.subject}</span>
        </div>
        <pre className="font-sans text-[13px] leading-relaxed whitespace-pre-wrap text-slate-700">{followUp.body}</pre>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ audit */
export function AuditTrail({ events }: { events: AuditEvent[] }) {
  return (
    <ol className="relative space-y-0 border-l border-slate-200 pl-5">
      {events.map((e) => (
        <li key={e.id} className="relative pb-3">
          <span className={cx("absolute top-1.5 -left-[25px] h-2.5 w-2.5 rounded-full ring-2 ring-white", e.actor === "system" ? "bg-slate-400" : "bg-brand-500")} />
          <div className="flex flex-wrap items-baseline gap-x-2 text-[13px]">
            <span className="font-mono text-[12px] text-slate-800">{e.event}</span>
            <span className="text-slate-500">by {e.actor}</span>
            <span className="tnum text-[11.5px] text-slate-400">{dateTime(e.at)}</span>
          </div>
          {e.details && Object.keys(e.details).length > 0 && (
            <div className="mt-0.5 font-mono text-[11px] break-all text-slate-500">
              {Object.entries(e.details)
                .filter(([, v]) => v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0))
                .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join(",") : String(v)}`)
                .join("  ")}
            </div>
          )}
        </li>
      ))}
    </ol>
  );
}

/* ------------------------------------------------------------------ review */
const ACTIONS = [
  { v: "REVIEWED_OK", l: "Reviewed — OK to proceed" },
  { v: "REQUEST_INFO", l: "Request information from vendor" },
  { v: "ESCALATE", l: "Escalate (suspected fraud / compliance)" },
  { v: "NOTE", l: "Add note only" },
];

export function ReviewPanel({ data, onUpdated }: { data: CaseDetail; onUpdated: (c: CaseDetail) => void }) {
  const [reviewer, setReviewer] = useState("");
  const [action, setAction] = useState(data.status === "PENDING" ? "REQUEST_INFO" : "NOTE");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onUpdated(await api.review(data.id, { reviewer, action, note }));
      setNote("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader title="Reviewer workflow" subtitle="Human review is recorded alongside the automated decision — it never overwrites it." />
      <div className="px-5 py-4">
        {data.reviews.length > 0 && (
          <ul className="mb-4 space-y-2">
            {data.reviews.map((r) => (
              <li key={r.id} className="rounded-lg bg-slate-50 px-3 py-2 text-[13px]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{r.reviewer}</span>
                  <Tag tone="brand">{ACTIONS.find((a) => a.v === r.action)?.l ?? r.action}</Tag>
                  <span className="text-[11.5px] text-slate-400">{dateTime(r.created_at)}</span>
                </div>
                <p className="mt-1 text-slate-700">{r.note}</p>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <label className="text-[12.5px] font-medium text-slate-700">
            Reviewer
            <input required minLength={2} maxLength={80} value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Your name" className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-3 text-sm font-normal focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none" />
          </label>
          <label className="text-[12.5px] font-medium text-slate-700">
            Action
            <select value={action} onChange={(e) => setAction(e.target.value)} className="mt-1 h-9 w-full rounded-lg border border-slate-300 bg-white px-2 text-sm font-normal focus:border-brand-500 focus:outline-none">
              {ACTIONS.map((a) => (
                <option key={a.v} value={a.v}>{a.l}</option>
              ))}
            </select>
          </label>
          <label className="text-[12.5px] font-medium text-slate-700 sm:col-span-2">
            Note
            <textarea required minLength={3} maxLength={2000} rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you check and what did you decide?" className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-normal focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none" />
          </label>
          {error && <div className="sm:col-span-2"><ErrorBanner message={error} /></div>}
          <div className="flex items-center justify-between gap-3 sm:col-span-2">
            <span className="text-[12px] text-slate-500">Automated status stays <b>{data.status}</b>; this note is added to the audit trail.</span>
            <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Record review"}</Button>
          </div>
        </form>
      </div>
    </Card>
  );
}
