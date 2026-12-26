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
  bytes: number;
  mime_type: string | null;
  rejection_reason: string | null;
};

export default function AssetsPage() {
  const { copy } = useLocale();
  const { token, organizationId } = useAuth();
  const [items, setItems] = useState<Asset[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [rights, setRights] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);

  async function load() {
    if (!token || !organizationId) {
      setItems([]);
      return;
    }
    const result = await apiRequest<{ items: Asset[] }>("/api/v1/assets", { token, organizationId });
    setItems(result.items);
  }

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    apiRequest<{ items: Asset[] }>("/api/v1/assets", { token, organizationId })
      .then((result) => {
        if (!cancelled) {
          setItems(result.items);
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

  async function onUpload(event: FormEvent) {
    event.preventDefault();
    if (!token || !organizationId || !file) {
      return;
    }
    setError(null);
    try {
      const created = await apiRequest<{ id: string; upload_url: string }>("/api/v1/assets/uploads", {
        method: "POST",
        token,
        organizationId,
        body: {
          filename: file.name,
          content_type: file.type || "video/mp4",
          bytes: file.size,
          rights_confirmed: rights,
        },
      });
      const put = await fetch(created.upload_url, { method: "PUT", body: file });
      if (!put.ok) {
        throw new Error(copy.uploadFailed);
      }
      await apiRequest(`/api/v1/assets/${created.id}/complete`, {
        method: "POST",
        token,
        organizationId,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.uploadFailed);
      await load().catch(() => undefined);
    }
  }

  async function requestDownload(assetId: string) {
    if (!token || !organizationId) {
      return;
    }
    const result = await apiRequest<{ url: string }>(`/api/v1/assets/${assetId}/download-url`, {
      token,
      organizationId,
    });
    setDownloadUrl(result.url);
  }

  return (
    <DashboardShell>
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.assets}</h2>
        <form className="mt-4 space-y-3" onSubmit={onUpload}>
          <input
            type="file"
            accept="video/mp4,video/webm,image/jpeg,image/png"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={rights} onChange={(event) => setRights(event.target.checked)} />
            {copy.rightsConfirm}
          </label>
          <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
            {copy.uploadAsset}
          </button>
        </form>
        {error ? (
          <p role="alert" className="mt-4 text-sm">
            {error}
          </p>
        ) : null}
        {downloadUrl ? (
          <p className="mt-4 text-sm">
            <a href={downloadUrl} className="underline">
              {copy.downloadAsset}
            </a>
          </p>
        ) : null}
        {items.length === 0 ? (
          <p className="mt-4 text-sm" style={{ color: "var(--muted)" }}>
            {copy.emptyAssets}
          </p>
        ) : (
          <ul className="mt-4 space-y-2">
            {items.map((item) => (
              <li key={item.id} className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
                <div>
                  {item.filename} · {item.status} · {item.bytes} B
                </div>
                {item.rejection_reason ? <div>{item.rejection_reason}</div> : null}
                {item.status === "ready" ? (
                  <button
                    type="button"
                    className="mt-2 rounded-md border px-2 py-1"
                    style={{ borderColor: "var(--line)" }}
                    onClick={() => void requestDownload(item.id)}
                  >
                    {copy.downloadAsset}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </DashboardShell>
  );
}
