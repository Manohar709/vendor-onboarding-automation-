"use client";

import { useEffect, useState } from "react";
import { Card, CardHeader, ErrorBanner, OutcomeTag, PageHeader, Skeleton } from "@/components/ui";
import { api, type PolicyInfo } from "@/lib/api";

const CAT: Record<string, string> = {
  COMPLETENESS: "A · Submission completeness",
  DOCUMENT: "B · Document processing",
  FIELD: "C · Field format validation",
  CONSISTENCY: "D · Cross-document consistency",
  DUPLICATE: "E · Duplicate detection",
  SYSTEM: "System",
};

export default function PolicyPage() {
  const [p, setP] = useState<PolicyInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.policy().then(setP, (e) => setError(e.message));
  }, []);
  if (error) return <ErrorBanner message={error} />;
  if (!p) return <Skeleton className="h-96" />;
  return (
    <>
      <PageHeader
        title="Onboarding policy"
        subtitle={<>Every rule the decision engine applies, and what a failure does. Version <span className="font-mono">{p.version}</span>, defined in one file (<span className="font-mono">backend/app/rules/policy.py</span>).</>}
      />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader title="Decision rules" subtitle="Evaluated in order; first match wins. No LLM involved." />
          <ol className="space-y-2 px-5 py-4 text-[13px] text-slate-700">
            {p.decision_rules.map((r) => <li key={r} className="rounded-lg bg-slate-50 px-3 py-2 font-mono text-[12px]">{r}</li>)}
          </ol>
          <div className="border-t border-slate-100 px-5 py-4 text-[13px]">
            <h3 className="mb-2 font-medium text-slate-900">Thresholds</h3>
            <ul className="space-y-1 text-slate-600">
              <li>Name “similar” threshold: <b>{p.thresholds.name_similar}</b> (similar ≠ match → review)</li>
              <li>Minimum OCR confidence: <b>{Math.round(p.thresholds.min_ocr_confidence * 100)}%</b></li>
              <li>Bank proof max age: <b>{p.thresholds.bank_proof_max_age_days} days</b></li>
              <li>Max upload size: <b>{p.thresholds.max_upload_mb} MB</b></li>
            </ul>
            <h3 className="mt-4 mb-2 font-medium text-slate-900">Required documents</h3>
            <ul className="list-disc space-y-1 pl-5 text-slate-600">
              {p.required_documents.map((d) => <li key={d.type}>{d.label}</li>)}
            </ul>
            <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-[12px] text-amber-900">
              Scope: format, checksum and consistency checks on submitted data. No government registry, bank or sanctions verification is performed.
            </p>
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Check catalogue" subtitle={`${p.checks.length} checks · effect when the check fails`} />
          <div className="space-y-5 px-5 py-4">
            {Object.entries(CAT).map(([cat, label]) => (
              <div key={cat}>
                <h3 className="mb-2 text-[12px] font-semibold tracking-wide text-slate-500 uppercase">{label}</h3>
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {p.checks.filter((c) => c.category === cat).map((c) => (
                    <li key={c.code} className="grid gap-1 px-3 py-2.5 sm:grid-cols-[1fr_150px]">
                      <div>
                        <div className="text-[13px] font-medium text-slate-800">{c.title} <span className="ml-1 font-mono text-[10.5px] font-normal text-slate-400">{c.code}</span></div>
                        <p className="text-[12.5px] text-slate-500">{c.rationale}</p>
                      </div>
                      <div className="sm:text-right"><OutcomeTag outcome={c.on_fail} /></div>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}
