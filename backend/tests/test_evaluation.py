from __future__ import annotations

from pathlib import Path

import pytest
from flightops.config import ObjectiveWeights, OptimizationConfig
from flightops.evaluation.benchmark import run_benchmark, write_report
from flightops.evaluation.metrics import Metrics, compare_metrics, compute_metrics
from flightops.models.domain import Dataset, TimeWindow
from flightops.models.scenario import Scenario
from flightops.models.solution import FlightPlan, Solution, SolveResult, SolveStatus
from flightops.optimization.baseline import BaselineSolver
from flightops.optimization.objective import CostModel
from flightops.pipeline import InvalidScheduleError, run_scenario

from .conftest import fast_config, gate, plane, round_trip, tiny
from .test_data import published_plan


@pytest.fixture
def problem() -> Dataset:
    return tiny(
        [plane("P1"), plane("P2", unavailable_periods=(TimeWindow(start=100, end=200),))],
        [gate("G1"), gate("G2")],
        [*round_trip("R1", 100, "P1"), *round_trip("R2", 300, "P1", demand=80, priority=2)],
    )


def measure(problem: Dataset, solution: Solution) -> Metrics:
    return compute_metrics(problem, solution, CostModel(ObjectiveWeights()))


def test_metrics_match_hand_calculation(problem: Dataset) -> None:
    changes = {
        "R1-out": {"gate_id": "G2"},
        "R1-in": {"departure": 220, "arrival": 280, "aircraft_id": "P1"},
    }
    plans = [
        p.model_copy(update=changes.get(p.flight_id, {})) for p in published_plan(problem).plans
    ]
    plans = [
        FlightPlan(flight_id=p.flight_id, cancelled=True) if p.flight_id.startswith("R2") else p
        for p in plans
    ]
    result = measure(problem, Solution(plans=tuple(plans)))
    assert (result.scheduled_flights, result.operated_flights, result.cancelled_flights) == (
        4,
        2,
        2,
    )
    assert result.cancelled_passengers == 160
    assert result.on_time_rate == 0.5
    assert (result.average_delay, result.median_delay, result.max_delay) == (15, 15, 30)
    assert result.total_delay_minutes == 30
    assert result.passenger_delay_minutes == 1500
    assert (result.aircraft_reassignments, result.gate_reassignments) == (0, 1)
    # Window 100-450; P2 is out for 100 of those 350 minutes; 120 minutes are flown.
    assert result.aircraft_utilization == pytest.approx(120 / (350 + 250))
    # Departure handling 70-100 lies before the window; arrival handling 280-290 is inside.
    assert result.gate_utilization == pytest.approx(10 / 700)
    cost = result.cost
    assert (cost.delay, cost.passenger_delay, cost.gate_reassignment) == (30, 30, 15)
    assert cost.cancellation == pytest.approx(2 * (1500 + 8 * 80) * 1.25)
    assert cost.total == pytest.approx(75 + cost.cancellation)


def test_undefined_metrics_when_everything_is_cancelled(problem: Dataset) -> None:
    plans = tuple(FlightPlan(flight_id=f.flight_id, cancelled=True) for f in problem.flights)
    cancelled = measure(problem, Solution(plans=plans))
    assert cancelled.on_time_rate is None
    assert cancelled.average_delay is None
    assert cancelled.max_delay is None
    rows = {
        c.metric: c for c in compare_metrics(measure(problem, published_plan(problem)), cancelled)
    }
    assert rows["average_delay"].difference is None
    assert rows["cancelled_flights"].difference == 4
    assert rows["cancelled_flights"].improvement_percent is None  # baseline is zero
    assert rows["operated_flights"].improvement_percent == -100
    assert rows["aircraft_utilization"].improvement_percent is None  # no preferred direction


def test_pipeline_explains_observed_causes(
    dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    result = run_scenario(dataset, scenarios["gate_closure_severe"], fast_config())
    assert result.optimized.plans is not None
    planned = {f.flight_id: f.scheduled_gate for f in dataset.flights}
    moved = {
        p.flight_id
        for p in result.optimized.plans
        if not p.cancelled and p.gate_id != planned[p.flight_id]
    }
    explained = {
        fid for r in result.recommendations if r.category == "gate" for fid in r.flight_ids
    }
    assert moved
    assert explained == moved
    assert any(
        reason.code == "planned_gate_closed" and reason.evidence == "observed"
        for r in result.recommendations
        for reason in r.reasons
    )
    assert {i.disruption_id for i in result.impacts} == {
        d.disruption_id for d in result.scenario.disruptions
    }


class StubSolver:
    """Returns a prepared result so that behaviour does not depend on solver timing."""

    name = "stub"

    def __init__(self, status: SolveStatus, use_baseline: bool) -> None:
        self._status = status
        self._use_baseline = use_baseline

    def solve(self, dataset: Dataset, config: OptimizationConfig) -> SolveResult:
        baseline = BaselineSolver().solve(dataset, config)
        return SolveResult(
            stats=baseline.stats.model_copy(
                update={"solver": self.name, "status": self._status, "optimality_gap": 0.4}
            ),
            solution=baseline.solution if self._use_baseline else published_plan(dataset),
        )


def test_explanation_never_claims_optimality_for_feasible_result(
    dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    solver = StubSolver(SolveStatus.FEASIBLE, use_baseline=True)
    result = run_scenario(dataset, scenarios["combined_severe"], optimizer=solver)
    assert result.recommendations[0].title == "Schedule is feasible, not proven optimal"
    assert "40.00%" in result.recommendations[0].detail


def test_pipeline_rejects_invalid_solver_output(
    dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    solver = StubSolver(SolveStatus.OPTIMAL, use_baseline=False)
    with pytest.raises(InvalidScheduleError):
        run_scenario(dataset, scenarios["combined_severe"], optimizer=solver)


def test_benchmark_exports(
    dataset: Dataset, scenarios: dict[str, Scenario], tmp_path: Path
) -> None:
    report = run_benchmark(dataset, (scenarios["normal"],), fast_config())
    write_report(report, tmp_path)
    assert (tmp_path / "results.json").exists()
    header, *rows = (tmp_path / "results.csv").read_text(encoding="utf-8").splitlines()
    assert "improvement_percent" in header
    assert len(rows) == len(report.entries[0].comparison)
    assert "normal" in (tmp_path / "summary.md").read_text(encoding="utf-8")
