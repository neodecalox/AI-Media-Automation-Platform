"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { useLocale } from "@/components/locale-provider";

export default function RegisterPage() {
  const { copy } = useLocale();
  const { register } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await register(email, password);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.authError);
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4">
      <h1 className="text-2xl font-semibold">{copy.register}</h1>
      <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
        {copy.registerHint}
      </p>
      <form className="mt-6 space-y-4" onSubmit={onSubmit}>
        <label className="block text-sm">
          {copy.email}
          <input
            className="mt-1 w-full rounded-md border px-3 py-2"
            style={{ borderColor: "var(--line)", background: "var(--panel)" }}
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </label>
        <label className="block text-sm">
          {copy.password}
          <input
            className="mt-1 w-full rounded-md border px-3 py-2"
            style={{ borderColor: "var(--line)", background: "var(--panel)" }}
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            minLength={12}
          />
        </label>
        {error ? (
          <p role="alert" className="text-sm">
            {error}
          </p>
        ) : null}
        <button
          type="submit"
          className="rounded-md border px-4 py-2 text-sm"
          style={{ borderColor: "var(--line)" }}
          disabled={pending}
        >
          {pending ? copy.loading : copy.register}
        </button>
      </form>
      <p className="mt-4 text-sm">
        <Link href="/login">{copy.login}</Link>
      </p>
    </main>
  );
}
