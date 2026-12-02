"use client";

import Link from "next/link";
import type { CaseStatus, CheckResult, StepStatus } from "@/lib/api";
import { cx } from "@/lib/format";
import { IconAlert, IconCheck, IconClock, IconMinus, IconUser, IconX, Spinner } from "./icons";

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <section className={cx("rounded-xl border border-slate-200 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]", className)}>{children}</section>;
}

export function CardHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
      <div>
        <h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>
        {subtitle && <p className="mt-0.5 text-[13px] text-slate-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <div className="mt-1 text-sm text-slate-500">{subtitle}</div>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className = "",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost"; size?: "sm" | "md" }) {
  return (
    <button
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-8 px-3 text-[13px]" : "h-10 px-4 text-sm",
        variant === "primary" && "bg-brand-600 text-white hover:bg-brand-700",
        variant === "secondary" && "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
        variant === "ghost" && "text-slate-600 hover:bg-slate-100",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "primary", size = "md" }: { href: string; children: React.ReactNode; variant?: "primary" | "secondary"; size?: "sm" | "md" }) {
  return (
    <Link
      href={href}
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors",
        size === "sm" ? "h-8 px-3 text-[13px]" : "h-10 px-4 text-sm",
        variant === "primary" ? "bg-brand-600 text-white hover:bg-brand-700" : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
      )}
    >
      {children}
    </Link>
  );
}

const STATUS_STYLE: Record<string, { label: string; cls: string; icon: React.ReactNode }> = {
  APPROVED: { label: "Approved", cls: "bg-emerald-50 text-emerald-800 ring-emerald-200", icon: <IconCheck size={13} /> },
  REJECTED: { label: "Rejected", cls: "bg-red-50 text-red-800 ring-red-200", icon: <IconX size={13} /> },
  PENDING_VENDOR: { label: "Pending · vendor", cls: "bg-amber-50 text-amber-900 ring-amber-200", icon: <IconClock size={13} /> },
  PENDING_REVIEW: { label: "Pending · review", cls: "bg-orange-50 text-orange-900 ring-orange-200", icon: <IconUser size={13} /> },
  PENDING: { label: "Pending", cls: "bg-amber-50 text-amber-900 ring-amber-200", icon: <IconClock size={13} /> },
  PROCESSING: { label: "Processing", cls: "bg-brand-50 text-brand-700 ring-brand-100", icon: <Spinner size={12} /> },
};

export function StatusBadge({ status, owner, size = "sm" }: { status: CaseStatus; owner?: string | null; size?: "sm" | "lg" }) {
  const key = status === "PENDING" && owner ? `PENDING_${owner}` : status;
  const s = STATUS_STYLE[key] ?? STATUS_STYLE.PENDING;
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full font-medium whitespace-nowrap ring-1 ring-inset",
        size === "lg" ? "px-3 py-1 text-sm" : "px-2 py-0.5 text-xs",
        s.cls,
      )}
    >
      {s.icon}
      {s.label}
    </span>
  );
}

export function ResultIcon({ result, size = 14 }: { result: CheckResult; size?: number }) {
  const map = {
    PASS: { cls: "bg-emerald-100 text-emerald-700", icon: <IconCheck size={size - 4} />, label: "Passed" },
    FAIL: { cls: "bg-red-100 text-red-700", icon: <IconX size={size - 4} />, label: "Failed" },
    WARN: { cls: "bg-amber-100 text-amber-800", icon: <IconAlert size={size - 4} />, label: "Warning" },
    SKIP: { cls: "bg-slate-100 text-slate-400", icon: <IconMinus size={size - 4} />, label: "Not run" },
  }[result];
  return (
    <span title={map.label} aria-label={map.label} className={cx("inline-flex shrink-0 items-center justify-center rounded-full", map.cls)} style={{ width: size + 4, height: size + 4 }}>
      {map.icon}
    </span>
  );
}

export function OutcomeTag({ outcome }: { outcome: string }) {
  const map: Record<string, [string, string]> = {
    REJECT: ["Hard failure → reject", "bg-red-50 text-red-700 ring-red-200"],
    PENDING_VENDOR: ["Vendor action", "bg-amber-50 text-amber-800 ring-amber-200"],
    PENDING_REVIEW: ["Manual review", "bg-orange-50 text-orange-800 ring-orange-200"],
    NONE: ["Informational", "bg-slate-50 text-slate-600 ring-slate-200"],
  };
  const [label, cls] = map[outcome] ?? map.NONE;
  return <span className={cx("inline-flex rounded px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset", cls)}>{label}</span>;
}

export function StepIcon({ status }: { status: StepStatus }) {
  const base = "flex h-7 w-7 shrink-0 items-center justify-center rounded-full ring-4 ring-white";
  switch (status) {
    case "RUNNING":
      return <span className={cx(base, "vg-pulse bg-brand-600 text-white")}><Spinner size={14} /></span>;
    case "PASSED":
      return <span className={cx(base, "bg-emerald-600 text-white")}><IconCheck size={14} /></span>;
    case "WARNING":
      return <span className={cx(base, "bg-amber-400 text-slate-900")}><IconAlert size={14} /></span>;
    case "ISSUES":
      return <span className={cx(base, "bg-red-600 text-white")}><IconX size={14} /></span>;
    case "ERROR":
      return <span className={cx(base, "bg-slate-800 text-white")}><IconAlert size={14} /></span>;
    default:
      return <span className={cx(base, "border-2 border-dashed border-slate-300 bg-white")} />;
  }
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <p className="text-sm font-medium text-slate-700">{title}</p>
      {children && <div className="mt-1 max-w-md text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start justify-between gap-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <div className="flex gap-2">
        <IconAlert size={16} className="mt-0.5 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button onClick={onRetry} className="shrink-0 font-medium underline underline-offset-2">
          Retry
        </button>
      )}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-md bg-slate-200/70", className)} />;
}

export function Tag({ children, tone = "slate" }: { children: React.ReactNode; tone?: "slate" | "brand" | "violet" }) {
  const cls = { slate: "bg-slate-100 text-slate-600", brand: "bg-brand-50 text-brand-700", violet: "bg-violet-50 text-violet-700" }[tone];
  return <span className={cx("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium", cls)}>{children}</span>;
}
