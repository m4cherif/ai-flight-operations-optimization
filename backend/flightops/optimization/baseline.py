"""Deterministic rule-based recovery.

Rotations are processed once, in scheduled order. Each keeps its own aircraft unless that
aircraft is unusable or later than the swap threshold, in which case the compatible
aircraft that is ready first is used. Gates stay as planned when free, otherwise the first
free compatible gate is taken, otherwise the flight waits. A rotation is cancelled only
when no choice fits within the maximum delay. Decisions are never revisited.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from flightops.config import OptimizationConfig
from flightops.models.domain import (
    Aircraft,
    Dataset,
    Flight,
    Rotation,
    blocked_periods,
    rotation_can_use,
)
from flightops.models.solution import (
    FlightPlan,
    Solution,
    SolveResult,
    SolverStats,
    SolveStatus,
)
from flightops.optimization.objective import CostModel

Span = tuple[int, int]


def _free(busy: list[Span], start: int, end: int) -> bool:
    return all(end <= s or e <= start for s, e in busy)


@dataclass
class _AircraftState:
    location: str
    last_arrival: int
    blocked: list[Span]


@dataclass(frozen=True)
class _Leg:
    departure: int
    gate_id: str


class _BaselineRun:
    def __init__(self, dataset: Dataset, config: OptimizationConfig) -> None:
        self._dataset = dataset
        self._max_delay = config.rules.max_delay_minutes
        self._threshold = config.rules.baseline_swap_threshold_minutes
        horizon = dataset.horizon_minutes
        self._aircraft = {
            a.aircraft_id: _AircraftState(
                location=a.initial_location,
                last_arrival=0,
                blocked=[
                    (w.start, w.end)
                    for w in blocked_periods(a.availability_windows, a.unavailable_periods, horizon)
                ],
            )
            for a in dataset.aircraft
        }
        self._gates: dict[str, list[Span]] = {
            g.gate_id: [
                (w.start, w.end)
                for w in blocked_periods(g.availability_windows, g.closures, horizon)
            ]
            for g in dataset.gates
        }

    def _gate_span(self, flight: Flight, departure: int) -> Span:
        if flight.origin == self._dataset.hub:
            return departure - flight.gate_occupancy, departure
        arrival = departure + flight.duration
        return arrival, arrival + flight.gate_occupancy

    def _pick_gate(self, flight: Flight, departure: int, aircraft_type: str) -> str | None:
        start, end = self._gate_span(flight, departure)
        if start < 0 or end > self._dataset.horizon_minutes:
            return None
        ordered = sorted(
            self._dataset.gates, key=lambda g: (g.gate_id != flight.scheduled_gate, g.gate_id)
        )
        for gate in ordered:
            if aircraft_type in gate.compatible_types and _free(
                self._gates[gate.gate_id], start, end
            ):
                return gate.gate_id
        return None

    def _place_leg(self, flight: Flight, earliest: int, aircraft_type: str) -> _Leg | None:
        """Earliest departure within the delay limit that has a free gate."""
        first = max(earliest, flight.scheduled_departure + flight.initial_delay)
        for departure in range(first, flight.scheduled_departure + self._max_delay + 1):
            gate_id = self._pick_gate(flight, departure, aircraft_type)
            if gate_id:
                return _Leg(departure, gate_id)
        return None

    def _place_rotation(self, rotation: Rotation, plane: Aircraft) -> list[_Leg] | None:
        state = self._aircraft[plane.aircraft_id]
        if state.location != rotation.origin or not rotation_can_use(rotation, plane):
            return None
        turnaround = rotation.first.min_turnaround
        earliest = state.last_arrival + turnaround
        while True:
            legs: list[_Leg] = []
            ready = earliest
            for flight in rotation.legs:
                leg = self._place_leg(flight, ready, plane.aircraft_type)
                if leg is None:
                    return None
                legs.append(leg)
                following = flight.leg_index + 1
                if following < len(rotation.legs):
                    ready = (
                        leg.departure + flight.duration + rotation.legs[following].min_turnaround
                    )
            start = legs[0].departure - turnaround
            end = legs[-1].departure + rotation.last.duration
            conflicts = [e for s, e in state.blocked if start < e and s < end]
            if not conflicts:
                return legs
            earliest = max(conflicts) + turnaround

    def _choose(self, rotation: Rotation) -> tuple[Aircraft, list[_Leg]] | None:
        planned = self._dataset.aircraft_by_id[rotation.scheduled_aircraft]
        placement = self._place_rotation(rotation, planned)
        scheduled = rotation.first.scheduled_departure
        if placement and placement[0].departure - scheduled <= max(
            self._threshold, rotation.first.initial_delay
        ):
            return planned, placement
        best = (planned, placement) if placement else None
        for plane in self._dataset.aircraft:
            if plane.aircraft_id == planned.aircraft_id:
                continue
            candidate = self._place_rotation(rotation, plane)
            if candidate and (best is None or candidate[0].departure < best[1][0].departure):
                best = (plane, candidate)
        return best

    def run(self) -> tuple[Solution, int]:
        plans: dict[str, FlightPlan] = {}
        cancelled = 0
        for rotation in self._dataset.rotations:
            choice = self._choose(rotation)
            if choice is None:
                cancelled += 1
                for flight in rotation.legs:
                    plans[flight.flight_id] = FlightPlan(flight_id=flight.flight_id, cancelled=True)
                continue
            plane, legs = choice
            for flight, leg in zip(rotation.legs, legs, strict=True):
                self._gates[leg.gate_id].append(self._gate_span(flight, leg.departure))
                plans[flight.flight_id] = FlightPlan(
                    flight_id=flight.flight_id,
                    cancelled=False,
                    departure=leg.departure,
                    arrival=leg.departure + flight.duration,
                    aircraft_id=plane.aircraft_id,
                    gate_id=leg.gate_id,
                )
            state = self._aircraft[plane.aircraft_id]
            state.location = rotation.last.destination
            state.last_arrival = legs[-1].departure + rotation.last.duration
        ordered = tuple(plans[f.flight_id] for f in self._dataset.flights)
        return Solution(plans=ordered), cancelled


class BaselineSolver:
    """Rule-based recovery. Its result is feasible but never claimed to be optimal."""

    name = "rule_based_baseline"

    def solve(self, dataset: Dataset, config: OptimizationConfig) -> SolveResult:
        started = time.perf_counter()
        solution, cancelled = _BaselineRun(dataset, config).run()
        elapsed = time.perf_counter() - started
        if cancelled and not config.rules.allow_cancellation:
            return SolveResult(
                stats=SolverStats(
                    solver=self.name,
                    status=SolveStatus.UNKNOWN,
                    wall_time_seconds=elapsed,
                    message=(
                        f"The rules found no slot for {cancelled} rotation(s) and "
                        "cancellation is not allowed. This does not prove infeasibility."
                    ),
                )
            )
        cost = CostModel(config.weights).evaluate(dataset, solution)
        return SolveResult(
            stats=SolverStats(
                solver=self.name,
                status=SolveStatus.FEASIBLE,
                objective_value=cost.total,
                wall_time_seconds=elapsed,
                message="Rule-based schedule; no optimality claim.",
            ),
            solution=solution,
        )
