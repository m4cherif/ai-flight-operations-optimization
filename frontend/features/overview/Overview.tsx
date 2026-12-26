"use client";

import { PairColumns, StatusBars } from "@/components/charts";
import { ComparisonTable } from "@/components/ComparisonTable";
import { ResultGate, type SolvedResult } from "@/components/ResultGate";
import { PageHeader, Panel, SolverBadge } from "@/components/ui";
import { formatDifference, formatMetric } from "@/lib/format";
import { buildRows, countStatuses, delayHistogram } from "@/lib/transform";
import type { MetricComparison, Metrics } from "@/types/api";

interface Tile {
  label: string;
  unit: string;
  read: (metrics: Metrics) => number | null;
  metric: string;
}

const TILES: Tile[] = [
  { label: "On-time departures", unit: "ratio", read: (m) => m.on_time_rate, metric: "on_time_rate" },
  {
    label: "Cancelled flights",
    unit: "flights",
    read: (m) => m.cancelled_flights,
    metric: "cancelled_flights",
  },
  {
    label: "Total delay",
    unit: "min",
    read: (m) => m.total_delay_minutes,
    metric: "total_delay_minutes",
  },
  { label: "Average delay", unit: "min", read: (m) => m.average_delay, metric: "average_delay" },
  {
    label: "Aircraft utilization",
    unit: "ratio",
    read: (m) => m.aircraft_utilization,
    metric: "aircraft_utilization",
  },
  {
    label: "Gate utilization",
    unit: "ratio",
    read: (m) => m.gate_utilization,
    metric: "gate_utilization",
  },
  {
    label: "Aircraft reassignments",
    unit: "rotations",
    read: (m) => m.aircraft_reassignments,
    metric: "aircraft_reassignments",
  },
  { label: "Cost units", unit: "cost units", read: (m) => m.cost.total, metric: "operational_cost" },
];

function KpiTile({
  tile,
  metrics,
  row,
}: {
  tile: Tile;
  metrics: Metrics;
  row: MetricComparison | undefined;
}) {
  const improved =
    row?.difference && row.higher_is_better !== null
      ? row.difference > 0 === row.higher_is_better
      : null;
  return (
    <div className="bg-surface p-4">
      <dt className="text-xs text-muted">{tile.label}</dt>
      <dd>
        <span className="mt-1 block text-2xl font-semibold">
          {formatMetric(tile.read(metrics), tile.unit)}
        </span>
        <span
          className={`mt-1 block text-xs ${
            improved === null ? "text-muted" : improved ? "text-good-ink" : "text-critical-ink"
          }`}
        >
          {!row
            ? "No baseline schedule"
            : row.difference
              ? `${formatDifference(row.difference, tile.unit)} vs baseline`
              : "Same as baseline"}
        </span>
      </dd>
    </div>
  );
}

function Content({ result, plans, metrics, baseline }: SolvedResult) {
  const { scenario, problem, optimized } = result;
  const rows = buildRows(problem, plans);
  const baselineRows = baseline ? buildRows(problem, baseline.plans) : [];
  return (
    <div className="space-y-4">
      <section className="flex flex-wrap items-start justify-between gap-4 rounded border border-line bg-surface p-4">
        <div>
          <h2 className="font-semibold">
            {scenario.name}
            {scenario.severity !== "none" && `, ${scenario.severity} severity`}
          </h2>
          <p className="mt-0.5 text-muted">{scenario.description}</p>
        </div>
        <dl className="flex flex-wrap gap-x-8 gap-y-2">
          {[
            ["Scheduled flights", metrics.scheduled_flights],
            ["Operated", metrics.operated_flights],
            ["Disruptions", scenario.disruptions.length],
          ].map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-muted">{label}</dt>
              <dd className="font-semibold">{value}</dd>
            </div>
          ))}
          <div>
            <dt className="text-xs text-muted">Solver status</dt>
            <dd>
              <SolverBadge status={optimized.stats.status} />
            </dd>
          </div>
        </dl>
      </section>

      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded border border-line bg-line md:grid-cols-4">
        {TILES.map((tile) => (
          <KpiTile
            key={tile.metric}
            tile={tile}
            metrics={metrics}
            row={result.comparison.find((row) => row.metric === tile.metric)}
          />
        ))}
      </dl>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Flight status" note="Number of flights by departure status.">
          <StatusBars
            plans={[
              ...(baseline ? [{ label: "Baseline", counts: countStatuses(baselineRows) }] : []),
              { label: "Optimized", counts: countStatuses(rows) },
            ]}
          />
        </Panel>
        <Panel title="Departure delay distribution" note="Operated flights; cancelled flights have no delay.">
          <PairColumns
            data={delayHistogram(baselineRows, rows)}
            unit="flights"
            xLabel="Departure delay (minutes)"
            yLabel="Flights"
            height={270}
          />
        </Panel>
      </div>

      <Panel
        title="Baseline versus optimized"
        note="Both schedules use the same input, passed the same independent validation and share all metric definitions."
        flush
      >
        <ComparisonTable rows={result.comparison} />
      </Panel>
    </div>
  );
}

export function Overview() {
  return (
    <>
      <PageHeader title="Operations Overview">
        Optimized recovery schedule for the selected scenario, compared with a rule-based baseline.
      </PageHeader>
      <ResultGate>{(solved) => <Content {...solved} />}</ResultGate>
    </>
  );
}
