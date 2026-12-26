import type { Flight, FlightPlan, Dataset } from "@/types/api";

export function flight(id: string, changes: Partial<Flight> = {}): Flight {
  return {
    flight_id: id,
    flight_number: `SYN${id}`,
    rotation_id: "R1",
    leg_index: 0,
    origin: "HUB",
    destination: "DXB",
    scheduled_departure: 400,
    scheduled_arrival: 470,
    duration: 70,
    scheduled_aircraft: "A1",
    scheduled_gate: "G1",
    compatible_types: ["A320"],
    demand: 100,
    priority: 1,
    initial_delay: 0,
    min_turnaround: 60,
    gate_occupancy: 40,
    ...changes,
  };
}

export function plan(id: string, delay: number | null, changes: Partial<FlightPlan> = {}): FlightPlan {
  return delay === null
    ? { flight_id: id, cancelled: true, departure: null, arrival: null, aircraft_id: null, gate_id: null }
    : {
        flight_id: id,
        cancelled: false,
        departure: 400 + delay,
        arrival: 470 + delay,
        aircraft_id: "A1",
        gate_id: "G1",
        ...changes,
      };
}

export function dataset(flights: Flight[]): Dataset {
  const window = [{ start: 0, end: 2880 }];
  return {
    name: "test",
    synthetic: true,
    seed: 1,
    horizon_start: "2026-03-02T00:00:00Z",
    horizon_minutes: 2880,
    hub: "HUB",
    airports: [],
    aircraft: ["A1", "A2"].map((id) => ({
      aircraft_id: id,
      aircraft_type: "A320",
      capacity: 180,
      max_block_minutes: 280,
      initial_location: "HUB",
      availability_windows: window,
      unavailable_periods: [],
    })),
    gates: ["G1", "G2"].map((id) => ({
      gate_id: id,
      airport: "HUB",
      category: "narrow" as const,
      compatible_types: ["A320"],
      availability_windows: window,
      closures: [],
    })),
    flights,
  };
}
