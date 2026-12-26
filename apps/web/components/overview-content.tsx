"use client";

import { StatusPanel } from "@/components/status-panel";
import { useLocale } from "@/components/locale-provider";

export function OverviewContent() {
  const { copy } = useLocale();
  return (
    <div className="space-y-4">
      <StatusPanel copy={copy} />
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.overview}</h2>
        <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
          {copy.emptyModules}
        </p>
      </section>
    </div>
  );
}
