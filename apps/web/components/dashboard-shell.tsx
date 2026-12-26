"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/auth-provider";
import { useLocale } from "@/components/locale-provider";

const NAV = [
  ["/", "overview"],
  ["/projects", "projects"],
  ["/studio", "studio"],
  ["/jobs", "jobs"],
  ["/assets", "assets"],
  ["/devices", "devices"],
  ["/usage", "usage"],
  ["/organization", "org"],
  ["/settings", "settings"],
] as const;

export function DashboardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { copy, locale, setLocale, theme, setTheme } = useLocale();
  const { user, loading, organizationId, setOrganizationId, logout } = useAuth();

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dataset.theme = theme;
  }, [locale, theme]);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <main className="px-4 py-8">
        <p>{copy.loading}</p>
      </main>
    );
  }

  return (
    <div className="min-h-screen">
      <a href="#content" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4">
        Skip to content
      </a>
      <header className="border-b px-4 py-4 md:px-8" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
        <div className="mx-auto flex max-w-6xl flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-xs uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>
              {copy.milestone}: M1
            </p>
            <h1 className="text-xl font-semibold">{copy.product}</h1>
            <p className="text-sm" style={{ color: "var(--muted)" }}>
              {copy.notReady}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-2 text-sm">
              <span>{copy.activeOrganization}</span>
              <select
                className="rounded-md border px-2 py-2"
                style={{ borderColor: "var(--line)", background: "var(--bg)" }}
                value={organizationId ?? ""}
                onChange={(event) => setOrganizationId(event.target.value)}
              >
                {user.organizations.length === 0 ? (
                  <option value="">{copy.needOrganization}</option>
                ) : null}
                {user.organizations.map((organization) => (
                  <option key={organization.id} value={organization.id}>
                    {organization.name} ({organization.role})
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="rounded-md border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)" }}
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            >
              {theme === "light" ? copy.themeDark : copy.themeLight}
            </button>
            <label className="flex items-center gap-2 text-sm">
              <span>{copy.language}</span>
              <select
                className="rounded-md border px-2 py-2"
                style={{ borderColor: "var(--line)", background: "var(--bg)" }}
                value={locale}
                onChange={(event) => setLocale(event.target.value as "id" | "en")}
              >
                <option value="id">Indonesia</option>
                <option value="en">English</option>
              </select>
            </label>
            <button
              type="button"
              className="rounded-md border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)" }}
              onClick={() => void logout()}
            >
              {copy.logout}
            </button>
          </div>
        </div>
      </header>
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-6 md:grid-cols-[220px_1fr] md:px-8">
        <nav aria-label="Primary" className="rounded-xl border p-3" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <ul className="space-y-1">
            {NAV.map(([href, key]) => {
              const active = pathname === href;
              return (
                <li key={href}>
                  <Link
                    href={href}
                    className="block rounded-md px-3 py-2 text-sm"
                    aria-current={active ? "page" : undefined}
                    style={{
                      background: active ? "var(--bg)" : "transparent",
                      fontWeight: active ? 600 : 400,
                    }}
                  >
                    {copy[key]}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <main id="content">{children}</main>
      </div>
    </div>
  );
}
