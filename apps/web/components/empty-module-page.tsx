"use client";

import { DashboardShell } from "@/components/dashboard-shell";
import { useLocale } from "@/components/locale-provider";
import type { Dictionary } from "@/lib/i18n";

export function EmptyModulePage({
  titleKey,
  bodyKey,
}: {
  titleKey: keyof Dictionary;
  bodyKey: keyof Dictionary;
}) {
  const { copy } = useLocale();
  return (
    <DashboardShell>
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy[titleKey]}</h2>
        <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
          {copy[bodyKey]}
        </p>
      </section>
    </DashboardShell>
  );
}
