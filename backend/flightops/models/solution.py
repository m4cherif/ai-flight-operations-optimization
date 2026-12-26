"""Solution and solver statistics."""

from __future__ import annotations

from enum import StrEnum

from flightops.models.domain import FrozenModel


class SolveStatus(StrEnum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"
    MODEL_INVALID = "MODEL_INVALID"


class FlightPlan(FrozenModel):
    """Decision for one leg. Cancelled legs carry no times and no resources."""

    flight_id: str
    cancelled: bool
    departure: int | None = None
    arrival: int | None = None
    aircraft_id: str | None = None
    gate_id: str | None = None


class Solution(FrozenModel):
    plans: tuple[FlightPlan, ...]

    @property
    def by_flight(self) -> dict[str, FlightPlan]:
        return {p.flight_id: p for p in self.plans}


class SolverStats(FrozenModel):
    solver: str
    status: SolveStatus
    objective_value: float | None = None
    best_bound: float | None = None
    optimality_gap: float | None = None
    wall_time_seconds: float
    num_variables: int | None = None
    num_constraints: int | None = None
    message: str


class SolveResult(FrozenModel):
    """``solution`` is present only for OPTIMAL and FEASIBLE."""

    stats: SolverStats
    solution: Solution | None = None
