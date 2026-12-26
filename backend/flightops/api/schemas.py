"""Request and response schemas that exist only at the HTTP boundary."""

from __future__ import annotations

from pydantic import Field, field_validator

from flightops.config import ObjectiveWeights, OptimizationConfig, RecoveryRules, SolverConfig
from flightops.models.domain import FrozenModel
from flightops.scenarios.custom import CustomDisruptions

MAX_API_TIME_LIMIT_SECONDS = 60.0


class HealthResponse(FrozenModel):
    status: str
    version: str
    dataset: str
    synthetic: bool


class ErrorResponse(FrozenModel):
    detail: str


class OptimizeRequest(FrozenModel):
    """Select a predefined scenario, define custom disruptions, or combine both."""

    scenario_id: str | None = Field(default=None, examples=["combined_moderate"])
    custom: CustomDisruptions = CustomDisruptions()
    weights: ObjectiveWeights = ObjectiveWeights()
    rules: RecoveryRules = RecoveryRules()
    solver: SolverConfig = SolverConfig()

    @field_validator("solver")
    @classmethod
    def _limit_time(cls, value: SolverConfig) -> SolverConfig:
        if value.time_limit_seconds > MAX_API_TIME_LIMIT_SECONDS:
            raise ValueError(
                f"time_limit_seconds may not exceed {MAX_API_TIME_LIMIT_SECONDS:.0f} via the API"
            )
        return value

    def config(self) -> OptimizationConfig:
        return OptimizationConfig(weights=self.weights, rules=self.rules, solver=self.solver)
