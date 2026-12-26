"use client";

import { ResultGate, type SolvedResult } from "@/components/ResultGate";
import { PageHeader, Panel } from "@/components/ui";
import { FindingList } from "@/features/results/FindingList";
import { formatDayTime, formatNumber, formatPercent } from "@/lib/format";
import { buildRows, decisionsFor, disruptionTitle, flightStatus } from "@/lib/transform";
import type { Disruption, RunResult } from "@/types/api";

function DisruptionDetail({ result, disruption }: { result: RunResult; disruption: Disruption }) {
  const { problem } = result;
  const flights = new Map(problem.flights.map((flight) => [flight.flight_id, flight]));
  const plans = new Map(result.optimized.plans?.map((plan) => [plan.flight_id, plan]));
  const affected =
    result.impacts.find((impact) => impact.disruption_id === disruption.disruption_id)
      ?.flight_ids ?? [];
  const decisions = decisionsFor(result, disruption.disruption_id);
  let cancelled = 0;
  let late = 0;
  for (const id of affected) {
    const flight = flights.get(id);
    const plan = plans.get(id);
    if (!flight || !plan) continue;
    const status = flightStatus(
      plan.departure === null ? null : plan.departure - flight.scheduled_departure,
    );
    if (status === "cancelled") cancelled += 1;
    else if (status !== "on_time") late += 1;
  }
  return (
    <details className="border-b border-line last:border-b-0">
      <summary className="grid gap-x-6 gap-y-1 px-4 py-3 hover:bg-plane md:grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,3fr)]">
        <span>
          <span className="font-medium">{disruptionTitle(disruption, problem)}</span>
          <span className="block text-xs text-muted">
            {disruption.disruption_id}
            {disruption.severity !== "none" && ` · ${disruption.severity}`}
          </span>
        </span>
        <span className="tabular-nums">
          {disruption.window
            ? `${formatDayTime(problem.horizon_start, disruption.window.start)} to ${formatDayTime(problem.horizon_start, disruption.window.end)}`
            : disruption.constraint}
        </span>
        <span>
          {affected.length} scheduled {affected.length === 1 ? "flight" : "flights"} affected
          <span className="block text-xs text-muted">
            After recovery: {late} over 15 min late, {cancelled} cancelled
          </span>
        </span>
      </summary>
      <div className="space-y-3 bg-plane px-4 py-3">
        <p>
          <span className="font-medium">Constraint: </span>
          {disruption.constraint}.
        </p>
        {affected.length > 0 && (
          <p>
            <span className="font-medium">Affected flights: </span>
            {affected.map((id) => flights.get(id)?.flight_number ?? id).join(", ")}
          </p>
        )}
        <div>
          <p className="mb-2 font-medium">Recovery decisions linked to this resource</p>
          {decisions.length ? (
            <div className="rounded border border-line bg-surface">
              <FindingList items={decisions} />
            </div>
          ) : (
            <p className="text-muted">
              No delay, reassignment or cancellation in the schedule refers to it.
            </p>
          )}
        </div>
      </div>
    </details>
  );
}

function Content({ result, plans, metrics }: SolvedResult) {
  const { scenario, problem, optimized } = result;
  const rows = buildRows(problem, plans);
  const directly = new Set(result.impacts.flatMap((impact) => impact.flight_ids));
  const resources = (type: Disruption["type"]) =>
    new Set(scenario.disruptions.filter((d) => d.type === type).flatMap((d) => d.resource_ids)).size;
  const cancellations = result.recommendations.filter((item) => item.category === "cancellation");
  const late = rows.filter((row) => row.status === "late").length;
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded border border-line bg-line md:grid-cols-4">
        {[
          ["Active disruptions", scenario.disruptions.length],
          ["Flights directly affected", directly.size],
          ["Aircraft withdrawn", resources("aircraft_unavailable")],
          ["Gates closed", resources("gate_closure")],
        ].map(([label, value]) => (
          <div key={label} className="bg-surface p-4">
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="mt-1 text-2xl font-semibold">{value}</dd>
          </div>
        ))}
      </dl>

      <Panel
        title="Active disruptions"
        note="Select a disruption to see affected flights and the recovery decisions."
        flush
      >
        {scenario.disruptions.map((disruption) => (
          <DisruptionDetail
            key={disruption.disruption_id}
            result={result}
            disruption={disruption}
          />
        ))}
      </Panel>

      <Panel title="Remaining limitations" note="What the optimized schedule could not recover.">
        <ul className="list-disc space-y-1.5 pl-5">
          <li>
            {metrics.cancelled_flights
              ? `${metrics.cancelled_flights} flights with ${formatNumber(metrics.cancelled_passengers)} booked passengers remain cancelled.`
              : "No flight is cancelled."}
          </li>
          <li>
            {late
              ? `${late} flights depart more than 60 min late; the longest delay is ${metrics.max_delay} min against a limit of ${result.config.rules.max_delay_minutes} min.`
              : "No flight departs more than 60 min late."}
          </li>
          <li>
            {optimized.stats.status === "OPTIMAL"
              ? "The schedule is proven optimal for the model, so no cheaper recovery exists under these constraints and weights."
              : `The remaining optimality gap is ${formatPercent(optimized.stats.optimality_gap)}; a cheaper recovery may exist.`}
          </li>
        </ul>
        {cancellations.length > 0 && (
          <div className="mt-4 rounded border border-line">
            <FindingList items={cancellations} />
          </div>
        )}
      </Panel>
    </div>
  );
}

export function Disruptions() {
  return (
    <>
      <PageHeader title="Disruption Management">
        Events in the selected scenario, the published flights they hit, and how the optimized
        schedule responds.
      </PageHeader>
      <ResultGate>{(solved) => <Content {...solved} />}</ResultGate>
    </>
  );
}
