"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { apiRequest } from "@/lib/api";

export type Organization = {
  id: string;
  name: string;
  slug: string;
  role: string;
  status: string;
};

type SessionUser = {
  id: string;
  email: string;
  organizations: Organization[];
};

type AuthContextValue = {
  token: string | null;
  user: SessionUser | null;
  organizationId: string | null;
  loading: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  setOrganizationId: (organizationId: string) => void;
  createOrganization: (name: string) => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);
const TOKEN_KEY = "amap.session";
const ORG_KEY = "amap.organization";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<SessionUser | null>(null);
  const [organizationId, setOrganizationIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadMe(nextToken: string) {
    const me = await apiRequest<SessionUser>("/api/v1/me", { token: nextToken });
    setUser(me);
    const storedOrg = sessionStorage.getItem(ORG_KEY);
    const fallback = me.organizations.find((item) => item.status === "active")?.id ?? null;
    const selected =
      storedOrg && me.organizations.some((item) => item.id === storedOrg) ? storedOrg : fallback;
    setOrganizationIdState(selected);
    if (selected) {
      sessionStorage.setItem(ORG_KEY, selected);
    }
  }

  useEffect(() => {
    let cancelled = false;
    const stored = sessionStorage.getItem(TOKEN_KEY);
    Promise.resolve()
      .then(async () => {
        if (!stored) {
          return;
        }
        if (!cancelled) {
          setToken(stored);
        }
        await loadMe(stored);
      })
      .catch(() => {
        sessionStorage.removeItem(TOKEN_KEY);
        if (!cancelled) {
          setToken(null);
          setUser(null);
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
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      organizationId,
      loading,
      error,
      async login(email, password) {
        setError(null);
        const result = await apiRequest<{ access_token: string }>("/api/v1/auth/login", {
          method: "POST",
          body: { email, password },
        });
        sessionStorage.setItem(TOKEN_KEY, result.access_token);
        setToken(result.access_token);
        await loadMe(result.access_token);
      },
      async register(email, password) {
        setError(null);
        await apiRequest("/api/v1/auth/register", {
          method: "POST",
          body: { email, password },
        });
        const result = await apiRequest<{ access_token: string }>("/api/v1/auth/login", {
          method: "POST",
          body: { email, password },
        });
        sessionStorage.setItem(TOKEN_KEY, result.access_token);
        setToken(result.access_token);
        await loadMe(result.access_token);
      },
      async logout() {
        if (token) {
          await apiRequest("/api/v1/auth/logout", { method: "POST", token }).catch(() => undefined);
        }
        sessionStorage.removeItem(TOKEN_KEY);
        sessionStorage.removeItem(ORG_KEY);
        setToken(null);
        setUser(null);
        setOrganizationIdState(null);
      },
      async refresh() {
        if (!token) {
          return;
        }
        await loadMe(token);
      },
      setOrganizationId(nextId) {
        setOrganizationIdState(nextId);
        sessionStorage.setItem(ORG_KEY, nextId);
      },
      async createOrganization(name) {
        if (!token) {
          throw new Error("Authentication required");
        }
        const created = await apiRequest<{ id: string }>("/api/v1/organizations", {
          method: "POST",
          token,
          body: { name, timezone: "UTC" },
        });
        await loadMe(token);
        setOrganizationIdState(created.id);
        sessionStorage.setItem(ORG_KEY, created.id);
      },
    }),
    [token, user, organizationId, loading, error],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return value;
}
