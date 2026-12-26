"""End-to-end run: scenario, baseline, optimization, validation, metrics, explanation."""

from __future__ import annotations

from datetime import datetime

from flightops.config import OptimizationConfig
from flightops.evaluation.metrics import (
    MetricComparison,
    Metrics,
    compare_metrics,
    compute_metrics,
)
from flightops.explainability.engine import ExplanationEngine, Recommendation
from flightops.models.domain import Dataset, FrozenModel
from flightops.models.scenario import Scenario
from flightops.models.solution import FlightPlan, SolveResult, SolverStats, SolveStatus
from flightops.optimization.base import RecoverySolver
from flightops.optimization.baseline import BaselineSolver
from flightops.optimization.cpsat import CpSatSolver
from flightops.optimization.objective import CostModel
from flightops.scenarios.apply import apply_scenario
from flightops.validation.validator import ValidationReport, validate_solution

OBJECTIVE_TOLERANCE = 1e-3


class InvalidScheduleError(RuntimeError):
    """A solver returned a schedule that fails independent validation."""


class ScheduleTimes(FrozenModel):
    """UTC timestamps for consumers that do not work in horizon minutes."""

    flight_id: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    planned_departure: datetime | None
    planned_arrival: datetime | None


class SolverOutcome(FrozenModel):
    """``metrics``, ``validation`` and ``plans`` are absent when no schedule was found."""

    stats: SolverStats
    plans: tuple[FlightPlan, ...] | None = None
    metrics: Metrics | None = None
    validation: ValidationReport | None = None


class DisruptionImpact(FrozenModel):
    disruption_id: str
    flight_ids: tuple[str, ...]


class RunResult(FrozenModel):
    """Complete, self-contained result shared by the CLI, the API and the static demo."""

    scenario: Scenario
    config: OptimizationConfig
    problem: Dataset
    baseline: SolverOutcome
    optimized: SolverOutcome
    comparison: tuple[MetricComparison, ...]
    impacts: tuple[DisruptionImpact, ...]
    recommendations: tuple[Recommendation, ...]
    timetable: tuple[ScheduleTimes, ...]


def _outcome(problem: Dataset, config: OptimizationConfig, result: SolveResult) -> SolverOutcome:
    if result.solution is None:
        return SolverOutcome(stats=result.stats)
    report = validate_solution(problem, result.solution, config.rules)
    if not report.valid:
        first = report.violations[0]
        raise InvalidScheduleError(
            f"{result.stats.solver}: {len(report.violations)} violation(s); "
            f"first: [{first.rule}] {first.message}"
        )
    metrics = compute_metrics(problem, result.solution, CostModel(config.weights))
    objective = result.stats.objective_value
    if objective is None or abs(objective - metrics.cost.total) > OBJECTIVE_TOLERANCE:
        raise InvalidScheduleError(
            f"{result.stats.solver}: reported objective {objective} differs from the "
            f"recomputed cost {metrics.cost.total}"
        )
    return SolverOutcome(
        stats=result.stats,
        plans=result.solution.plans,
        metrics=metrics,
        validation=report,
    )


def run_scenario(
    dataset: Dataset,
    scenario: Scenario,
    config: OptimizationConfig | None = None,
    optimizer: RecoverySolver | None = None,
) -> RunResult:
    """Run both solvers on the same disrupted problem and evaluate them identically."""
    config = config or OptimizationConfig()
    problem = apply_scenario(dataset, scenario)
    baseline = _outcome(problem, config, BaselineSolver().solve(problem, config))
    solved = (optimizer or CpSatSolver()).solve(problem, config)
    optimized = _outcome(problem, config, solved)

    comparison: tuple[MetricComparison, ...] = ()
    if baseline.metrics and optimized.metrics:
        comparison = compare_metrics(baseline.metrics, optimized.metrics)
    recommendations: tuple[Recommendation, ...] = ()
    impacts: tuple[DisruptionImpact, ...] = ()
    plans: dict[str, FlightPlan] = {}
    if solved.solution:
        assert solved.stats.status in (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
        plans = solved.solution.by_flight
        engine = ExplanationEngine(
            problem, scenario, config, solved.solution, solved.stats, comparison
        )
        recommendations = engine.build()
        impacts = tuple(
            DisruptionImpact(
                disruption_id=d.disruption_id,
                flight_ids=engine.affected_flights(d.disruption_id),
            )
            for d in scenario.disruptions
        )

    def stamp(minute: int | None) -> datetime | None:
        return None if minute is None else problem.to_utc(minute)

    timetable = []
    for flight in problem.flights:
        plan = plans.get(flight.flight_id)
        timetable.append(
            ScheduleTimes(
                flight_id=flight.flight_id,
                scheduled_departure=problem.to_utc(flight.scheduled_departure),
                scheduled_arrival=problem.to_utc(flight.scheduled_arrival),
                planned_departure=stamp(plan.departure if plan else None),
                planned_arrival=stamp(plan.arrival if plan else None),
            )
        )
    return RunResult(
        scenario=scenario,
        config=config,
        problem=problem,
        baseline=baseline,
        optimized=optimized,
        comparison=comparison,
        impacts=impacts,
        recommendations=recommendations,
        timetable=tuple(timetable),
    )
