"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { ImprovementBars, PairBars } from "@/components/charts";
import { ComparisonTable } from "@/components/ComparisonTable";
import { ResultGate, type SolvedResult } from "@/components/ResultGate";
import { scenarioLabel } from "@/components/ScenarioBar";
import { PageHeader, Panel, Segmented, SolverBadge } from "@/components/ui";
import { FindingList } from "@/features/results/FindingList";
import { useScenario } from "@/features/scenario/ScenarioProvider";
import { download } from "@/lib/download";
import { formatImprovement, formatNumber, formatPercent } from "@/lib/format";
import { buildRows, flightsCsv } from "@/lib/transform";
import type { BenchmarkReport, CostBreakdown, RecommendationCategory } from "@/types/api";

const COST_PARTS: { key: keyof CostBreakdown; label: string }[] = [
  { key: "delay", label: "Flight delay" },
  { key: "passenger_delay", label: "Passenger delay" },
  { key: "cancellation", label: "Cancellation" },
  { key: "aircraft_reassignment", label: "Aircraft changes" },
  { key: "gate_reassignment", label: "Gate changes" },
];

const FINDING_GROUPS: { value: string; label: string; categories: RecommendationCategory[] }[] = [
  { value: "outcome", label: "Outcome", categories: ["solver", "improvement"] },
  { value: "tradeoffs", label: "Trade-offs", categories: ["tradeoff", "cancellation"] },
  { value: "aircraft", label: "Aircraft", categories: ["aircraft"] },
  { value: "gates", label: "Gates", categories: ["gate"] },
  { value: "delays", label: "Delays", categories: ["delay"] },
];

function Findings({ result }: Pick<SolvedResult, "result">) {
  const [active, setActive] = useState("outcome");
  const inGroup = (value: string) => {
    const categories = FINDING_GROUPS.find((g) => g.value === value)?.categories ?? [];
    return result.recommendations.filter((item) => categories.includes(item.category));
  };
  const items = inGroup(active);
  return (
    <Panel
      title="Operational recommendations"
      note="Derived from the schedule by fixed rules. Observed reasons can be read from the data; inferred reasons are consistent with it but not proven."
      flush
    >
      <div className="overflow-x-auto px-4 py-3">
        <Segmented
          label="Recommendation group"
          value={active}
          onChange={setActive}
          options={FINDING_GROUPS.map((group) => ({
            value: group.value,
            label: `${group.label} (${inGroup(group.value).length})`,
          }))}
        />
      </div>
      <div className="max-h-[520px] overflow-y-auto border-t border-line">
        {items.length ? (
          <FindingList items={items} />
        ) : (
          <p className="p-4 text-muted">Nothing to report in this group.</p>
        )}
      </div>
    </Panel>
  );
}

