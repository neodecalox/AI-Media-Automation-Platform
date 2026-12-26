"use client";

import { FormEvent, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { useLocale } from "@/components/locale-provider";
import { apiRequest } from "@/lib/api";

type Member = {
  user_id: string;
  email: string | null;
  role: string;
  status: string;
};

export default function OrganizationPage() {
  const { copy } = useLocale();
  const { token, organizationId, createOrganization, user } = useAuth();
  const [name, setName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("viewer");
  const [inviteToken, setInviteToken] = useState<string | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !organizationId) {
      return;
    }
    let cancelled = false;
    apiRequest<{ items: Member[] }>(`/api/v1/organizations/${organizationId}/members`, {
      token,
      organizationId,
    })
      .then((result) => {
        if (!cancelled) {
          setMembers(result.items);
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

  async function onCreateOrg(event: FormEvent) {
    event.preventDefault();
    try {
      await createOrganization(name);
      setName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.errorBody);
    }
  }

  async function onInvite(event: FormEvent) {
    event.preventDefault();
    if (!token || !organizationId) {
      return;
    }
    try {
      const result = await apiRequest<{ token?: string }>(`/api/v1/organizations/${organizationId}/invitations`, {
        method: "POST",
        token,
        organizationId,
        body: { email: inviteEmail, role: inviteRole },
      });
      setInviteToken(result.token ?? null);
      setInviteEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.errorBody);
    }
  }

  return (
    <DashboardShell>
      <section className="space-y-6">
        <div className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <h2 className="text-lg font-semibold">{copy.org}</h2>
          <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
            {user?.email}
          </p>
          <form className="mt-4 flex flex-col gap-2 md:flex-row" onSubmit={onCreateOrg}>
            <input
              className="flex-1 rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={copy.organizationName}
              required
            />
            <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
              {copy.createOrganization}
            </button>
          </form>
        </div>
        <div className="rounded-xl border p-5" style={{ borderColor: "var(--line)", background: "var(--panel)" }}>
          <h3 className="font-semibold">{copy.members}</h3>
          {members.length === 0 ? (
            <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
              {copy.needOrganization}
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-sm">
              {members.map((member) => (
                <li key={member.user_id}>
                  {member.email} · {member.role} · {member.status}
                </li>
              ))}
            </ul>
          )}
          <form className="mt-4 grid gap-2 md:grid-cols-[1fr_140px_auto]" onSubmit={onInvite}>
            <input
              className="rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              type="email"
              value={inviteEmail}
              onChange={(event) => setInviteEmail(event.target.value)}
              placeholder={copy.email}
              required
            />
            <select
              className="rounded-md border px-3 py-2"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
              value={inviteRole}
              onChange={(event) => setInviteRole(event.target.value)}
            >
              <option value="admin">admin</option>
              <option value="creator">creator</option>
              <option value="reviewer">reviewer</option>
              <option value="operator">operator</option>
              <option value="viewer">viewer</option>
            </select>
            <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--line)" }}>
              {copy.inviteMember}
            </button>
          </form>
          {inviteToken ? (
            <p className="mt-3 text-sm">
              {copy.inviteToken}: {inviteToken}
            </p>
          ) : null}
        </div>
        {error ? (
          <p role="alert" className="text-sm">
            {error}
          </p>
        ) : null}
      </section>
    </DashboardShell>
  );
}
