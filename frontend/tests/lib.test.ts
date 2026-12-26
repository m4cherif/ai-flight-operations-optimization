import { describe, expect, it } from "vitest";
import { buildRequest, DEFAULT_FORM, validateForm } from "@/features/simulator/request";
import { errorMessage } from "@/lib/api";
import {
  formatDayTime,
  formatDifference,
  formatImprovement,
  formatMetric,
  formatPercent,
} from "@/lib/format";
import {
  aircraftLanes,
  buildRows,
  countStatuses,
  delayHistogram,
  filterRows,
  flightsCsv,
  gateLanes,
  NO_FILTER,
  sortRows,
} from "@/lib/transform";
import { dataset, flight, plan } from "./fixtures";

const problem = dataset([
  flight("1"),
  flight("2", { origin: "LHR", destination: "HUB", rotation_id: "R2" }),
  flight("3", { destination: "CAI" }),
  flight("4"),
]);
const rows = buildRows(problem, [
  plan("1", 0),
  plan("2", 30, { aircraft_id: "A2" }),
  plan("3", null),
  plan("4", 90, { gate_id: "G2" }),
]);

describe("formatting", () => {
  it("formats metrics in their unit", () => {
    expect(formatMetric(0.8125, "ratio")).toBe("81.3%");
    expect(formatMetric(1234, "min")).toBe("1,234 min");
    expect(formatMetric(1234.56, "cost units")).toBe("1,234.6");
    expect(formatMetric(null, "min")).toBe("–");
    expect(formatPercent(null)).toBe("–");
  });

  it("signs differences and uses percentage points for ratios", () => {
    expect(formatDifference(-12, "min")).toBe("−12 min");
    expect(formatDifference(0.05, "ratio")).toBe("+5 pp");
    expect(formatDifference(0, "flights")).toBe("0");
  });

  it("words improvements without assuming they are positive", () => {
    expect(formatImprovement(51.44)).toBe("51.4% better");
    expect(formatImprovement(-10)).toBe("10.0% worse");
    expect(formatImprovement(0.01)).toBe("No change");
    expect(formatImprovement(null)).toBe("–");
  });

  it("shows horizon day and UTC time", () => {
    expect(formatDayTime(problem.horizon_start, 1440 + 390)).toBe("D2 06:30");
  });
});

describe("flight transformation", () => {
  it("classifies delays and detects resource changes", () => {
    expect(rows.map((row) => row.status)).toEqual(["on_time", "delayed", "cancelled", "late"]);
    expect(rows.map((row) => row.aircraftChanged)).toEqual([false, true, false, false]);
    expect(rows.map((row) => row.gateChanged)).toEqual([false, false, false, true]);
    expect(countStatuses(rows)).toEqual({ on_time: 1, delayed: 1, late: 1, cancelled: 1 });
  });

  it("bins every operated flight exactly once", () => {
    const bins = delayHistogram(rows, rows);
    expect(bins.reduce((sum, bin) => sum + bin.optimized, 0)).toBe(3);
    expect(bins.find((bin) => bin.label === "16–30")?.optimized).toBe(1);
  });

  it("filters by text, status, direction, aircraft and change", () => {
    const ids = (patch: object) =>
      filterRows(rows, { ...NO_FILTER, ...patch }, "HUB").map((row) => row.flight.flight_id);
    expect(ids({})).toHaveLength(4);
    expect(ids({ search: " lhr " })).toEqual(["2"]);
    expect(ids({ status: "cancelled" })).toEqual(["3"]);
    expect(ids({ direction: "arrivals" })).toEqual(["2"]);
    expect(ids({ aircraft: "A1" })).toEqual(["1", "3", "4"]);
    expect(ids({ changedOnly: true })).toEqual(["2", "3", "4"]);
  });

  it("sorts by delay with cancelled flights last", () => {
    expect(sortRows(rows, "delay", true).map((row) => row.flight.flight_id)).toEqual([
      "1", "2", "4", "3",
    ]);
  });

  it("builds aircraft and gate lanes without cancelled flights", () => {
    const aircraft = aircraftLanes(problem, rows);
    expect(aircraft.map((lane) => lane.bars.map((bar) => bar.id))).toEqual([["1", "4"], ["2"]]);
    const gates = gateLanes(problem, rows);
    // Departure handling ends at departure; arrival handling starts at arrival.
    expect(gates[0]?.bars.map(({ start, end }) => [start, end])).toEqual([[360, 400], [500, 540]]);
  });

  it("exports the schedule as CSV", () => {
    const [header, first, , third] = flightsCsv(rows, problem.horizon_start).split("\n");
    expect(header?.split(",")).toHaveLength(14);
    expect(first).toContain("2026-03-02T06:40:00.000Z");
    expect(third).toMatch(/,true$/);
  });
});

describe("simulator request", () => {
  it("translates the form into API parameters", () => {
    const request = buildRequest({
      ...DEFAULT_FORM,
      base: "",
      aircraft: ["A1"],
      delays: [{ flightId: "2", minutes: 45 }],
      turnaroundMinutes: 10,
    });
    expect(request.scenario_id).toBeNull();
    expect(request.custom.aircraft_unavailability).toEqual([
      { resource_id: "A1", window: { start: 360, end: 960 } },
    ]);
    expect(request.custom.flight_delays).toEqual([{ flight_id: "2", minutes: 45 }]);
    expect(request.custom.turnaround_increase?.minutes).toBe(10);
  });

  it("accepts the defaults and reports invalid settings", () => {
    expect(validateForm(DEFAULT_FORM)).toEqual([]);
    expect(validateForm({ ...DEFAULT_FORM, base: "" })).toHaveLength(1);
    expect(validateForm({ ...DEFAULT_FORM, maxDelay: NaN, timeLimit: 90 })).toHaveLength(2);
    expect(
      validateForm({ ...DEFAULT_FORM, gates: ["G1"], gateWindow: { start: 60, end: 60 } }),
    ).toHaveLength(1);
  });
});

describe("API errors", () => {
  it("reads FastAPI string and validation details", () => {
    expect(errorMessage({ detail: "Unknown scenario" }, 404)).toBe("Unknown scenario");
    expect(
      errorMessage({ detail: [{ loc: ["body", "rules", "max"], msg: "too large" }] }, 422),
    ).toBe("rules.max: too large");
    expect(errorMessage(undefined, 502)).toBe("Request failed with HTTP status 502.");
  });
});
