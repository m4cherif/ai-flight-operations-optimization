"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { API_BASE_URL, checkHealth, fetchDemoReport, fetchDemoResult, optimize } from "@/lib/api";
import type { BenchmarkReport, OptimizeRequest, RunResult } from "@/types/api";

export const DEFAULT_SCENARIO = "combined_moderate";

/** `static`: no API configured. Otherwise the state of the configured API. */
export type ApiState = "static" | "checking" | "online" | "offline";
export type ResultSource =
  | { kind: "precomputed"; generatedAt: string }
  | { kind: "live"; finishedAt: string };

interface ScenarioContextValue {
  report: BenchmarkReport | null;
  result: RunResult | null;
  source: ResultSource | null;
  scenarioId: string;
  loading: boolean;
  solving: boolean;
  error: string | null;
  api: ApiState;
  selectScenario: (id: string) => Promise<void>;
  runLive: (request: OptimizeRequest) => Promise<boolean>;
}

const ScenarioContext = createContext<ScenarioContextValue | null>(null);

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Unexpected error.";
}

export function ScenarioProvider({ children }: { children: ReactNode }) {
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [result, setResult] = useState<RunResult | null>(null);
  const [source, setSource] = useState<ResultSource | null>(null);
  const [scenarioId, setScenarioId] = useState(DEFAULT_SCENARIO);
  const [loading, setLoading] = useState(true);
  const [solving, setSolving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [api, setApi] = useState<ApiState>(API_BASE_URL ? "checking" : "static");
  // Only the most recent request may update the displayed result.
  const latest = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const ticket = ++latest.current;
    Promise.all([
      fetchDemoReport(controller.signal),
      fetchDemoResult(DEFAULT_SCENARIO, controller.signal),
    ])
      .then(([loadedReport, loadedResult]) => {
        setReport(loadedReport);
        if (ticket !== latest.current) return;
        setResult(loadedResult);
        setSource({ kind: "precomputed", generatedAt: loadedReport.generated_at });
        setLoading(false);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setError(message(reason));
        setLoading(false);
      });
    if (API_BASE_URL) {
      checkHealth(controller.signal)
        .then(() => setApi("online"))
        .catch(() => {
          if (!controller.signal.aborted) setApi("offline");
        });
    }
    return () => controller.abort();
  }, []);

  const selectScenario = useCallback(
    async (id: string) => {
      const ticket = ++latest.current;
      setScenarioId(id);
      setLoading(true);
      setError(null);
      try {
        const loaded = await fetchDemoResult(id);
        if (ticket !== latest.current) return;
        setResult(loaded);
        setSource({ kind: "precomputed", generatedAt: report?.generated_at ?? "" });
      } catch (reason) {
        if (ticket === latest.current) setError(message(reason));
      } finally {
        if (ticket === latest.current) setLoading(false);
      }
    },
    [report],
  );

  const runLive = useCallback(async (request: OptimizeRequest) => {
    const ticket = ++latest.current;
    setSolving(true);
    setLoading(false);
    setError(null);
    try {
      const solved = await optimize(request);
      if (ticket !== latest.current) return false;
      setResult(solved);
      setScenarioId(solved.scenario.scenario_id);
      setSource({ kind: "live", finishedAt: new Date().toISOString() });
      return true;
    } catch (reason) {
      if (ticket === latest.current) setError(message(reason));
      return false;
    } finally {
      setSolving(false);
    }
  }, []);

  const value = useMemo(
    () => ({
      report,
      result,
      source,
      scenarioId,
      loading,
      solving,
      error,
      api,
      selectScenario,
      runLive,
    }),
    [report, result, source, scenarioId, loading, solving, error, api, selectScenario, runLive],
  );
  return <ScenarioContext.Provider value={value}>{children}</ScenarioContext.Provider>;
}

export function useScenario(): ScenarioContextValue {
  const value = useContext(ScenarioContext);
  if (!value) throw new Error("useScenario must be used inside ScenarioProvider");
  return value;
}