export function BenchmarkTable({ report }: { report: BenchmarkReport }) {
  return (
    <div className="overflow-x-auto">
      <table className="table">
        <thead>
          <tr>
            <th>Scenario</th>
            <th>Solver status</th>
            <th className="num">Gap</th>
            <th className="num">Solve time</th>
            <th className="num">Baseline cost</th>
            <th className="num">Optimized cost</th>
            <th className="num">Cost change</th>
            <th className="num">Cancelled flights</th>
            <th className="num">Total delay (min)</th>
          </tr>
        </thead>
        <tbody>
          {report.entries.map((entry) => {
            const row = (metric: string) => entry.comparison.find((c) => c.metric === metric);
            const pair = (metric: string) =>
              `${formatNumber(row(metric)?.baseline)} → ${formatNumber(row(metric)?.optimized)}`;
            const cost = row("operational_cost");
            return (
              <tr key={entry.scenario_id}>
                <td className="whitespace-nowrap">{scenarioLabel(entry.name, entry.severity)}</td>
                <td className="whitespace-nowrap">{entry.optimized_stats.status}</td>
                <td className="num">{formatPercent(entry.optimized_stats.optimality_gap)}</td>
                <td className="num">{entry.optimized_stats.wall_time_seconds.toFixed(1)} s</td>
                <td className="num">{formatNumber(cost?.baseline)}</td>
                <td className="num">{formatNumber(cost?.optimized)}</td>
                <td className="num whitespace-nowrap">
                  {formatImprovement(cost?.improvement_percent ?? null)}
                </td>
                <td className="num whitespace-nowrap">{pair("cancelled_flights")}</td>
                <td className="num whitespace-nowrap">{pair("total_delay_minutes")}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Content({ result, plans, metrics, baseline }: SolvedResult) {
  const { report } = useScenario();
  const { stats, validation } = result.optimized;
  const improvements = result.comparison.flatMap((row) =>
    row.improvement_percent === null
      ? []
      : [{ label: row.label, value: Number(row.improvement_percent.toFixed(1)) }],
  );
  const name = result.scenario.scenario_id;
  return (
    <div className="space-y-4">
      <Panel
        title="Solver result"
        note={stats.message}
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="button"
              onClick={() =>
                download(`${name}.json`, JSON.stringify(result, null, 1), "application/json")
              }
            >
              <Download size={16} aria-hidden /> Result (JSON)
            </button>
            <button
              type="button"
              className="button"
              onClick={() =>
                download(
                  `${name}-schedule.csv`,
                  flightsCsv(buildRows(result.problem, plans), result.problem.horizon_start),
                  "text/csv",
                )
              }
            >
              <Download size={16} aria-hidden /> Schedule (CSV)
            </button>
          </div>
        }
      >
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
          {(
            [
              ["Status", <SolverBadge key="s" status={stats.status} />],
              ["Objective value", `${formatNumber(stats.objective_value)} cost units`],
              ["Best bound", `${formatNumber(stats.best_bound)} cost units`],
              ["Optimality gap", formatPercent(stats.optimality_gap)],
              [
                "Execution time",
                `${stats.wall_time_seconds.toFixed(2)} s of ${result.config.solver.time_limit_seconds} s allowed`,
              ],
              [
                "Model size",
                `${formatNumber(stats.num_variables)} variables, ${formatNumber(stats.num_constraints)} constraints`,
              ],
              [
                "Independent validation",
                validation?.valid
                  ? `Passed, ${validation.rules_checked.length} rules`
                  : "Not available",
              ],
              ["Random seed", result.config.solver.random_seed],
            ] as const
          ).map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-muted">{label}</dt>
              <dd className="mt-0.5 font-medium">{value}</dd>
            </div>
          ))}
        </dl>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel
          title="Change against the baseline"
          note="Relative change per metric. Metrics with a zero baseline have no percentage and are omitted."
        >
          {improvements.length ? (
            <ImprovementBars data={improvements} />
          ) : (
            <p className="text-muted">No percentage can be calculated.</p>
          )}
        </Panel>
        <Panel
          title="Objective composition"
          note="Hypothetical cost units defined by the configured weights, not money."
        >
          <PairBars
            unit="cost units"
            data={COST_PARTS.map(({ key, label }) => ({
              label,
              baseline: baseline?.metrics.cost[key] ?? 0,
              optimized: metrics.cost[key],
            }))}
          />
        </Panel>
      </div>

      <Panel title="All metrics" flush>
        <ComparisonTable rows={result.comparison} />
      </Panel>
      <Findings result={result} />
      {report && (
        <Panel
          title="Benchmark across all predefined scenarios"
          note={`Precomputed with OR-Tools ${report.environment.ortools} on ${report.environment.logical_cpus} logical CPUs, ${report.config.solver.time_limit_seconds} s limit per scenario.`}
          flush
        >
          <BenchmarkTable report={report} />
        </Panel>
      )}
    </div>
  );
}

export function Results() {
  return (
    <>
      <PageHeader title="Optimization Results">
        Measured outcome of the optimized schedule, including where it is worse than the baseline.
      </PageHeader>
      <ResultGate>{(solved) => <Content {...solved} />}</ResultGate>
    </>
  );
}
