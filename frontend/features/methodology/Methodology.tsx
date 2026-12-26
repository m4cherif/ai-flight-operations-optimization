"use client";

import type { ReactNode } from "react";
import { PageHeader, Panel } from "@/components/ui";
import { useScenario } from "@/features/scenario/ScenarioProvider";
import { formatDate, formatNumber } from "@/lib/format";

function Formula({ children }: { children: ReactNode }) {
  return (
    <div className="my-3 overflow-x-auto rounded bg-plane px-4 py-3 font-serif text-base whitespace-nowrap">
      {children}
    </div>
  );
}

function Rows({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="table">
        <thead>
          <tr>
            {head.map((title) => (
              <th key={title}>{title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((cells, index) => (
            <tr key={index}>
              {cells.map((cell, column) => (
                <td key={column}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DatasetFacts() {
  const { result, report } = useScenario();
  if (!result) return null;
  const { problem } = result;
  const types = new Set(problem.aircraft.map((a) => a.aircraft_type));
  return (
    <p className="mt-2">
      The loaded dataset has {problem.flights.length} flights in{" "}
      {new Set(problem.flights.map((f) => f.rotation_id)).size} rotations, {problem.aircraft.length}{" "}
      aircraft of {types.size} types, {problem.gates.length} hub gates and{" "}
      {problem.airports.length - 1} outstations over {problem.horizon_minutes / 60} hours. Generator
      seed: {problem.seed}.
      {report && ` Precomputed results were generated ${formatDate(report.generated_at)}.`}
    </p>
  );
}

function WeightRows() {
  const { result } = useScenario();
  if (!result) return null;
  const w = result.config.weights;
  return (
    <Rows
      head={["Component", "Weight in the loaded result"]}
      rows={[
        ["Each minute of departure delay", formatNumber(w.delay_minute)],
        ["Each passenger-minute of delay", String(w.passenger_delay_minute)],
        [
          "Each cancelled flight",
          `(${formatNumber(w.cancelled_flight)} + ${w.cancelled_passenger} per booked passenger) × (1 + ${w.priority_step} × (priority − 1))`,
        ],
        ["Each rotation moved to another aircraft", formatNumber(w.aircraft_reassignment)],
        ["Each flight moved to another gate", formatNumber(w.gate_reassignment)],
      ]}
    />
  );
}

export function Methodology() {
  return (
    <>
      <PageHeader title="Data & Methodology">
        What the numbers in this application mean, how they are produced, and where the model stops.
      </PageHeader>
      <div className="max-w-4xl space-y-4 leading-relaxed">
        <Panel title="Dataset origin and assumptions">
          <p>
            All flights, aircraft, passengers and disruptions are synthetic. They come from a seeded
            generator, not from an airline. Destination codes are real airports, but the hub, the
            network, the block times and the aircraft identifiers are invented.
          </p>
          <DatasetFacts />
          <ul className="mt-3 list-disc space-y-1 pl-5">
            <li>One hub. Only hub gates are modelled; outstations have unlimited capacity.</li>
            <li>
              Aircraft fly rotations: hub to outstation and back. Four aircraft start away from the
              hub and first fly a single inbound leg.
            </li>
            <li>
              A gate is occupied only while an arrival or a departure is handled. Between the two the
              aircraft may be parked remotely, so they can use different gates.
            </li>
            <li>Block times, passenger demand and turnaround times are fixed and known in advance.</li>
            <li>Every time is UTC and is calculated in whole minutes.</li>
          </ul>
        </Panel>

        <Panel title="System architecture">
          <ol className="list-decimal space-y-1 pl-5">
            <li>The dataset is loaded from CSV files and validated.</li>
            <li>A scenario adds outages, closures, delays or longer turnarounds.</li>
            <li>The rule-based baseline and the CP-SAT model solve the same disrupted problem.</li>
            <li>
              A separate validator checks both schedules. An invalid schedule is rejected, never
              displayed.
            </li>
            <li>Metrics, the comparison and the explanations are computed from the schedules.</li>
            <li>
              The command line, the REST API and this application read the same result structure. The
              engine does not depend on either interface.
            </li>
          </ol>
        </Panel>

        <Panel title="Decision variables">
          <Rows
            head={["Symbol", "Meaning"]}
            rows={[
              [<i key="z">z<sub>r</sub></i>, "1 if rotation r is operated, 0 if it is cancelled"],
              [<i key="d">d<sub>f</sub></i>, "Departure delay of flight f in minutes, from 0 to the maximum D"],
              [<i key="x">x<sub>ar</sub></i>, "1 if aircraft a operates rotation r (compatible pairs only)"],
              [<i key="y">y<sub>gf</sub></i>, "1 if gate g handles flight f (compatible pairs only)"],
            ]}
          />
          <p className="mt-3">
            The departure is the scheduled time plus <i>d<sub>f</sub></i>, and the arrival adds the fixed block time.
          </p>
        </Panel>

        <Panel title="Hard constraints">
          <ul className="list-disc space-y-1 pl-5">
            <li>
              Each operated rotation has exactly one aircraft; each operated flight has exactly one
              hub gate. Cancelled rotations have neither.
            </li>
            <li>
              The aircraft type must be permitted, its maximum flight time must cover the block time,
              and its seats must cover the booked demand on both legs.
            </li>
            <li>
              Rotations on one aircraft do not overlap. The minimum turnaround before departure
              belongs to the occupied time.
            </li>
            <li>
              An aircraft that starts away from the hub must fly its inbound rotation before any
              rotation from the hub.
            </li>
            <li>Aircraft outages and gate closures are blocked time that nothing may overlap.</li>
            <li>Handling periods at one gate do not overlap, and the gate must accept the type.</li>
            <li>
              No flight leaves before its schedule plus its known delay, or later than the maximum
              recovery delay.
            </li>
            <li>A rotation is cancelled as a whole, so aircraft positions stay consistent.</li>
          </ul>
        </Panel>

        <Panel title="Objective function">
          <Formula>
            min Σ<sub>f</sub> (w<sub>d</sub> + w<sub>p</sub> n<sub>f</sub>) d<sub>f</sub> + Σ
            <sub>r</sub> C<sub>r</sub> (1 − z<sub>r</sub>) + w<sub>a</sub> · aircraft changes + w
            <sub>g</sub> · gate changes
          </Formula>
          <p className="mb-2">
            n<sub>f</sub> is the passenger demand and C<sub>r</sub> the cancellation cost of the
            rotation. The result is in hypothetical cost units. It is not a monetary estimate.
          </p>
          <WeightRows />
          <p className="mt-3">
            With these weights, cancelling a rotation costs more than delaying it to the limit. The
            solver therefore cancels only when no aircraft can fit the rotation, or when fitting it
            would push long delays onto several others.
          </p>
        </Panel>

        <Panel title="Optimization algorithm">
          <p>
            Google OR-Tools CP-SAT solves the model with a time limit and a fixed random seed. The
            baseline schedule is passed as a starting hint, which speeds up the search but guarantees
            nothing. The solver reports its best schedule and
            a proven lower bound on the cost. The optimality gap is the distance between them.
          </p>
          <p className="mt-2">
            <strong>Optimal</strong> means the gap is closed for this model.{" "}
            <strong>Feasible</strong> means a valid schedule was found, but a better one may exist.
            Runs that stop at the time limit can return a different schedule when repeated.
          </p>
          <p className="mt-2">
            Only an optimal result is certain to cost no more than the baseline. A feasible result
            could cost more, and the comparison would show it.
          </p>
        </Panel>

        <Panel title="Baseline and evaluation">
          <p>
            The baseline handles rotations once, in scheduled order. It keeps the planned aircraft
            unless that aircraft is unusable or more than 60 minutes late, then takes the compatible
            aircraft that is ready first. It keeps the planned gate, takes the first free compatible
            gate, or waits. It cancels only when nothing fits within the maximum delay.
          </p>
          <ul className="mt-3 list-disc space-y-1 pl-5">
            <li>A departure is on time when it is at most 15 minutes late.</li>
            <li>
              On-time rate and delay averages use operated flights only. Cancelling late flights
              improves them, so read them together with the cancellations.
            </li>
            <li>
              Utilization uses the window from the first scheduled departure to the last scheduled
              arrival for both schedules.
            </li>
            <li>A percentage is not shown when the baseline value is zero.</li>
          </ul>
        </Panel>

        <Panel title="Known limitations">
          <ul className="list-disc space-y-1 pl-5">
            <li>
              Crew, passenger connections, fuel, air traffic control, slots, weather and regulatory
              rules are not modelled.
            </li>
            <li>The solver knows every disruption from the start; there is no rolling replanning.</li>
            <li>There are no spare aircraft, ferry flights, diversions or partial cancellations.</li>
            <li>Block times and disruption durations have no uncertainty.</li>
            <li>
              Results on one synthetic dataset do not predict the benefit for a real airline. This is
              a research prototype, not a certified or operational system.
            </li>
          </ul>
        </Panel>

        <Panel title="Future research directions">
          <ul className="list-disc space-y-1 pl-5">
            <li>Delay prediction as an input to the recovery model.</li>
            <li>Robust and stochastic optimization for uncertain delays and repair times.</li>
            <li>Multi-objective analysis in place of one weighted sum.</li>
            <li>Column generation or decomposition to close the gap on severe scenarios.</li>
            <li>Learned and quantum-hybrid methods, measured against the same benchmark.</li>
          </ul>
          <p className="mt-3 text-muted">None of these is implemented in this version.</p>
        </Panel>
      </div>
    </>
  );
}
