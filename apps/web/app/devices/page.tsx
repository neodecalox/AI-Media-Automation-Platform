"use client";

import { FormEvent, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { useLocale } from "@/components/locale-provider";
import { apiRequest } from "@/lib/api";

type Gateway = {
  id: string;
  label: string;
  status: string;
  os: string | null;
  agent_version: string | null;
  last_seen: string | null;
  device_count: number;
};

type Device = {
  id: string;
  gateway_id: string;
  label: string;
  kind: string;
  status: string;
};

type Enrollment = {
  enrollment_token: string;
  expires_at: string;
  label: string;
};

export default function DevicesPage() {
  const { copy } = useLocale();
  const { token, organizationId } = useAuth();
  const [gateways, setGateways] = useState<Gateway[]>([]);
  const [devices, setDevices] = useState<Device[]>([]);
  const [label, setLabel] = useState("lab-gateway");
  const [enrollment, setEnrollment] = useState<Enrollment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [jobMessage, setJobMessage] = useState<string | null>(null);

  async function load() {
    if (!token || !organizationId) {
      setGateways([]);
      setDevices([]);
      setLoading(false);
      return;
    }
    const [gatewayResult, deviceResult] = await Promise.all([
      apiRequest<{ items: Gateway[] }>("/api/v1/gateways", { token, organizationId }),
      apiRequest<{ items: Device[] }>("/api/v1/devices", { token, organizationId }),
    ]);
    setGateways(gatewayResult.items);
    setDevices(deviceResult.items);
    setError(null);
    setLoading(false);
  }

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    Promise.all([
      apiRequest<{ items: Gateway[] }>("/api/v1/gateways", { token, organizationId }),
      apiRequest<{ items: Device[] }>("/api/v1/devices", { token, organizationId }),
    ])
      .then(([gatewayResult, deviceResult]) => {
        if (cancelled) {
          return;
        }
        setGateways(gatewayResult.items);
        setDevices(deviceResult.items);
        setError(null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (cancelled) {
          return;
        }
        setError(err instanceof Error ? err.message : copy.errorBody);
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, organizationId, copy.errorBody]);

  async function createEnrollment(event: FormEvent) {
    event.preventDefault();
    if (!token || !organizationId) {
      return;
    }
    try {
      const created = await apiRequest<Enrollment>("/api/v1/gateway-enrollments", {
        method: "POST",
        token,
        organizationId,
        body: { label },
      });
      setEnrollment(created);
      setError(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.errorBody);
    }
  }

  async function revokeGateway(id: string) {
    if (!token || !organizationId) {
      return;
    }
    if (!window.confirm(copy.confirmRevokeGateway)) {
      return;
    }
    await apiRequest(`/api/v1/gateways/${id}/revoke`, { method: "POST", token, organizationId });
    await load();
  }

  async function revokeDevice(id: string) {
    if (!token || !organizationId) {
      return;
    }
    if (!window.confirm(copy.confirmRevokeDevice)) {
      return;
    }
    await apiRequest(`/api/v1/devices/${id}/revoke`, { method: "POST", token, organizationId });
    await load();
  }

  async function runHealth(deviceId: string) {
    if (!token || !organizationId) {
      return;
    }
    const job = await apiRequest<{ id: string; state: string; result?: Record<string, unknown> | null }>(
      "/api/v1/jobs",
      {
        method: "POST",
        token,
        organizationId,
        idempotencyKey: crypto.randomUUID(),
        body: {
          type: "device.get_health",
          inputs: { device_id: deviceId },
          output_constraints: {},
        },
      },
    );
    setJobMessage(`${copy.diagnosticQueued}: ${job.id} (${job.state})`);
    for (let attempt = 0; attempt < 10; attempt += 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 1000));
      const latest = await apiRequest<{ id: string; state: string; result?: Record<string, unknown> | null }>(
        `/api/v1/jobs/${job.id}`,
        { token, organizationId },
      );
      if (latest.state === "SUCCEEDED" || latest.state === "FAILED" || latest.state === "CANCELED") {
        const resultText = latest.result ? ` ${JSON.stringify(latest.result)}` : "";
        setJobMessage(`${copy.diagnosticQueued}: ${latest.id} (${latest.state})${resultText}`);
        return;
      }
    }
  }

  return (
    <DashboardShell>
      <div className="space-y-6">
        <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <h2 className="text-lg font-semibold">{copy.devices}</h2>
          <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
            {copy.devicesHint}
          </p>
          <form className="mt-4 flex flex-col gap-3 md:flex-row" onSubmit={(event) => void createEnrollment(event)}>
            <label className="flex flex-1 flex-col gap-1 text-sm">
              <span>{copy.gatewayLabel}</span>
              <input
                className="rounded-md border px-3 py-2"
                style={{ borderColor: "var(--line)", background: "var(--bg)" }}
                value={label}
                onChange={(event) => setLabel(event.target.value)}
              />
            </label>
            <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
              {copy.createEnrollment}
            </button>
          </form>
          {enrollment ? (
            <div className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--line)" }}>
              <p>{copy.enrollmentToken}</p>
              <code className="mt-2 block break-all">{enrollment.enrollment_token}</code>
              <p className="mt-2" style={{ color: "var(--muted)" }}>
                {copy.enrollmentExpiry}: {enrollment.expires_at}
              </p>
            </div>
          ) : null}
        </section>

        {loading ? <p>{copy.loading}</p> : null}
        {error ? <p>{error}</p> : null}
        {jobMessage ? <p>{jobMessage}</p> : null}

        <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <h3 className="font-semibold">{copy.gateways}</h3>
          {gateways.length === 0 ? (
            <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
              {copy.emptyDevices}
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {gateways.map((gateway) => (
                <li key={gateway.id} className="rounded-md border p-3 text-sm" style={{ borderColor: "var(--line)" }}>
                  <p className="font-medium">
                    {gateway.label} · {gateway.status}
                  </p>
                  <p style={{ color: "var(--muted)" }}>
                    {gateway.os ?? "unknown"} · {gateway.agent_version ?? "unknown"} · {gateway.device_count}
                  </p>
                  <p style={{ color: "var(--muted)" }}>{gateway.last_seen ?? copy.neverSeen}</p>
                  {gateway.status !== "revoked" ? (
                    <button
                      type="button"
                      className="mt-2 rounded-md border px-3 py-1"
                      style={{ borderColor: "var(--line)" }}
                      onClick={() => void revokeGateway(gateway.id)}
                    >
                      {copy.revokeGateway}
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <h3 className="font-semibold">{copy.deviceInventory}</h3>
          {devices.length === 0 ? (
            <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
              {copy.emptyInventory}
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {devices.map((device) => (
                <li key={device.id} className="rounded-md border p-3 text-sm" style={{ borderColor: "var(--line)" }}>
                  <p className="font-medium">
                    {device.label} · {device.status}
                  </p>
                  <p style={{ color: "var(--muted)" }}>
                    {device.kind === "simulator" ? copy.simulatorDevice : copy.androidDevice}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {device.status === "AVAILABLE" ? (
                      <button
                        type="button"
                        className="rounded-md border px-3 py-1"
                        style={{ borderColor: "var(--line)" }}
                        onClick={() => void runHealth(device.id)}
                      >
                        {copy.runHealth}
                      </button>
                    ) : null}
                    {device.status !== "REVOKED" ? (
                      <button
                        type="button"
                        className="rounded-md border px-3 py-1"
                        style={{ borderColor: "var(--line)" }}
                        onClick={() => void revokeDevice(device.id)}
                      >
                        {copy.revokeDevice}
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </DashboardShell>
  );
}
