"use client";

import { ArrowDown, ArrowUp, ArrowUpDown, Search } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { ResultGate, type SolvedResult } from "@/components/ResultGate";
import { Timeline } from "@/components/Timeline";
import { PageHeader, Panel, Segmented, StatusBadge } from "@/components/ui";
import { formatDayTime } from "@/lib/format";
import {
  aircraftLanes,
  buildRows,
  filterRows,
  NO_FILTER,
  sortRows,
  STATUS_LABEL,
  STATUS_ORDER,
  type FlightFilter,
  type FlightRow,
  type SortKey,
} from "@/lib/transform";

const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: "flight", label: "Flight" },
  { key: "route", label: "Route" },
  { key: "departure", label: "Departure (UTC)" },
  { key: "delay", label: "Delay", numeric: true },
  { key: "aircraft", label: "Aircraft" },
  { key: "gate", label: "Hub gate" },
  { key: "status", label: "Status" },
];

/** Planned value, with the replaced value struck through when it changed. */
function Change({ from, to }: { from: string; to: string }) {
  if (from === to) return <>{to}</>;
  return (
    <>
      <span className="font-semibold">{to}</span>{" "}
      <s className="text-xs text-muted">
        <span className="sr-only">was </span>
        {from}
      </s>
    </>
  );
}

function Filters({
  filter,
  aircraft,
  onChange,
}: {
  filter: FlightFilter;
  aircraft: string[];
  onChange: (filter: FlightFilter) => void;
}) {
  const set = (patch: Partial<FlightFilter>) => onChange({ ...filter, ...patch });
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2">
      <label className="relative">
        <span className="sr-only">Search flights</span>
        <Search size={15} aria-hidden className="absolute top-2.5 left-2.5 text-muted" />
        <input
          type="search"
          className="control w-60 !pl-8"
          placeholder="Flight, airport, aircraft, gate"
          value={filter.search}
          onChange={(event) => set({ search: event.target.value })}
        />
      </label>
      <select
        aria-label="Status"
        className="control"
        value={filter.status}
        onChange={(event) => set({ status: event.target.value as FlightFilter["status"] })}
      >
        <option value="all">All statuses</option>
        {STATUS_ORDER.map((status) => (
          <option key={status} value={status}>
            {STATUS_LABEL[status]}
          </option>
        ))}
      </select>
      <select
        aria-label="Direction"
        className="control"
        value={filter.direction}
        onChange={(event) => set({ direction: event.target.value as FlightFilter["direction"] })}
      >
        <option value="all">Both directions</option>
        <option value="departures">Hub departures</option>
        <option value="arrivals">Hub arrivals</option>
      </select>
      <select
        aria-label="Aircraft"
        className="control"
        value={filter.aircraft}
        onChange={(event) => set({ aircraft: event.target.value })}
      >
        <option value="all">All aircraft</option>
        {aircraft.map((id) => (
          <option key={id}>{id}</option>
        ))}
      </select>
      <label className="flex h-9 items-center gap-2 px-1">
        <input
          type="checkbox"
          className="size-4"
          checked={filter.changedOnly}
          onChange={(event) => set({ changedOnly: event.target.checked })}
        />
        Changed flights only
      </label>
    </div>
  );
}

