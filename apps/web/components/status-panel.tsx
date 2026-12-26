"use client";

import { useEffect, useState } from "react";

import type { Dictionary } from "@/lib/i18n";
import { fetchSystemStatus, type SystemStatus } from "@/lib/status";

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: SystemStatus };

export function StatusPanel({ copy }: { copy: Dictionary }) {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchSystemStatus(controller.signal)
      .then((data) => setState({ kind: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        const message = error instanceof Error ? error.message : "unknown error";
        setState({ kind: "error", message });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <section aria-busy="true" aria-live="polite" className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <div className="h-4 w-40 animate-pulse rounded" style={{ background: "var(--line)" }} />
        <p className="mt-3 text-sm" style={{ color: "var(--muted)" }}>
          {copy.loading}
        </p>
      </section>
    );
  }

  if (state.kind === "error") {
    return (
      <section role="alert" className="rounded-xl border p-5" style={{ borderColor: "var(--danger)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.errorTitle}</h2>
        <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
          {copy.errorBody}
        </p>
        <p className="mt-2 font-mono text-xs">{state.message}</p>
      </section>
    );
  }

  const { data } = state;
  const rows = [
    [copy.api, data.service],
    [copy.environment, data.environment],
    [copy.version, data.version],
    [copy.utc, data.time_utc],
    [copy.database, data.checks.database === "ok" ? copy.ok : copy.unavailable],
    [copy.redis, data.checks.redis === "ok" ? copy.ok : copy.unavailable],
  ];

  return (
    <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
      <h2 className="text-lg font-semibold">{copy.liveStatus}</h2>
      <dl className="mt-4 grid gap-3 sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs uppercase tracking-wide" style={{ color: "var(--muted)" }}>
              {label}
            </dt>
            <dd className="mt-1 font-medium">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
