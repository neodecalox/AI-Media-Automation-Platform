"use client";

import { FormEvent, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { useAuth } from "@/components/auth-provider";
import { useLocale } from "@/components/locale-provider";
import { apiRequest } from "@/lib/api";

type Project = {
  id: string;
  title: string;
  status: string;
  module: string;
};

export default function ProjectsPage() {
  const { copy } = useLocale();
  const { token, organizationId } = useAuth();
  const [items, setItems] = useState<Project[]>([]);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function load() {
    if (!token || !organizationId) {
      setItems([]);
      return;
    }
    const result = await apiRequest<{ items: Project[] }>("/api/v1/projects", {
      token,
      organizationId,
    });
    setItems(result.items);
    setError(null);
  }

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    apiRequest<{ items: Project[] }>("/api/v1/projects", { token, organizationId })
      .then((result) => {
        if (!cancelled) {
          setItems(result.items);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : copy.errorBody);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, organizationId, copy.errorBody]);

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    if (!token || !organizationId) {
      return;
    }
    try {
      await apiRequest("/api/v1/projects", {
        method: "POST",
        token,
        organizationId,
        body: { title },
      });
      setTitle("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.errorBody);
    }
  }

  return (
    <DashboardShell>
      <section className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <h2 className="text-lg font-semibold">{copy.projects}</h2>
        {!organizationId ? (
          <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
            {copy.needOrganization}
          </p>
        ) : null}
        <form className="mt-4 flex flex-col gap-2 md:flex-row" onSubmit={onCreate}>
          <label className="sr-only" htmlFor="project-title">
            {copy.projectTitle}
          </label>
          <input
            id="project-title"
            className="flex-1 rounded-md border px-3 py-2"
            style={{ borderColor: "var(--line)", background: "var(--bg)" }}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder={copy.projectTitle}
            required
          />
          <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
            {copy.createProject}
          </button>
        </form>
        {loading ? <p className="mt-4 text-sm">{copy.loading}</p> : null}
        {error ? (
          <p role="alert" className="mt-4 text-sm">
            {error}
          </p>
        ) : null}
        {!loading && items.length === 0 ? (
          <p className="mt-4 text-sm" style={{ color: "var(--muted)" }}>
            {copy.emptyProjects}
          </p>
        ) : null}
        <ul className="mt-4 space-y-2">
          {items.map((item) => (
            <li key={item.id} className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
              <strong>{item.title}</strong>
              <span className="ml-2" style={{ color: "var(--muted)" }}>
                {item.status}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </DashboardShell>
  );
}
