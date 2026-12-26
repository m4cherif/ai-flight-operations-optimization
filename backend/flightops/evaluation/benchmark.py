"""Run every predefined scenario and export the results."""

from __future__ import annotations

import os
import platform
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd

from flightops.config import OptimizationConfig
from flightops.evaluation.metrics import MetricComparison
from flightops.models.domain import Dataset, FrozenModel
from flightops.models.scenario import Scenario, Severity
from flightops.models.solution import SolverStats
from flightops.pipeline import RunResult, run_scenario


class BenchmarkEntry(FrozenModel):
    scenario_id: str
    family: str
    name: str
    severity: Severity
    disruptions: int
    baseline_stats: SolverStats
    optimized_stats: SolverStats
    baseline_valid: bool
    optimized_valid: bool
    comparison: tuple[MetricComparison, ...]


class BenchmarkReport(FrozenModel):
    generated_at: datetime
    dataset: str
    synthetic: bool
    seed: int | None
    environment: dict[str, str]
    config: OptimizationConfig
    entries: tuple[BenchmarkEntry, ...]


def _entry(result: RunResult) -> BenchmarkEntry:
    scenario, baseline, optimized = result.scenario, result.baseline, result.optimized
    return BenchmarkEntry(
        scenario_id=scenario.scenario_id,
        family=scenario.family,
        name=scenario.name,
        severity=scenario.severity,
        disruptions=len(scenario.disruptions),
        baseline_stats=baseline.stats,
        optimized_stats=optimized.stats,
        baseline_valid=bool(baseline.validation and baseline.validation.valid),
        optimized_valid=bool(optimized.validation and optimized.validation.valid),
        comparison=result.comparison,
    )


def run_benchmark(
    dataset: Dataset,
    scenarios: tuple[Scenario, ...],
    config: OptimizationConfig,
    on_result: Callable[[RunResult], None] | None = None,
) -> BenchmarkReport:
    entries = []
    for scenario in scenarios:
        result = run_scenario(dataset, scenario, config)
        entries.append(_entry(result))
        if on_result:
            on_result(result)
    return BenchmarkReport(
        generated_at=datetime.now(UTC).replace(microsecond=0),
        dataset=dataset.name,
        synthetic=dataset.synthetic,
        seed=dataset.seed,
        environment={
            "python": platform.python_version(),
            "ortools": version("ortools"),
            "system": platform.system(),
            "logical_cpus": str(os.cpu_count()),
        },
        config=config,
        entries=tuple(entries),
    )


def _table(report: BenchmarkReport) -> pd.DataFrame:
    rows = []
    for entry in report.entries:
        for item in entry.comparison:
            rows.append(
                {
                    "scenario_id": entry.scenario_id,
                    "severity": entry.severity,
                    "solver_status": entry.optimized_stats.status.value,
                    "optimality_gap": entry.optimized_stats.optimality_gap,
                    "solver_seconds": round(entry.optimized_stats.wall_time_seconds, 3),
                    **item.model_dump(exclude={"label", "higher_is_better"}),
                }
            )
    return pd.DataFrame(rows)


def _markdown(report: BenchmarkReport) -> str:
    lines = [
        "| Scenario | Status | Gap | Solve time | Cost (baseline → optimized) | Cost change "
        "| Cancelled flights | Total delay (min) | On-time rate |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for entry in report.entries:
        stats, rows = entry.optimized_stats, {c.metric: c for c in entry.comparison}
        if not rows:
            lines.append(f"| {entry.scenario_id} | {stats.status} | – | – | – | – | – | – | – |")
            continue
        cost, late = rows["operational_cost"], rows["on_time_rate"]
        change = "–" if cost.improvement_percent is None else f"{-cost.improvement_percent:+.1f}%"
        pairs = [
            f"{rows[name].baseline:,.0f} → {rows[name].optimized:,.0f}"
            for name in ("cancelled_flights", "total_delay_minutes")
        ]
        lines.append(
            f"| {entry.scenario_id} | {stats.status} | {100 * (stats.optimality_gap or 0):.1f}% "
            f"| {stats.wall_time_seconds:.1f} s | {cost.baseline:,.0f} → {cost.optimized:,.0f} "
            f"| {change} | {pairs[0]} | {pairs[1]} "
            f"| {100 * (late.baseline or 0):.1f}% → {100 * (late.optimized or 0):.1f}% |"
        )
    return "\n".join(lines) + "\n"


def write_report(report: BenchmarkReport, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "results.json").write_text(
        report.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    _table(report).to_csv(directory / "results.csv", index=False, lineterminator="\n")
    (directory / "summary.md").write_text(_markdown(report), encoding="utf-8", newline="\n")
