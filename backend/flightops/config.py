"""Central configuration for the optimization engine."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from flightops.models.domain import FrozenModel

COST_SCALE = 1000
"""Cost units are multiplied by this factor so CP-SAT works on integer coefficients."""

ON_TIME_THRESHOLD_MINUTES = 15
"""A departure is on time when its delay is at most this many minutes."""

Weight = Annotated[float, Field(ge=0, le=100_000)]


class ObjectiveWeights(FrozenModel):
    """Weights in hypothetical cost units. They are not monetary values."""

    delay_minute: Weight = 1.0
    passenger_delay_minute: Weight = 0.02
    cancelled_flight: Weight = 1500.0
    cancelled_passenger: Weight = 8.0
    aircraft_reassignment: Weight = 60.0
    gate_reassignment: Weight = 15.0
    priority_step: float = Field(
        default=0.25,
        ge=0,
        le=5,
        description="Relative cancellation cost increase per priority level above 1",
    )


class RecoveryRules(FrozenModel):
    """Operational limits shared by every solver, plus the baseline's swap rule."""

    max_delay_minutes: int = Field(default=240, ge=0, le=720)
    allow_cancellation: bool = True
    baseline_swap_threshold_minutes: int = Field(
        default=60,
        ge=0,
        le=720,
        description="Baseline looks for another aircraft when its own is later than this",
    )


class SolverConfig(FrozenModel):
    time_limit_seconds: float = Field(default=20.0, gt=0, le=120)
    random_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    num_workers: int = Field(default=12, ge=1, le=32)
    warm_start: bool = Field(
        default=True, description="Pass the validated baseline to CP-SAT as a solution hint"
    )


class OptimizationConfig(FrozenModel):
    weights: ObjectiveWeights = ObjectiveWeights()
    rules: RecoveryRules = RecoveryRules()
    solver: SolverConfig = SolverConfig()