function FlightTable({ rows, horizonStart }: { rows: FlightRow[]; horizonStart: string }) {
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>({
    key: "departure",
    ascending: true,
  });
  const sorted = sortRows(rows, sort.key, sort.ascending);
  const heading = (key: SortKey, label: string): ReactNode => {
    const active = sort.key === key;
    const Icon = !active ? ArrowUpDown : sort.ascending ? ArrowUp : ArrowDown;
    return (
      <button
        type="button"
        className="inline-flex items-center gap-1"
        onClick={() => setSort({ key, ascending: active ? !sort.ascending : true })}
      >
        {label}
        <Icon size={13} aria-hidden className={active ? "text-ink" : "opacity-50"} />
      </button>
    );
  };
  if (!rows.length) return <p className="p-4 text-muted">No flights match these filters.</p>;
  return (
    <div className="relative max-h-[70vh] overflow-auto">
      <table className="table">
        <thead className="sticky top-0 z-10 bg-surface">
          <tr>
            {COLUMNS.map(({ key, label, numeric }) => (
              <th
                key={key}
                className={numeric ? "num" : undefined}
                aria-sort={
                  sort.key === key ? (sort.ascending ? "ascending" : "descending") : "none"
                }
              >
                {heading(key, label)}
              </th>
            )).toSpliced(3, 0, <th key="arrival">Arrival (UTC)</th>)}
          </tr>
        </thead>
        <tbody>
          {sorted.map(({ flight, plan, delay, status }) => (
            <tr key={flight.flight_id}>
              <td className="whitespace-nowrap">
                <span className="font-medium">{flight.flight_number}</span>
                <span className="block text-xs text-muted">
                  {flight.rotation_id} · {flight.demand} pax
                </span>
              </td>
              <td className="whitespace-nowrap">
                {flight.origin}–{flight.destination}
              </td>
              {(
                [
                  [flight.scheduled_departure, plan.departure],
                  [flight.scheduled_arrival, plan.arrival],
                ] as const
              ).map(([scheduled, planned], index) => (
                <td key={index} className="whitespace-nowrap tabular-nums">
                  {planned === null ? (
                    <s className="text-muted">{formatDayTime(horizonStart, scheduled)}</s>
                  ) : (
                    <Change
                      from={formatDayTime(horizonStart, scheduled)}
                      to={formatDayTime(horizonStart, planned)}
                    />
                  )}
                </td>
              ))}
              <td className="num">{delay === null ? "–" : `${delay} min`}</td>
              <td className="whitespace-nowrap">
                {plan.aircraft_id ? (
                  <Change from={flight.scheduled_aircraft} to={plan.aircraft_id} />
                ) : (
                  "–"
                )}
              </td>
              <td className="whitespace-nowrap">
                {plan.gate_id ? <Change from={flight.scheduled_gate} to={plan.gate_id} /> : "–"}
              </td>
              <td>
                <StatusBadge status={status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Content({ result, plans }: SolvedResult) {
  const [filter, setFilter] = useState<FlightFilter>(NO_FILTER);
  const [view, setView] = useState<"table" | "timeline">("table");
  const { problem } = result;
  const rows = useMemo(() => buildRows(problem, plans), [problem, plans]);
  const visible = filterRows(rows, filter, problem.hub);
  return (
    <>
      <Filters
        filter={filter}
        aircraft={problem.aircraft.map((a) => a.aircraft_id)}
        onChange={setFilter}
      />
      <Panel
        title={view === "table" ? "Flight schedule" : "Scheduling timeline"}
        note={`${visible.length} of ${rows.length} flights. D1 and D2 are the days of the planning horizon.`}
        flush
        actions={
          <Segmented
            label="View"
            value={view}
            onChange={setView}
            options={[
              { value: "table", label: "Table" },
              { value: "timeline", label: "Timeline" },
            ]}
          />
        }
      >
        {view === "table" ? (
          <FlightTable rows={visible} horizonStart={problem.horizon_start} />
        ) : (
          <Timeline
            lanes={aircraftLanes(problem, visible).filter((lane) => lane.bars.length)}
            horizonStart={problem.horizon_start}
            blockedLabel="Aircraft unavailable"
          />
        )}
      </Panel>
    </>
  );
}

export function Flights() {
  return (
    <>
      <PageHeader title="Flight Scheduling">
        Optimized times and resources for every flight. A struck-through value is the published plan
        that was replaced.
      </PageHeader>
      <ResultGate>{(solved) => <Content {...solved} />}</ResultGate>
    </>
  );
}
