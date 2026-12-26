/** Mirrors the Pydantic models in backend/flightops. Times are minutes from horizon_start. */

export type Severity = "none" | "low" | "moderate" | "severe";
export type SolveStatus = "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "UNKNOWN" | "MODEL_INVALID";
export type DisruptionType =
  | "aircraft_unavailable"
  | "gate_closure"
  | "flight_delay"
  | "turnaround_increase";

export interface TimeWindow {
  start: number;
  end: number;
}

export interface Aircraft {
  aircraft_id: string;
  aircraft_type: string;
  capacity: number;
  max_block_minutes: number;
  initial_location: string;
  availability_windows: TimeWindow[];
  unavailable_periods: TimeWindow[];
}

export interface Gate {
  gate_id: string;
  airport: string;
  category: "regional" | "narrow" | "wide";
  compatible_types: string[];
  availability_windows: TimeWindow[];
  closures: TimeWindow[];
}

export interface Flight {
  flight_id: string;
  flight_number: string;
  rotation_id: string;
  leg_index: number;
  origin: string;
  destination: string;
  scheduled_departure: number;
  scheduled_arrival: number;
  duration: number;
  scheduled_aircraft: string;
  scheduled_gate: string;
  compatible_types: string[];
  demand: number;
  priority: number;
  initial_delay: number;
  min_turnaround: number;
  gate_occupancy: number;
}

export interface Dataset {
  name: string;
  synthetic: boolean;
  seed: number | null;
  horizon_start: string;
  horizon_minutes: number;
  hub: string;
  airports: { airport_id: string; name: string; is_hub: boolean }[];
  aircraft: Aircraft[];
  gates: Gate[];
  flights: Flight[];
}

export interface Disruption {
  disruption_id: string;
  type: DisruptionType;
  resource_ids: string[];
  window: TimeWindow | null;
  minutes: number | null;
  severity: Severity;
  constraint: string;
}

export interface Scenario {
  scenario_id: string;
  family: string;
  name: string;
  description: string;
  severity: Severity;
  disruptions: Disruption[];
}

export interface ObjectiveWeights {
  delay_minute: number;
  passenger_delay_minute: number;
  cancelled_flight: number;
  cancelled_passenger: number;
  aircraft_reassignment: number;
  gate_reassignment: number;
  priority_step: number;
}

export interface OptimizationConfig {
  weights: ObjectiveWeights;
  rules: {
    max_delay_minutes: number;
    allow_cancellation: boolean;
    baseline_swap_threshold_minutes: number;
  };
  solver: {
    time_limit_seconds: number;
    random_seed: number;
    num_workers: number;
    warm_start: boolean;
  };
}

export interface FlightPlan {
  flight_id: string;
  cancelled: boolean;
  departure: number | null;
  arrival: number | null;
  aircraft_id: string | null;
  gate_id: string | null;
}

export interface SolverStats {
  solver: string;
  status: SolveStatus;
  objective_value: number | null;
  best_bound: number | null;
  optimality_gap: number | null;
  wall_time_seconds: number;
  num_variables: number | null;
  num_constraints: number | null;
  message: string;
}

export interface CostBreakdown {
  delay: number;
  passenger_delay: number;
  cancellation: number;
  aircraft_reassignment: number;
  gate_reassignment: number;
  total: number;
}

export interface ResourceUtilization {
  resource_id: string;
  busy_minutes: number;
  available_minutes: number;
  utilization: number | null;
}

export interface Metrics {
  scheduled_flights: number;
  operated_flights: number;
  cancelled_flights: number;
  cancelled_passengers: number;
  on_time_rate: number | null;
  average_delay: number | null;
  median_delay: number | null;
  max_delay: number | null;
  total_delay_minutes: number;
  passenger_delay_minutes: number;
  aircraft_utilization: number | null;
  gate_utilization: number | null;
  aircraft_reassignments: number;
  gate_reassignments: number;
  cost: CostBreakdown;
  aircraft: ResourceUtilization[];
  gates: ResourceUtilization[];
}

export interface MetricComparison {
  metric: string;
  label: string;
  unit: string;
  higher_is_better: boolean | null;
  baseline: number | null;
  optimized: number | null;
  difference: number | null;
  improvement_percent: number | null;
}

export interface SolverOutcome {
  stats: SolverStats;
  plans: FlightPlan[] | null;
  metrics: Metrics | null;
  validation: {
    valid: boolean;
    rules_checked: string[];
    violations: { rule: string; message: string; flight_ids: string[] }[];
  } | null;
}

export type RecommendationCategory =
  | "solver"
  | "disruption"
  | "delay"
  | "aircraft"
  | "gate"
  | "cancellation"
  | "improvement"
  | "tradeoff";

export interface Recommendation {
  category: RecommendationCategory;
  title: string;
  detail: string;
  reasons: { code: string; evidence: "observed" | "inferred"; text: string }[];
  flight_ids: string[];
  aircraft_ids: string[];
  gate_ids: string[];
  disruption_ids: string[];
  values: Record<string, number>;
}

export interface RunResult {
  scenario: Scenario;
  config: OptimizationConfig;
  problem: Dataset;
  baseline: SolverOutcome;
  optimized: SolverOutcome;
  comparison: MetricComparison[];
  impacts: { disruption_id: string; flight_ids: string[] }[];
  recommendations: Recommendation[];
}

export interface BenchmarkEntry {
  scenario_id: string;
  family: string;
  name: string;
  severity: Severity;
  disruptions: number;
  baseline_stats: SolverStats;
  optimized_stats: SolverStats;
  baseline_valid: boolean;
  optimized_valid: boolean;
  comparison: MetricComparison[];
}

export interface BenchmarkReport {
  generated_at: string;
  dataset: string;
  synthetic: boolean;
  seed: number | null;
  environment: Record<string, string>;
  config: OptimizationConfig;
  entries: BenchmarkEntry[];
}

export interface OptimizeRequest {
  scenario_id: string | null;
  custom: {
    aircraft_unavailability: { resource_id: string; window: TimeWindow }[];
    gate_closures: { resource_id: string; window: TimeWindow }[];
    flight_delays: { flight_id: string; minutes: number }[];
    turnaround_increase: { minutes: number; window: TimeWindow } | null;
  };
  weights: ObjectiveWeights;
  rules: OptimizationConfig["rules"];
  solver: Partial<OptimizationConfig["solver"]>;
}
