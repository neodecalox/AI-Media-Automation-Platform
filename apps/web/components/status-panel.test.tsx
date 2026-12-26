import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { StatusPanel } from "@/components/status-panel";
import { dictionaries } from "@/lib/i18n";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("StatusPanel", () => {
  it("shows a loading state before the API responds", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => undefined)),
    );
    render(<StatusPanel copy={dictionaries.id} />);
    expect(screen.getByText(dictionaries.id.loading)).toBeInTheDocument();
  });

  it("shows an error state without sample metrics when the API fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 503,
      })),
    );
    render(<StatusPanel copy={dictionaries.en} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(dictionaries.en.errorTitle);
    expect(screen.queryByText(/online gateways/i)).not.toBeInTheDocument();
  });

  it("renders live dependency checks from the API payload", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({
          service: "api",
          version: "0.1.0",
          environment: "test",
          time_utc: "2026-12-26T00:00:00+00:00",
          milestone: "M0",
          production_ready: false,
          checks: { database: "ok", redis: "unavailable" },
          modules: { device: "not_enabled" },
        }),
      })),
    );
    render(<StatusPanel copy={dictionaries.en} />);
    expect(await screen.findByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText(dictionaries.en.unavailable)).toBeInTheDocument();
  });
});
