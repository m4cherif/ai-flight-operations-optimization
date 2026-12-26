"use client";

import type { ReactNode } from "react";
import { ErrorNotice, Loading, SolverBadge } from "@/components/ui";
import { useScenario } from "@/features/scenario/ScenarioProvider";
import type { FlightPlan, Metrics, RunResult } from "@/types/api";

export interface SolvedResult {
  result: RunResult;
  plans: FlightPlan[];
  metrics: Metrics;
  /** The rule-based baseline can fail when cancellation is forbidden. */
  baseline: { plans: FlightPlan[]; metrics: Metrics } | null;
}

/** Renders children only when an optimized schedule exists; otherwise explains why not. */
export function ResultGate({ children }: { children: (solved: SolvedResult) => ReactNode }) {
  const { result, error, loading } = useScenario();
  const notice = error && <ErrorNotice title="The request failed">{error}</ErrorNotice>;
  if (!result) return notice || <Loading>Loading scenario result…</Loading>;

  const { optimized, baseline } = result;
  if (!optimized.plans || !optimized.metrics) {
    return (
      <div className="space-y-4">
        {notice}
        <ErrorNotice title="No optimized schedule for this scenario">
          <SolverBadge status={optimized.stats.status} />
          <p className="mt-1">{optimized.stats.message}</p>
          <p className="mt-1">
            Allow cancellations, raise the maximum delay or extend the time limit in the Scenario
            Simulator, or select another scenario above.
          </p>
        </ErrorNotice>
      </div>
    );
  }
  return (
    <div className={loading ? "opacity-60" : undefined} aria-busy={loading}>
      {notice && <div className="mb-4">{notice}</div>}
      {children({
        result,
        plans: optimized.plans,
        metrics: optimized.metrics,
        baseline:
          baseline.plans && baseline.metrics
            ? { plans: baseline.plans, metrics: baseline.metrics }
            : null,
      })}
    </div>
  );
}
