export type CheckStatus = "ok" | "unavailable";

export type SystemStatus = {
  service: string;
  version: string;
  environment: string;
  time_utc: string;
  milestone: string;
  production_ready: boolean;
  checks: {
    database: CheckStatus;
    redis: CheckStatus;
  };
  modules: Record<string, string>;
};

export function apiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
}

export async function fetchSystemStatus(signal?: AbortSignal): Promise<SystemStatus> {
  const response = await fetch(`${apiBaseUrl()}/api/v1/system/status`, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`API returned ${response.status}`);
  }
  return (await response.json()) as SystemStatus;
}
