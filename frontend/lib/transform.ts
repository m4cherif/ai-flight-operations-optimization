import type {
  Dataset,
  Disruption,
  Flight,
  FlightPlan,
  Recommendation,
  RunResult,
  TimeWindow,
} from "@/types/api";

export type FlightStatus = "on_time" | "delayed" | "late" | "cancelled";

export const ON_TIME_LIMIT = 15;
export const LATE_LIMIT = 60;

export const STATUS_LABEL: Record<FlightStatus, string> = {
  on_time: "On time",
  delayed: "Delayed 16–60 min",
  late: "Delayed over 60 min",
  cancelled: "Cancelled",
};

export const STATUS_ORDER: FlightStatus[] = ["on_time", "delayed", "late", "cancelled"];

export interface FlightRow {
  flight: Flight;
  plan: FlightPlan;
  status: FlightStatus;
  /** null when cancelled */
  delay: number | null;
  aircraftChanged: boolean;
  gateChanged: boolean;
}

export function flightStatus(delay: number | null): FlightStatus {
  if (delay === null) return "cancelled";
  if (delay <= ON_TIME_LIMIT) return "on_time";
  return delay <= LATE_LIMIT ? "delayed" : "late";
}

export function buildRows(problem: Dataset, plans: FlightPlan[]): FlightRow[] {
  const byFlight = new Map(plans.map((plan) => [plan.flight_id, plan]));
  return problem.flights.flatMap((flight) => {
    const plan = byFlight.get(flight.flight_id);
    if (!plan) return [];
    const delay = plan.departure === null ? null : plan.departure - flight.scheduled_departure;
    return [
      {
        flight,
        plan,
        delay,
        status: flightStatus(delay),
        aircraftChanged: !plan.cancelled && plan.aircraft_id !== flight.scheduled_aircraft,
        gateChanged: !plan.cancelled && plan.gate_id !== flight.scheduled_gate,
      },
    ];
  });
}

export function countStatuses(rows: FlightRow[]): Record<FlightStatus, number> {
  const counts: Record<FlightStatus, number> = { on_time: 0, delayed: 0, late: 0, cancelled: 0 };
  for (const row of rows) counts[row.status] += 1;
  return counts;
}

const DELAY_BINS: { label: string; max: number }[] = [
  { label: "0", max: 0 },
  { label: "1–15", max: 15 },
  { label: "16–30", max: 30 },
  { label: "31–60", max: 60 },
  { label: "61–120", max: 120 },
  { label: ">120", max: Infinity },
];

export function delayHistogram(baseline: FlightRow[], optimized: FlightRow[]) {
  const count = (rows: FlightRow[], index: number) => {
    const min = index === 0 ? -Infinity : (DELAY_BINS[index - 1]?.max ?? 0);
    const max = DELAY_BINS[index]?.max ?? 0;
    return rows.filter((r) => r.delay !== null && r.delay > min && r.delay <= max).length;
  };
  return DELAY_BINS.map((bin, index) => ({
    label: bin.label,
    baseline: count(baseline, index),
    optimized: count(optimized, index),
  }));
}

export interface FlightFilter {
  search: string;
  status: FlightStatus | "all";
  aircraft: string;
  direction: "all" | "departures" | "arrivals";
  changedOnly: boolean;
}

export const NO_FILTER: FlightFilter = {
  search: "",
  status: "all",
  aircraft: "all",
  direction: "all",
  changedOnly: false,
};

export function filterRows(rows: FlightRow[], filter: FlightFilter, hub: string): FlightRow[] {
  const query = filter.search.trim().toLowerCase();
  return rows.filter(({ flight, plan, ...row }) => {
    if (filter.status !== "all" && row.status !== filter.status) return false;
    if (
      filter.aircraft !== "all" &&
      (plan.aircraft_id ?? flight.scheduled_aircraft) !== filter.aircraft
    )
      return false;
    if (filter.direction === "departures" && flight.origin !== hub) return false;
    if (filter.direction === "arrivals" && flight.destination !== hub) return false;
    if (filter.changedOnly && !row.delay && !row.aircraftChanged && !row.gateChanged && !plan.cancelled)
      return false;
    return (
      !query ||
      [
        flight.flight_number,
        flight.flight_id,
        flight.rotation_id,
        flight.origin,
        flight.destination,
        plan.aircraft_id,
        plan.gate_id,
      ].some((value) => value?.toLowerCase().includes(query))
    );
  });
}

export type SortKey = "flight" | "route" | "departure" | "delay" | "aircraft" | "gate" | "status";

