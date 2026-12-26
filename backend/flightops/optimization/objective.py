"""Objective coefficients and independent evaluation of a solution's cost.

``CostModel`` is the single definition of the objective. CP-SAT uses its integer
coefficients; ``evaluate`` recomputes the cost of any finished schedule from them.
"""

from __future__ import annotations

from flightops.config import COST_SCALE, ObjectiveWeights
from flightops.models.domain import Dataset, Flight, FrozenModel
from flightops.models.solution import Solution


class CostBreakdown(FrozenModel):
    """Objective components in hypothetical cost units."""

    delay: float
    passenger_delay: float
    cancellation: float
    aircraft_reassignment: float
    gate_reassignment: float
    total: float


def _scaled(value: float) -> int:
    return round(value * COST_SCALE)


class CostModel:
    def __init__(self, weights: ObjectiveWeights) -> None:
        self._weights = weights
        self.delay = _scaled(weights.delay_minute)
        self.aircraft_change = _scaled(weights.aircraft_reassignment)
        self.gate_change = _scaled(weights.gate_reassignment)

    def passenger_delay(self, flight: Flight) -> int:
        """Scaled cost per delay minute due to the passengers on board."""
        return _scaled(self._weights.passenger_delay_minute * flight.demand)

    def cancellation(self, flight: Flight) -> int:
        w = self._weights
        base = w.cancelled_flight + w.cancelled_passenger * flight.demand
        return _scaled(base * (1 + w.priority_step * (flight.priority - 1)))

    def evaluate(self, dataset: Dataset, solution: Solution) -> CostBreakdown:
        delay = passenger = cancelled = aircraft = gates = 0
        plans = solution.by_flight
        for flight in dataset.flights:
            plan = plans[flight.flight_id]
            if plan.cancelled or plan.departure is None:
                cancelled += self.cancellation(flight)
                continue
            minutes = plan.departure - flight.scheduled_departure
            delay += self.delay * minutes
            passenger += self.passenger_delay(flight) * minutes
            if plan.gate_id != flight.scheduled_gate:
                gates += self.gate_change
            # Aircraft are assigned per rotation, so the change is charged once.
            if flight.leg_index == 0 and plan.aircraft_id != flight.scheduled_aircraft:
                aircraft += self.aircraft_change
        parts = (delay, passenger, cancelled, aircraft, gates)
        return CostBreakdown(
            delay=delay / COST_SCALE,
            passenger_delay=passenger / COST_SCALE,
            cancellation=cancelled / COST_SCALE,
            aircraft_reassignment=aircraft / COST_SCALE,
            gate_reassignment=gates / COST_SCALE,
            total=sum(parts) / COST_SCALE,
        )
