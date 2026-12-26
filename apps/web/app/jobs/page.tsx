"use client";

import { FormEvent, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { useLocale } from "@/components/locale-provider";
import { apiRequest } from "@/lib/api";

type Asset = {
  id: string;
  filename: string;
  status: string;
  origin?: string;
};

type Job = {
  id: string;
  type: string;
  state: string;
  progress: number;
  cancel_requested_at: string | null;
  error_message: string | null;
  output_asset_ids: string[];
  result?: Record<string, unknown> | null;
};

type JobEvent = {
  id: string;
  event_type: string;
  progress: number | null;
  created_at: string | null;
};

export default function JobsPage() {
  const { copy } = useLocale();
  const { token, organizationId } = useAuth();
  const [assets, setAssets] = useState<Asset[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [assetId, setAssetId] = useState("");
  const [startSeconds, setStartSeconds] = useState("0.2");
  const [endSeconds, setEndSeconds] = useState("0.8");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [selectedResult, setSelectedResult] = useState<Record<string, unknown> | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    if (!token || !organizationId) {
      setAssets([]);
      setJobs([]);
      return;
    }
    const [assetResult, jobResult] = await Promise.all([
      apiRequest<{ items: Asset[] }>("/api/v1/assets", { token, organizationId }),
      apiRequest<{ items: Job[] }>("/api/v1/jobs", { token, organizationId }),
    ]);
    const readyVideos = assetResult.items.filter((item) => item.status === "ready" && item.origin !== "job");
    setAssets(readyVideos);
    setJobs(jobResult.items);
    if (!assetId && readyVideos[0]) {
      setAssetId(readyVideos[0].id);
    }
  }

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    Promise.all([
      apiRequest<{ items: Asset[] }>("/api/v1/assets", { token, organizationId }),
      apiRequest<{ items: Job[] }>("/api/v1/jobs", { token, organizationId }),
    ])
      .then(([assetResult, jobResult]) => {
        if (cancelled) {
          return;
        }
        const readyVideos = assetResult.items.filter((item) => item.status === "ready" && item.origin !== "job");
        setAssets(readyVideos);
        setJobs(jobResult.items);
        setAssetId((current) => current || readyVideos[0]?.id || "");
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

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    const timer = window.setInterval(() => {
      Promise.all([
        apiRequest<{ items: Asset[] }>("/api/v1/assets", { token, organizationId }),
        apiRequest<{ items: Job[] }>("/api/v1/jobs", { token, organizationId }),
      ])
        .then(([assetResult, jobResult]) => {
          setAssets(assetResult.items.filter((item) => item.status === "ready" && item.origin !== "job"));
          setJobs(jobResult.items);
        })
        .catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [token, organizationId]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!token || !organizationId || !assetId) {
      return;
    }
    setError(null);
    try {
      const job = await apiRequest<Job>("/api/v1/jobs", {
        method: "POST",
        token,
        organizationId,
        idempotencyKey: `ui-${assetId}-${startSeconds}-${endSeconds}-${Date.now()}`,
        body: {
          type: "clip.trim_render",
          inputs: { asset_id: assetId },
          output_constraints: {
            start_seconds: Number(startSeconds),
            end_seconds: Number(endSeconds),
            aspect_ratio: aspectRatio,
          },
        },
      });
      setSelectedJobId(job.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.errorBody);
    }
  }

  async function openTimeline(jobId: string) {
    if (!token || !organizationId) {
      return;
    }
    setSelectedJobId(jobId);
    const [eventResult, jobResult] = await Promise.all([
      apiRequest<{ items: JobEvent[] }>(`/api/v1/jobs/${jobId}/events`, {
        token,
        organizationId,
      }),
      apiRequest<Job>(`/api/v1/jobs/${jobId}`, { token, organizationId }),
    ]);
    setEvents(eventResult.items);
    setSelectedResult(jobResult.result ?? null);
  }

  async function cancelJob(jobId: string) {
    if (!token || !organizationId) {
      return;
    }
    await apiRequest(`/api/v1/jobs/${jobId}/cancel`, {
      method: "POST",
      token,
      organizationId,
    });
    await load();
    await openTimeline(jobId);
  }

  async function previewOutput(assetIdValue: string) {
    if (!token || !organizationId) {
      return;
    }
    const result = await apiRequest<{ url: string }>(`/api/v1/assets/${assetIdValue}/download-url`, {
      token,
      organizationId,
    });
    setDownloadUrl(result.url);
  }

  return (
    <DashboardShell>
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.jobs}</h2>
        <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
          {copy.jobsHint}
        </p>
        <form className="mt-4 grid gap-3 md:grid-cols-2" onSubmit={onSubmit}>
          <label className="text-sm">
            {copy.sourceAsset}
            <select
              className="mt-1 w-full rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={assetId}
              onChange={(event) => setAssetId(event.target.value)}
              required
            >
              {assets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.filename}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            {copy.aspectRatio}
            <select
              className="mt-1 w-full rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={aspectRatio}
              onChange={(event) => setAspectRatio(event.target.value)}
            >
              <option value="16:9">16:9</option>
              <option value="9:16">9:16</option>
              <option value="1:1">1:1</option>
              <option value="4:5">4:5</option>
            </select>
          </label>
          <label className="text-sm">
            {copy.startSeconds}
            <input
              className="mt-1 w-full rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={startSeconds}
              onChange={(event) => setStartSeconds(event.target.value)}
              required
            />
          </label>
          <label className="text-sm">
            {copy.endSeconds}
            <input
              className="mt-1 w-full rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={endSeconds}
              onChange={(event) => setEndSeconds(event.target.value)}
              required
            />
          </label>
          <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
            {copy.submitTrimJob}
          </button>
        </form>
        {error ? (
          <p role="alert" className="mt-4 text-sm">
            {error}
          </p>
        ) : null}
        {jobs.length === 0 ? (
          <p className="mt-4 text-sm" style={{ color: "var(--muted)" }}>
            {copy.emptyJobs}
          </p>
        ) : (
          <ul className="mt-4 space-y-2">
            {jobs.map((job) => (
              <li key={job.id} className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
                <div>
                  {job.type} · {job.state} · {job.progress}%
                </div>
                {job.cancel_requested_at && job.state === "RUNNING" ? <div>{copy.cancelPending}</div> : null}
                {job.error_message ? <div>{job.error_message}</div> : null}
                {job.result ? (
                  <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(job.result, null, 2)}</pre>
                ) : null}
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="rounded-md border px-2 py-1"
                    style={{ borderColor: "var(--line)" }}
                    onClick={() => void openTimeline(job.id)}
                  >
                    {copy.jobTimeline}
                  </button>
                  {job.state !== "SUCCEEDED" && job.state !== "FAILED" && job.state !== "CANCELED" ? (
                    <button
                      type="button"
                      className="rounded-md border px-2 py-1"
                      style={{ borderColor: "var(--line)" }}
                      onClick={() => void cancelJob(job.id)}
                    >
                      {copy.cancelJob}
                    </button>
                  ) : null}
                  {job.output_asset_ids[0] ? (
                    <button
                      type="button"
                      className="rounded-md border px-2 py-1"
                      style={{ borderColor: "var(--line)" }}
                      onClick={() => void previewOutput(job.output_asset_ids[0])}
                    >
                      {copy.previewExport}
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
        {selectedJobId ? (
          <div className="mt-4">
            <h3 className="font-medium">{copy.jobTimeline}</h3>
            <ol className="mt-2 space-y-1 text-sm">
              {events.map((item) => (
                <li key={item.id}>
                  {item.event_type}
                  {item.progress !== null ? ` · ${item.progress}%` : ""}
                </li>
              ))}
            </ol>
            {selectedResult ? (
              <pre className="mt-2 overflow-x-auto text-xs">{JSON.stringify(selectedResult, null, 2)}</pre>
            ) : null}
          </div>
        ) : null}
        {downloadUrl ? (
          <p className="mt-4 text-sm">
            <a href={downloadUrl} className="underline">
              {copy.previewExport}
            </a>
          </p>
        ) : null}
      </section>
    </DashboardShell>
  );
}
