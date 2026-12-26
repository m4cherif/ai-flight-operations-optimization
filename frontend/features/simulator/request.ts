import type { ObjectiveWeights, OptimizeRequest, TimeWindow } from "@/types/api";

export interface SimulatorForm {
  base: string;
  aircraft: string[];
  aircraftWindow: TimeWindow;
  gates: string[];
  gateWindow: TimeWindow;
  delays: { flightId: string; minutes: number }[];
  turnaroundMinutes: number;
  turnaroundWindow: TimeWindow;
  maxDelay: number;
  allowCancellation: boolean;
  weights: ObjectiveWeights;
  timeLimit: number;
}

export const DEFAULT_WEIGHTS: ObjectiveWeights = {
  delay_minute: 1,
  passenger_delay_minute: 0.02,
  cancelled_flight: 1500,
  cancelled_passenger: 8,
  aircraft_reassignment: 60,
  gate_reassignment: 15,
  priority_step: 0.25,
};

export const DEFAULT_FORM: SimulatorForm = {
  base: "normal",
  aircraft: [],
  aircraftWindow: { start: 360, end: 960 },
  gates: [],
  gateWindow: { start: 420, end: 780 },
  delays: [],
  turnaroundMinutes: 0,
  turnaroundWindow: { start: 480, end: 1440 },
  maxDelay: 240,
  allowCancellation: true,
  weights: DEFAULT_WEIGHTS,
  timeLimit: 20,
};

const WEIGHT_LIMIT = 100_000;

/** Problems that would make the API reject the request, in reading order. */
export function validateForm(form: SimulatorForm): string[] {
  const problems: string[] = [];
  const between = (value: number, min: number, max: number) =>
    Number.isFinite(value) && value >= min && value <= max;
  const wholeBetween = (value: number, min: number, max: number) =>
    Number.isInteger(value) && between(value, min, max);

  if (form.aircraft.length && form.aircraftWindow.end <= form.aircraftWindow.start)
    problems.push("Aircraft unavailability must end after it starts.");
  if (form.gates.length && form.gateWindow.end <= form.gateWindow.start)
    problems.push("Gate closure must end after it starts.");
  if (form.delays.some((delay) => !wholeBetween(delay.minutes, 1, 720)))
    problems.push("Each flight delay must be a whole number from 1 to 720 minutes.");
  if (!wholeBetween(form.turnaroundMinutes, 0, 240))
    problems.push("The turnaround increase must be a whole number from 0 to 240 minutes.");
  if (form.turnaroundMinutes > 0 && form.turnaroundWindow.end <= form.turnaroundWindow.start)
    problems.push("The turnaround period must end after it starts.");
  if (!wholeBetween(form.maxDelay, 0, 720))
    problems.push("The maximum recovery delay must be a whole number from 0 to 720 minutes.");
  if (!between(form.timeLimit, 1, 60))
    problems.push("The solver time limit must be from 1 to 60 seconds.");
  if (Object.values(form.weights).some((weight) => !between(weight, 0, WEIGHT_LIMIT)))
    problems.push("Objective weights must be from 0 to 100,000.");
  if (
    !form.base &&
    !form.aircraft.length &&
    !form.gates.length &&
    !form.delays.length &&
    form.turnaroundMinutes === 0
  )
    problems.push("Choose a starting scenario or add at least one disruption.");
  return problems;
}

export function buildRequest(form: SimulatorForm): OptimizeRequest {
  return {
    scenario_id: form.base || null,
    custom: {
      aircraft_unavailability: form.aircraft.map((id) => ({
        resource_id: id,
        window: form.aircraftWindow,
      })),
      gate_closures: form.gates.map((id) => ({ resource_id: id, window: form.gateWindow })),
      flight_delays: form.delays.map(({ flightId, minutes }) => ({
        flight_id: flightId,
        minutes,
      })),
      turnaround_increase:
        form.turnaroundMinutes > 0
          ? { minutes: form.turnaroundMinutes, window: form.turnaroundWindow }
          : null,
    },
    weights: form.weights,
    rules: {
      max_delay_minutes: form.maxDelay,
      allow_cancellation: form.allowCancellation,
      baseline_swap_threshold_minutes: 60,
    },
    solver: { time_limit_seconds: form.timeLimit },
  };
}