export function sortRows(rows: FlightRow[], key: SortKey, ascending: boolean): FlightRow[] {
  const value = (row: FlightRow): string | number => {
    switch (key) {
      case "flight":
        return row.flight.flight_number;
      case "route":
        return `${row.flight.origin}${row.flight.destination}`;
      case "departure":
        return row.flight.scheduled_departure;
      case "delay":
        return row.delay ?? Infinity;
      case "aircraft":
        return row.plan.aircraft_id ?? "~";
      case "gate":
        return row.plan.gate_id ?? "~";
      case "status":
        return STATUS_ORDER.indexOf(row.status);
    }
  };
  const direction = ascending ? 1 : -1;
  return rows.toSorted((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (x === y) return a.flight.scheduled_departure - b.flight.scheduled_departure;
    return (x < y ? -1 : 1) * direction;
  });
}

export interface TimelineBar {
  id: string;
  start: number;
  end: number;
  status: FlightStatus;
  label: string;
  row: FlightRow;
}

export interface TimelineLane {
  id: string;
  note: string;
  bars: TimelineBar[];
  blocked: TimeWindow[];
}

export function aircraftLanes(problem: Dataset, rows: FlightRow[]): TimelineLane[] {
  return problem.aircraft.map((plane) => ({
    id: plane.aircraft_id,
    note: `${plane.aircraft_type} · ${plane.capacity} seats`,
    blocked: plane.unavailable_periods,
    bars: rows.flatMap((row) =>
      row.plan.aircraft_id === plane.aircraft_id &&
      row.plan.departure !== null &&
      row.plan.arrival !== null
        ? [
            {
              id: row.flight.flight_id,
              start: row.plan.departure,
              end: row.plan.arrival,
              status: row.status,
              label:
                row.flight.origin === problem.hub ? row.flight.destination : row.flight.origin,
              row,
            },
          ]
        : [],
    ),
  }));
}

/** Hub gate time used by a leg: before departure, or after arrival. */
export function gateSpan(problem: Dataset, flight: Flight, plan: FlightPlan): TimeWindow | null {
  if (plan.departure === null || plan.arrival === null) return null;
  return flight.origin === problem.hub
    ? { start: plan.departure - flight.gate_occupancy, end: plan.departure }
    : { start: plan.arrival, end: plan.arrival + flight.gate_occupancy };
}

export function gateLanes(problem: Dataset, rows: FlightRow[]): TimelineLane[] {
  return problem.gates.map((gate) => ({
    id: gate.gate_id,
    note: gate.category,
    blocked: gate.closures,
    bars: rows.flatMap((row) => {
      const span = gateSpan(problem, row.flight, row.plan);
      return row.plan.gate_id === gate.gate_id && span
        ? [
            {
              id: row.flight.flight_id,
              ...span,
              status: row.status,
              label: row.flight.flight_number,
              row,
            },
          ]
        : [];
    }),
  }));
}

export function disruptionTitle(disruption: Disruption, problem: Dataset): string {
  const [first] = disruption.resource_ids;
  switch (disruption.type) {
    case "aircraft_unavailable":
      return `Aircraft ${first} unavailable`;
    case "gate_closure":
      return `Gate ${first} closed`;
    case "flight_delay":
      return `${problem.flights.find((f) => f.flight_id === first)?.flight_number ?? first} late by ${disruption.minutes} min`;
    case "turnaround_increase":
      return `Turnaround +${disruption.minutes} min on ${disruption.resource_ids.length} departures`;
  }
}

const DECISIONS = new Set(["delay", "aircraft", "gate", "cancellation"]);

export function decisionsFor(result: RunResult, disruptionId: string): Recommendation[] {
  return result.recommendations.filter(
    (item) => DECISIONS.has(item.category) && item.disruption_ids.includes(disruptionId),
  );
}

export function flightsCsv(rows: FlightRow[], horizonStart: string): string {
  const start = new Date(horizonStart).getTime();
  const stamp = (minute: number | null) =>
    minute === null ? "" : new Date(start + minute * 60_000).toISOString();
  const header = [
    "flight_id",
    "flight_number",
    "origin",
    "destination",
    "scheduled_departure",
    "planned_departure",
    "scheduled_arrival",
    "planned_arrival",
    "delay_minutes",
    "scheduled_aircraft",
    "planned_aircraft",
    "scheduled_gate",
    "planned_gate",
    "cancelled",
  ];
  const lines = rows.map(({ flight, plan, delay }) =>
    [
      flight.flight_id,
      flight.flight_number,
      flight.origin,
      flight.destination,
      stamp(flight.scheduled_departure),
      stamp(plan.departure),
      stamp(flight.scheduled_arrival),
      stamp(plan.arrival),
      delay ?? "",
      flight.scheduled_aircraft,
      plan.aircraft_id ?? "",
      flight.scheduled_gate,
      plan.gate_id ?? "",
      plan.cancelled,
    ].join(","),
  );
  return [header.join(","), ...lines].join("\n") + "\n";
}
