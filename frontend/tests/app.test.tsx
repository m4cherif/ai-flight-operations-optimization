import { readFileSync } from "node:fs";
import { join } from "node:path";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ScenarioBar } from "@/components/ScenarioBar";
import { Overview } from "@/features/overview/Overview";
import { Results } from "@/features/results/Results";
import { ScenarioProvider } from "@/features/scenario/ScenarioProvider";
import { Simulator } from "@/features/simulator/Simulator";
import type { RunResult } from "@/types/api";

const DEMO = join(import.meta.dirname, "..", "public");

/** Serves the committed demonstration files, as a static host would. */
function serveDemo(override: (url: string) => Response | undefined = () => undefined) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (url: string) => {
    calls.push(url);
    const replaced = override(url);
    if (replaced) return Promise.resolve(replaced);
    return Promise.resolve(new Response(readFileSync(join(DEMO, url), "utf-8")));
  });
  return calls;
}

beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("static demonstration mode", () => {
  it("loads precomputed data and labels it as such, without calling an API", async () => {
    const calls = serveDemo();
    render(<ScenarioProvider><ScenarioBar /><Overview /></ScenarioProvider>);
    await screen.findByText(/Combined Operational Disruption, moderate/);
    expect(screen.getByTestId("result-source").textContent).toMatch(/^Precomputed demonstration/);
    expect(calls.every((url) => url.startsWith("/demo/"))).toBe(true);
  });

  it("switches between scenarios", async () => {
    serveDemo();
    render(<ScenarioProvider><ScenarioBar /><Overview /></ScenarioProvider>);
    await screen.findByText(/Combined Operational Disruption, moderate/);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "gate_closure_low" } });
    await screen.findByText(/Gate Closure, low severity/);
  });

  it("disables live optimization and explains how to enable it", async () => {
    serveDemo();
    render(<ScenarioProvider><Simulator /></ScenarioProvider>);
    const run = await screen.findByRole("button", { name: "Run optimization" });
    expect(run.closest("fieldset")?.hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("NEXT_PUBLIC_API_BASE_URL=http://localhost:8000")).toBeTruthy();
  });

  it("states that a feasible result is not proven optimal", async () => {
    serveDemo();
    render(<ScenarioProvider><Results /></ScenarioProvider>);
    expect(await screen.findByText("Feasible, not proven optimal")).toBeTruthy();
    expect(screen.queryByText("Optimal")).toBeNull();
  });
});

describe("error handling", () => {
  it("reports a missing result and keeps the previous one", async () => {
    serveDemo((url) =>
      url.endsWith("normal.json") ? new Response("{}", { status: 404 }) : undefined,
    );
    render(<ScenarioProvider><ScenarioBar /><Overview /></ScenarioProvider>);
    await screen.findByText(/Combined Operational Disruption, moderate/);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "normal" } });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("HTTP status 404");
    expect(screen.getByText(/Combined Operational Disruption, moderate/)).toBeTruthy();
  });

  it("explains an infeasible result instead of rendering a schedule", async () => {
    const demo = JSON.parse(
      readFileSync(join(DEMO, "demo", "combined_moderate.json"), "utf-8"),
    ) as RunResult;
    demo.optimized = {
      stats: { ...demo.optimized.stats, status: "INFEASIBLE", message: "Proven infeasible." },
      plans: null,
      metrics: null,
      validation: null,
    };
    serveDemo((url) =>
      url.endsWith("combined_moderate.json") ? new Response(JSON.stringify(demo)) : undefined,
    );
    render(<ScenarioProvider><Overview /></ScenarioProvider>);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Infeasible"));
    expect(screen.queryByRole("table")).toBeNull();
  });
});
