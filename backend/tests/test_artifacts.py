"""The committed benchmark, demonstration files and README must describe the same runs."""

from __future__ import annotations

from pathlib import Path

import pytest
from flightops.evaluation.benchmark import BenchmarkReport
from flightops.evaluation.metrics import compare_metrics, compute_metrics
from flightops.models.domain import Dataset
from flightops.models.scenario import Scenario
from flightops.models.solution import Solution, SolveStatus
from flightops.optimization.objective import CostModel
from flightops.pipeline import RunResult
from flightops.scenarios.apply import apply_scenario
from flightops.validation.validator import validate_solution

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "frontend" / "public" / "demo"


@pytest.fixture(scope="module")
def report() -> BenchmarkReport:
    text = (ROOT / "benchmarks" / "results.json").read_text(encoding="utf-8")
    return BenchmarkReport.model_validate_json(text)


def test_report_covers_all_scenarios_and_matches_demo_copy(
    report: BenchmarkReport, scenarios: dict[str, Scenario]
) -> None:
    assert [e.scenario_id for e in report.entries] == list(scenarios)
    copy = (DEMO / "benchmarks.json").read_text(encoding="utf-8")
    assert BenchmarkReport.model_validate_json(copy) == report


def test_published_schedules_are_valid_and_metrics_recompute(
    report: BenchmarkReport, dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    for entry in report.entries:
        text = (DEMO / f"{entry.scenario_id}.json").read_text(encoding="utf-8")
        result = RunResult.model_validate_json(text)
        problem = apply_scenario(dataset, scenarios[entry.scenario_id])
        assert result.problem == problem
        metrics = []
        for outcome in (result.baseline, result.optimized):
            assert outcome.plans is not None
            solution = Solution(plans=outcome.plans)
            assert validate_solution(problem, solution, report.config.rules).valid
            metrics.append(compute_metrics(problem, solution, CostModel(report.config.weights)))
        assert compare_metrics(metrics[0], metrics[1]) == entry.comparison == result.comparison
        assert result.optimized.stats == entry.optimized_stats
        assert entry.optimized_stats.objective_value == pytest.approx(metrics[1].cost.total)
        if entry.optimized_stats.status is SolveStatus.OPTIMAL:
            assert entry.optimized_stats.best_bound == pytest.approx(metrics[1].cost.total)


def test_readme_contains_the_generated_table() -> None:
    table = (ROOT / "benchmarks" / "summary.md").read_text(encoding="utf-8")
    assert table in (ROOT / "README.md").read_text(encoding="utf-8")
