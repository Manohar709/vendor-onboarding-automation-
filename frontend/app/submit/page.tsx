"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { IconAlert, IconFile, IconFlask, IconUpload, IconX, Spinner } from "@/components/icons";
import { Button, Card, ErrorBanner, PageHeader } from "@/components/ui";
import { api, type Scenario } from "@/lib/api";
import { cx, kb } from "@/lib/format";

const STATES = [
  "Delhi", "Goa", "Gujarat", "Haryana", "Jammu and Kashmir", "Karnataka", "Kerala", "Madhya Pradesh",
  "Maharashtra", "Punjab", "Rajasthan", "Tamil Nadu", "Telangana", "Uttar Pradesh", "West Bengal",
];
const EMPTY: Record<string, string> = {
  legal_name: "", trade_name: "", cin: "", pan: "", gstin: "", address_line: "", city: "", state: "", pincode: "",
  contact_name: "", contact_email: "", contact_phone: "", bank_account_holder: "", bank_account_number: "",
  bank_ifsc: "", bank_name: "",
};
const REQUIRED = new Set(Object.keys(EMPTY).filter((k) => !["trade_name", "bank_name"].includes(k)));
const SLOTS = [
  { key: "COI", label: "Certificate of Incorporation", hint: "Issued by the Registrar of Companies" },
  { key: "GST_CERT", label: "GST Registration Certificate", hint: "Form GST REG-06 — also serves as address proof" },
  { key: "BANK_PROOF", label: "Bank account proof", hint: "Bank confirmation letter (≤ 180 days) or cancelled cheque" },
];
const MAX_MB = 10;
const ACCEPT = ".pdf,.png,.jpg,.jpeg";

function Field({ name, label, value, onChange, placeholder, hint, type = "text", mono, error }: {
  name: string; label: string; value: string; onChange: (k: string, v: string) => void; placeholder?: string; hint?: string; type?: string; mono?: boolean; error?: string | null;
}) {
  return (
    <label className="block text-[12.5px] font-medium text-slate-700">
      {label}
      {REQUIRED.has(name) && <span className="text-red-500"> *</span>}
      <input
        name={name}
        type={type}
        value={value}
        onChange={(e) => onChange(name, e.target.value)}
        placeholder={placeholder}
        className={cx(
          "mt-1 h-9 w-full rounded-lg border px-3 text-sm font-normal text-slate-900 placeholder:text-slate-400 focus:ring-2 focus:outline-none",
          mono && "font-mono uppercase placeholder:normal-case",
          error ? "border-amber-400 focus:border-amber-500 focus:ring-amber-100" : "border-slate-300 focus:border-brand-500 focus:ring-brand-100",
        )}
      />
      {error ? <span className="mt-1 block text-[11.5px] font-normal text-amber-700">{error}</span> : hint && <span className="mt-1 block text-[11.5px] font-normal text-slate-400">{hint}</span>}
    </label>
  );
}

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-5 border-b border-slate-100 px-6 py-6 last:border-0 lg:grid-cols-[220px_1fr]">
      <div>
        <h2 className="text-[14px] font-semibold text-slate-900">{title}</h2>
        {subtitle && <p className="mt-1 text-[12.5px] text-slate-500">{subtitle}</p>}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">{children}</div>
    </div>
  );
}

function UploadSlot({ slot, file, onFile }: { slot: (typeof SLOTS)[number]; file: File | null; onFile: (f: File | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const ext = file?.name.split(".").pop()?.toLowerCase();
  const problem = file
    ? file.size > MAX_MB * 1048576
      ? `File is ${kb(file.size)} — limit is ${MAX_MB} MB`
      : !["pdf", "png", "jpg", "jpeg"].includes(ext ?? "")
        ? "Unsupported type — use PDF, PNG or JPG"
        : null
    : null;
  return (
    <div
      onDragOver={(e) => (e.preventDefault(), setDrag(true))}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0]);
      }}
      className={cx(
        "rounded-xl border-2 border-dashed p-4 transition-colors sm:col-span-2",
        drag ? "border-brand-500 bg-brand-50" : file ? (problem ? "border-amber-300 bg-amber-50/40" : "border-emerald-300 bg-emerald-50/40") : "border-slate-200 bg-slate-50/50",
      )}
    >
      <input ref={input} type="file" accept={ACCEPT} className="hidden" onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      <div className="flex items-center gap-4">
        <span className={cx("flex h-10 w-10 shrink-0 items-center justify-center rounded-lg", file ? "bg-white text-emerald-600 ring-1 ring-emerald-200" : "bg-white text-slate-400 ring-1 ring-slate-200")}>
          {file ? <IconFile size={18} /> : <IconUpload size={18} />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[13.5px] font-medium text-slate-900">
            {slot.label} <span className="text-red-500">*</span>
          </div>
          {file ? (
            <div className="truncate text-[12px] text-slate-600">
              {file.name} · {kb(file.size)}
              {problem && <span className="ml-2 font-medium text-amber-700">{problem} (the backend will reject it)</span>}
            </div>
          ) : (
            <div className="text-[12px] text-slate-500">{slot.hint} · PDF, PNG or JPG up to {MAX_MB} MB · drag & drop or browse</div>
          )}
        </div>
        {file ? (
          <button type="button" onClick={() => onFile(null)} className="rounded-md p-1.5 text-slate-400 hover:bg-white hover:text-slate-700" aria-label={`Remove ${slot.label}`}>
            <IconX size={16} />
          </button>
        ) : (
          <Button type="button" variant="secondary" size="sm" onClick={() => input.current?.click()}>
            Browse
          </Button>
        )}
      </div>
    </div>
  );
}

function SubmitForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [form, setForm] = useState<Record<string, string>>(EMPTY);
  const [files, setFiles] = useState<Record<string, File | null>>({ COI: null, GST_CERT: null, BANK_PROOF: null });
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [prefilling, setPrefilling] = useState(false);
  const [prefilled, setPrefilled] = useState<string | null>(null);
  const [sampleKey, setSampleKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);

  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }));

  const prefill = async (key: string) => {
    if (!key) return;
    setPrefilling(true);
    setError(null);
    try {
      const sc = scenarios.find((s) => s.key === key) ?? (await api.scenarios()).find((s) => s.key === key);
      const data = await api.scenarioForm(key);
      setForm({ ...EMPTY, ...data });
      // Download the generated synthetic documents and attach them as real uploads.
      const next: Record<string, File | null> = { COI: null, GST_CERT: null, BANK_PROOF: null };
      for (const slot of sc?.documents ?? []) {
        const res = await fetch(api.scenarioFileUrl(key, slot));
        if (!res.ok) continue;
        const blob = await res.blob();
        const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? `${slot.toLowerCase()}.pdf`;
        next[slot] = new File([blob], name, { type: blob.type });
      }
      setFiles(next);
      setPrefilled(sc?.title ?? key);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPrefilling(false);
    }
  };

  useEffect(() => {
    api.scenarios().then(setScenarios, () => {});
  }, []);
  const initial = params.get("scenario");
  useEffect(() => {
    if (initial) {
      setSampleKey(initial);
      prefill(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial]);

  const missingFields = [...REQUIRED].filter((k) => !form[k]?.trim());
  const missingDocs = SLOTS.filter((s) => !files[s.key]);
  const fieldError = (k: string) => (touched && REQUIRED.has(k) && !form[k]?.trim() ? "Required" : null);
  const emailBad = form.contact_email && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(form.contact_email);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.submit(form, files);
      router.push(`/cases/${res.id}`);
    } catch (err) {
      setError((err as Error).message);
      setSubmitting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="New vendor submission"
        subtitle="What a vendor submits through the onboarding portal. The submission is processed automatically and gets a case number."
      />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-violet-200 bg-violet-50/60 px-5 py-4">
        <div className="flex items-start gap-3">
          <IconFlask size={18} className="mt-0.5 text-violet-600" />
          <div>
            <div className="text-[13.5px] font-medium text-slate-900">Fill with a sample vendor</div>
            <div className="text-[12.5px] text-slate-600">
              Loads a fictional vendor and attaches its generated documents as real files. They are uploaded and processed exactly like any other upload.
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {prefilling && <Spinner size={16} className="text-violet-600" />}
          <select
            aria-label="Sample vendor"
            value={sampleKey}
            onChange={(e) => (setSampleKey(e.target.value), prefill(e.target.value))}
            className="h-9 rounded-lg border border-violet-200 bg-white px-2 text-sm text-slate-700"
          >
            <option value="" disabled>Choose a sample…</option>
            {scenarios.map((s) => (
              <option key={s.key} value={s.key}>{s.title}</option>
            ))}
          </select>
        </div>
      </div>
      {prefilled && (
        <p className="-mt-2 mb-4 text-[12.5px] text-violet-700">Loaded sample “{prefilled}”. You can edit any field or replace any file before submitting.</p>
      )}

      <form onSubmit={submit} noValidate>
        <Card>
          <Section title="Company details" subtitle="As registered with the Registrar of Companies.">
            <Field name="legal_name" label="Legal company name" value={form.legal_name} onChange={set} placeholder="e.g. Northwind Analytics Private Limited" error={fieldError("legal_name")} />
            <Field name="trade_name" label="Trade name" value={form.trade_name} onChange={set} placeholder="Optional" />
            <Field name="cin" label="Corporate Identification Number (CIN)" value={form.cin} onChange={set} mono placeholder="21 characters" error={fieldError("cin")} />
          </Section>
          <Section title="Registered address" subtitle="Compared with the principal place of business on the GST certificate.">
            <div className="sm:col-span-2">
              <Field name="address_line" label="Address" value={form.address_line} onChange={set} placeholder="Building, street, area" error={fieldError("address_line")} />
            </div>
            <Field name="city" label="City" value={form.city} onChange={set} error={fieldError("city")} />
            <label className="block text-[12.5px] font-medium text-slate-700">
              State<span className="text-red-500"> *</span>
              <select value={form.state} onChange={(e) => set("state", e.target.value)} className={cx("mt-1 h-9 w-full rounded-lg border bg-white px-2 text-sm font-normal", fieldError("state") ? "border-amber-400" : "border-slate-300")}>
                <option value="">Select state…</option>
                {STATES.map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
            <Field name="pincode" label="PIN code" value={form.pincode} onChange={set} mono placeholder="6 digits" error={fieldError("pincode")} />
          </Section>
          <Section title="Contact" subtitle="Used for follow-up requests.">
            <Field name="contact_name" label="Contact person" value={form.contact_name} onChange={set} error={fieldError("contact_name")} />
            <Field name="contact_email" label="Email" type="email" value={form.contact_email} onChange={set} error={fieldError("contact_email") ?? (emailBad ? "Looks invalid — the backend will flag it" : null)} />
            <Field name="contact_phone" label="Phone" value={form.contact_phone} onChange={set} placeholder="+91 98xxx xxxxx" error={fieldError("contact_phone")} />
          </Section>
          <Section title="Tax registration" subtitle="Format and checksum are validated; the GSTIN must contain the company PAN.">
            <Field name="pan" label="Company PAN" value={form.pan} onChange={set} mono placeholder="AAACX1234X" error={fieldError("pan")} />
            <Field name="gstin" label="GSTIN" value={form.gstin} onChange={set} mono placeholder="15 characters" error={fieldError("gstin")} />
          </Section>
          <Section title="Banking details" subtitle="Must match the bank proof, and the account must be held by the company.">
            <Field name="bank_account_holder" label="Account holder name" value={form.bank_account_holder} onChange={set} error={fieldError("bank_account_holder")} />
            <Field name="bank_name" label="Bank name" value={form.bank_name} onChange={set} placeholder="Optional" />
            <Field name="bank_account_number" label="Account number" value={form.bank_account_number} onChange={set} mono error={fieldError("bank_account_number")} />
            <Field name="bank_ifsc" label="IFSC" value={form.bank_ifsc} onChange={set} mono placeholder="11 characters" error={fieldError("bank_ifsc")} />
          </Section>
          <Section title="Documents" subtitle="All three are required. Digital PDFs are read directly; scans and photos go through OCR.">
            {SLOTS.map((s) => (
              <UploadSlot key={s.key} slot={s} file={files[s.key]} onFile={(f) => setFiles((x) => ({ ...x, [s.key]: f }))} />
            ))}
          </Section>
        </Card>

        <div className="sticky bottom-0 mt-5 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white/95 px-5 py-4 shadow-[0_-4px_16px_rgba(15,23,42,0.06)] backdrop-blur">
          <div className="text-[12.5px]">
            {missingFields.length + missingDocs.length === 0 ? (
              <span className="text-slate-600">All required fields and documents are present.</span>
            ) : (
              <span className="flex items-start gap-2 text-amber-800">
                <IconAlert size={15} className="mt-0.5 shrink-0" />
                <span>
                  {missingFields.length > 0 && `${missingFields.length} required field(s)`}
                  {missingFields.length > 0 && missingDocs.length > 0 && " and "}
                  {missingDocs.length > 0 && `${missingDocs.map((d) => d.label).join(", ")}`} missing. You can still submit — the case
                  will be <b>Pending</b> and a follow-up request will be drafted.
                </span>
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {error && <ErrorBanner message={error} />}
            <Button type="submit" disabled={submitting || prefilling}>
              {submitting ? <><Spinner size={14} /> Submitting…</> : "Submit for onboarding"}
            </Button>
          </div>
        </div>
      </form>
    </>
  );
}

export default function SubmitPage() {
  return (
    <Suspense>
      <SubmitForm />
    </Suspense>
  );
}
