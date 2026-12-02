export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 45) return "just now";
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function ms(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n < 1000) return `${n} ms`;
  return `${(n / 1000).toFixed(1)} s`;
}

export function pct(n: number | null | undefined): string {
  if (n == null) return "—";
  return `${Math.round(n * 100)}%`;
}

export function kb(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

export const FIELD_LABELS: Record<string, string> = {
  company_name: "Company name",
  cin: "CIN",
  pan: "PAN",
  incorporation_date: "Incorporation date",
  registered_address: "Registered address",
  legal_name: "Legal name",
  trade_name: "Trade name",
  gstin: "GSTIN",
  principal_address: "Principal place of business",
  registration_date: "Registration date",
  account_holder: "Account holder",
  account_number: "Account number",
  ifsc: "IFSC",
  bank_name: "Bank name",
  letter_date: "Letter date",
};

export const DOC_SHORT: Record<string, string> = {
  COI: "Incorporation certificate",
  GST_CERT: "GST certificate",
  BANK_PROOF: "Bank proof",
};

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}
