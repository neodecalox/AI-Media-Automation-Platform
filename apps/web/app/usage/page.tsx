"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { useLocale } from "@/components/locale-provider";
import { apiRequest } from "@/lib/api";

type Usage = {
  quota: { media_bytes: number };
  used: { media_bytes: number };
  ledger: { metric: string; quantity: number }[];
};

export default function UsagePage() {
  const { copy } = useLocale();
  const { token, organizationId } = useAuth();
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    apiRequest<Usage>("/api/v1/usage", { token, organizationId })
      .then((result) => {
        if (!cancelled) {
          setUsage(result);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : copy.errorBody);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, organizationId, copy.errorBody]);

  return (
    <DashboardShell>
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.usage}</h2>
        {error ? (
          <p role="alert" className="mt-2 text-sm">
            {error}
          </p>
        ) : null}
        {!usage ? (
          <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
            {copy.needOrganization}
          </p>
        ) : (
          <dl className="mt-4 grid gap-2 text-sm">
            <div>
              {copy.mediaQuota}: {usage.used.media_bytes} / {usage.quota.media_bytes}
            </div>
            {usage.ledger.length === 0 ? <div>{copy.emptyUsage}</div> : null}
            {usage.ledger.map((row) => (
              <div key={row.metric}>
                {row.metric}: {row.quantity}
              </div>
            ))}
          </dl>
        )}
      </section>
    </DashboardShell>
  );
}
