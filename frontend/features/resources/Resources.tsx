"use client";

import { useState } from "react";
import { ResultGate, type SolvedResult } from "@/components/ResultGate";
import { Timeline } from "@/components/Timeline";
import { PageHeader, Panel, Segmented } from "@/components/ui";
import { formatDayTime, formatPercent } from "@/lib/format";
import { aircraftLanes, buildRows, gateLanes, type TimelineLane } from "@/lib/transform";
import type { ResourceUtilization, RunResult, TimeWindow } from "@/types/api";

function UtilizationBar({ value }: { value: number | null }) {
  return (
    <span className="flex items-center gap-2">
      <span className="h-2 w-24 rounded-r-[3px] bg-plane" aria-hidden>
        <span
          className="block h-2 rounded-r-[3px] bg-optimized"
          style={{ width: `${Math.min(100, (value ?? 0) * 100)}%` }}
        />
      </span>
      <span className="tabular-nums">{formatPercent(value)}</span>
    </span>
  );
}

function periods(windows: TimeWindow[], horizonStart: string, none: string): string {
  return (
    windows
      .map((w) => `${formatDayTime(horizonStart, w.start)} to ${formatDayTime(horizonStart, w.end)}`)
      .join("; ") || none
  );
}

function rotationsOf(lane: TimelineLane | undefined): string {
  const seen = new Map<string, string>();
  for (const { row } of lane?.bars ?? []) {
    seen.set(
      row.flight.rotation_id,
      `${row.flight.rotation_id}${row.aircraftChanged ? "*" : ""}`,
    );
  }
  return [...seen.values()].join(", ") || "None";
}

function AircraftTable({
  result,
  lanes,
  usage,
}: {
  result: RunResult;
  lanes: TimelineLane[];
  usage: ResourceUtilization[];
}) {
  const { problem } = result;
  return (
    <table className="table">
      <thead>
        <tr>
          <th>Aircraft</th>
          <th>Type</th>
          <th className="num">Seats</th>
          <th className="num">Max. flight</th>
          <th>Starts at</th>
          <th>Rotations flown</th>
          <th>Utilization</th>
          <th>Unavailable (UTC)</th>
        </tr>
      </thead>
      <tbody>
        {problem.aircraft.map((plane) => (
          <tr key={plane.aircraft_id}>
            <td className="font-medium whitespace-nowrap">{plane.aircraft_id}</td>
            <td>{plane.aircraft_type}</td>
            <td className="num">{plane.capacity}</td>
            <td className="num whitespace-nowrap">{plane.max_block_minutes} min</td>
            <td>{plane.initial_location}</td>
            <td>{rotationsOf(lanes.find((lane) => lane.id === plane.aircraft_id))}</td>
            <td>
              <UtilizationBar
                value={
                  usage.find((u) => u.resource_id === plane.aircraft_id)?.utilization ?? null
                }
              />
            </td>
            <td>{periods(plane.unavailable_periods, problem.horizon_start, "Always available")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function GateTable({
  result,
  lanes,
  usage,
}: {
  result: RunResult;
  lanes: TimelineLane[];
  usage: ResourceUtilization[];
}) {
  const { problem } = result;
  return (
    <table className="table">
      <thead>
        <tr>
          <th>Gate</th>
          <th>Category</th>
          <th>Accepted types</th>
          <th className="num">Operations</th>
          <th className="num">Moved in</th>
          <th>Utilization</th>
          <th>Closed (UTC)</th>
        </tr>
      </thead>
      <tbody>
        {problem.gates.map((gate) => {
          const bars = lanes.find((lane) => lane.id === gate.gate_id)?.bars ?? [];
          return (
            <tr key={gate.gate_id}>
              <td className="font-medium">{gate.gate_id}</td>
              <td>{gate.category}</td>
              <td>{gate.compatible_types.join(", ")}</td>
              <td className="num">{bars.length}</td>
              <td className="num">{bars.filter((bar) => bar.row.gateChanged).length}</td>
              <td>
                <UtilizationBar
                  value={usage.find((u) => u.resource_id === gate.gate_id)?.utilization ?? null}
                />
              </td>
              <td>{periods(gate.closures, problem.horizon_start, "Always open")}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Content({ result, plans, metrics, baseline }: SolvedResult) {
  const [resource, setResource] = useState<"aircraft" | "gates">("aircraft");
  const [plan, setPlan] = useState<"optimized" | "baseline">("optimized");
  const shown = plan === "baseline" && baseline ? baseline : { plans, metrics };
  const { problem } = result;
  const rows = buildRows(problem, shown.plans);
  const isAircraft = resource === "aircraft";
  const lanes = isAircraft ? aircraftLanes(problem, rows) : gateLanes(problem, rows);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <Segmented
          label="Resource"
          value={resource}
          onChange={setResource}
          options={[
            { value: "aircraft", label: "Aircraft" },
            { value: "gates", label: "Gates" },
          ]}
        />
        {baseline && (
          <Segmented
            label="Schedule"
            value={plan}
            onChange={setPlan}
            options={[
              { value: "optimized", label: "Optimized" },
              { value: "baseline", label: "Baseline" },
            ]}
          />
        )}
      </div>
      <Panel
        title={isAircraft ? "Aircraft rotations" : "Gate occupancy"}
        note={
          isAircraft
            ? "Bars are flights, labelled with the outstation. Times are UTC."
            : "Bars are handling periods before departure or after arrival. Times are UTC."
        }
        flush
      >
        <Timeline
          lanes={lanes}
          horizonStart={problem.horizon_start}
          blockedLabel={isAircraft ? "Aircraft unavailable" : "Gate closed"}
          minLabelMinutes={isAircraft ? 60 : 120}
        />
      </Panel>
      <Panel
        title={isAircraft ? "Aircraft assignment and availability" : "Gate assignment and availability"}
        note={
          isAircraft
            ? "Utilization is flight time divided by available time between the first scheduled departure and the last scheduled arrival. * marks a rotation taken over from another aircraft."
            : "Utilization is handling time divided by open time between the first scheduled departure and the last scheduled arrival."
        }
        flush
      >
        <div className="overflow-x-auto">
          {isAircraft ? (
            <AircraftTable result={result} lanes={lanes} usage={shown.metrics.aircraft} />
          ) : (
            <GateTable result={result} lanes={lanes} usage={shown.metrics.gates} />
          )}
        </div>
      </Panel>
    </div>
  );
}

export function Resources() {
  return (
    <>
      <PageHeader title="Resource Allocation">
        Which aircraft fly which rotations, and which gates handle them at the hub.
      </PageHeader>
      <ResultGate>{(solved) => <Content {...solved} />}</ResultGate>
    </>
  );
}
