"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { IconDownload, IconPlay, IconScan, Spinner } from "@/components/icons";
import { Button, Card, ErrorBanner, PageHeader, Skeleton, StatusBadge, Tag } from "@/components/ui";
import { api, type Scenario } from "@/lib/api";
import { DOC_SHORT } from "@/lib/format";

export default function ScenariosPage() {
  const router = useRouter();
  const [items, setItems] = useState<Scenario[] | null>(null);
  const [running, setRunning] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.scenarios().then(setItems, (e) => setError(e.message));
  }, []);

  const run = async (key: string) => {
    setRunning(key);
    setError(null);
    try {
      const res = await api.runScenario(key);
      router.push(`/cases/${res.id}`);
    } catch (e) {
      setError((e as Error).message);
      setRunning(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Demo scenarios"
        subtitle={
          <>
            Prepared, deterministic test vendors. <b>Run</b> generates the scenario&apos;s documents as real PDF and scanned files and submits them through
            the same submission service as the web form, with no shortcuts. All companies, banks and identifiers are fictional.
          </>
        }
      />
      {error && <div className="mb-4"><ErrorBanner message={error} /></div>}
      <div className="grid gap-4 lg:grid-cols-2">
        {!items && Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-56" />)}
        {items?.map((s, i) => (
          <Card key={s.key} className="flex flex-col">
            <div className="flex-1 px-5 py-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-[11.5px] font-medium tracking-wide text-slate-400 uppercase">Scenario {i + 1}</div>
                  <h2 className="mt-0.5 text-[16px] font-semibold text-slate-900">{s.title}</h2>
                </div>
                <div className="text-right">
                  <div className="mb-1 text-[11px] text-slate-400">Expected</div>
                  <StatusBadge status={s.expected_status} owner={s.key === "missing-document" ? "VENDOR" : s.key === "bank-name-mismatch" ? "REVIEW" : null} />
                </div>
              </div>
              <p className="mt-2 text-[13.5px] text-slate-700">{s.summary}</p>
              <p className="mt-2 text-[12.5px] text-slate-500"><span className="font-medium text-slate-600">Demonstrates:</span> {s.demonstrates}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {["COI", "GST_CERT", "BANK_PROOF"].map((slot) =>
                  s.documents.includes(slot) ? (
                    <a key={slot} href={api.scenarioFileUrl(s.key, slot)} className="inline-flex" title="Download the generated file">
                      <Tag tone={s.scanned.includes(slot) ? "brand" : "slate"}>
                        {s.scanned.includes(slot) ? <IconScan size={10} /> : <IconDownload size={10} />}
                        {DOC_SHORT[slot]}
                        {s.scanned.includes(slot) ? " (scanned)" : ""}
                      </Tag>
                    </a>
                  ) : (
                    <Tag key={slot} tone="violet">no {DOC_SHORT[slot].toLowerCase()}</Tag>
                  ),
                )}
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 border-t border-slate-100 px-5 py-3">
              <Link href={`/submit?scenario=${s.key}`} className="rounded-lg px-3 py-1.5 text-[13px] font-medium text-slate-600 hover:bg-slate-100">
                Open in submission form
              </Link>
              <Button size="sm" onClick={() => run(s.key)} disabled={!!running}>
                {running === s.key ? <Spinner size={13} /> : <IconPlay size={12} />} Run through pipeline
              </Button>
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}
