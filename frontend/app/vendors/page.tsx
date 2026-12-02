"use client";

import { useEffect, useState } from "react";
import { Card, ErrorBanner, PageHeader, Skeleton } from "@/components/ui";
import { api, type VendorRecord } from "@/lib/api";

export default function VendorsPage() {
  const [rows, setRows] = useState<VendorRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.vendors().then(setRows, (e) => setError(e.message));
  }, []);
  return (
    <>
      <PageHeader
        title="Vendor master"
        subtitle="Existing active vendors (synthetic). New submissions are checked against these records for duplicate GSTINs, PANs and bank accounts. Identifiers are masked."
      />
      {error && <ErrorBanner message={error} />}
      <Card>
        {!rows ? (
          <div className="space-y-2 p-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-9" />)}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-slate-200 text-[11.5px] tracking-wide text-slate-500 uppercase">
                  <th className="px-4 py-2.5 font-medium">Code</th>
                  <th className="px-4 py-2.5 font-medium">Legal name</th>
                  <th className="px-4 py-2.5 font-medium">GSTIN</th>
                  <th className="px-4 py-2.5 font-medium">Bank account</th>
                  <th className="px-4 py-2.5 font-medium">IFSC</th>
                  <th className="px-4 py-2.5 font-medium">City</th>
                  <th className="px-4 py-2.5 font-medium">Onboarded</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((v) => (
                  <tr key={v.vendor_code} className="border-b border-slate-100">
                    <td className="px-4 py-2.5 font-mono text-[12.5px] text-slate-600">{v.vendor_code}</td>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{v.legal_name}</td>
                    <td className="px-4 py-2.5 font-mono text-[12.5px]">{v.gstin}</td>
                    <td className="px-4 py-2.5 font-mono text-[12.5px]">{v.bank_account}</td>
                    <td className="px-4 py-2.5 font-mono text-[12.5px]">{v.bank_ifsc}</td>
                    <td className="px-4 py-2.5 text-slate-600">{v.city}</td>
                    <td className="tnum px-4 py-2.5 text-slate-600">{v.onboarded_on}</td>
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
