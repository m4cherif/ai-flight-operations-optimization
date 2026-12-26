"""Command-line interface: ``python -m flightops.cli --help``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from flightops.config import OptimizationConfig
from flightops.data.generator import DEFAULT_SEED, generate_dataset
from flightops.data.io import DatasetError, default_dataset_dir, load_dataset, save_dataset
from flightops.evaluation.benchmark import run_benchmark, write_report
from flightops.pipeline import InvalidScheduleError, RunResult, run_scenario
from flightops.scenarios.apply import ScenarioError
from flightops.scenarios.library import build_scenarios

REPOSITORY = Path(__file__).resolve().parents[2]


def _config(args: argparse.Namespace) -> OptimizationConfig:
    values = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    solver = values.setdefault("solver", {})
    rules = values.setdefault("rules", {})
    if args.time_limit is not None:
        solver["time_limit_seconds"] = args.time_limit
    if args.seed is not None:
        solver["random_seed"] = args.seed
    if args.workers is not None:
        solver["num_workers"] = args.workers
    if args.max_delay is not None:
        rules["max_delay_minutes"] = args.max_delay
    if args.no_cancellation:
        rules["allow_cancellation"] = False
    return OptimizationConfig.model_validate(values)


def _print_run(result: RunResult) -> None:
    stats = result.optimized.stats
    print(f"Scenario : {result.scenario.name} ({result.scenario.severity})")
    print(f"Status   : {stats.status} in {stats.wall_time_seconds:.2f} s - {stats.message}")
    if result.baseline.metrics is None:
        print(f"Baseline : {result.baseline.stats.status} - {result.baseline.stats.message}")
    if stats.objective_value is not None:
        print(
            f"Objective: {stats.objective_value:,.1f} cost units, bound {stats.best_bound:,.1f}, "
            f"gap {100 * (stats.optimality_gap or 0):.2f}%"
        )
    if result.comparison:
        print(f"\n{'Metric':34}{'Baseline':>14}{'Optimized':>14}{'Improvement':>14}")
    for row in result.comparison:
        percent = "-" if row.improvement_percent is None else f"{row.improvement_percent:+.1f}%"
        cells = [
            "-" if v is None else f"{v:.3f}" if row.unit == "ratio" else f"{v:,.1f}"
            for v in (row.baseline, row.optimized)
        ]
        print(f"{row.label:34}{cells[0]:>14}{cells[1]:>14}{percent:>14}")


def _generate(args: argparse.Namespace) -> int:
    dataset = generate_dataset(args.seed)
    save_dataset(dataset, args.output)
    scenarios = [s.model_dump(mode="json") for s in build_scenarios(dataset)]
    (args.output / "scenarios.json").write_text(
        json.dumps(scenarios, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        f"Wrote {len(dataset.flights)} flights, {len(dataset.aircraft)} aircraft, "
        f"{len(dataset.gates)} gates and {len(scenarios)} scenarios to {args.output}"
    )
    return 0


def _scenarios(args: argparse.Namespace) -> int:
    for scenario in build_scenarios(load_dataset(args.dataset)):
        print(f"{scenario.scenario_id:34}{len(scenario.disruptions):>3}  {scenario.description}")
    return 0


def _optimize(args: argparse.Namespace) -> int:
    dataset = load_dataset(args.dataset)
    scenarios = {s.scenario_id: s for s in build_scenarios(dataset)}
    if args.scenario not in scenarios:
        raise ScenarioError(f"unknown scenario {args.scenario!r}; see the 'scenarios' command")
    result = run_scenario(dataset, scenarios[args.scenario], _config(args))
    _print_run(result)
    if args.output:
        args.output.write_text(result.model_dump_json() + "\n", encoding="utf-8", newline="\n")
        print(f"\nWrote {args.output}")
    return 0 if result.optimized.plans is not None else 2


def _benchmark(args: argparse.Namespace) -> int:
    dataset = load_dataset(args.dataset)
    scenarios = build_scenarios(dataset)
    demo: Path = args.demo_dir

    def record(result: RunResult) -> None:
        stats = result.optimized.stats
        print(
            f"{result.scenario.scenario_id:34}{stats.status:10}{stats.wall_time_seconds:7.1f} s"
            f"  {result.baseline.stats.objective_value} -> {stats.objective_value}",
            flush=True,
        )
        (demo / f"{result.scenario.scenario_id}.json").write_text(
            result.model_dump_json() + "\n", encoding="utf-8", newline="\n"
        )

    demo.mkdir(parents=True, exist_ok=True)
    report = run_benchmark(dataset, scenarios, _config(args), record)
    write_report(report, args.output)
    (demo / "benchmarks.json").write_text(
        report.model_dump_json() + "\n", encoding="utf-8", newline="\n"
    )
    print(f"Wrote benchmark report to {args.output} and demonstration data to {demo}")
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("flightops.api.main:app", host=args.host, port=args.port)
    return 0


def _add_solver_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dataset", type=Path, help="dataset directory")
    parser.add_argument("--config", type=Path, help="OptimizationConfig as a JSON file")
    parser.add_argument("--time-limit", type=float, help="solver seconds per scenario")
    parser.add_argument("--seed", type=int, help="solver random seed")
    parser.add_argument("--workers", type=int, help="CP-SAT parallel workers")
    parser.add_argument("--max-delay", type=int, help="maximum recovery delay in minutes")
    parser.add_argument("--no-cancellation", action="store_true", help="forbid cancellations")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="flightops", description=__doc__)
    commands = parser.add_subparsers(required=True)

    generate = commands.add_parser("generate-data", help="write the synthetic dataset")
    generate.add_argument("--seed", type=int, default=DEFAULT_SEED)
    generate.add_argument("--output", type=Path, default=default_dataset_dir())
    generate.set_defaults(run=_generate)

    listing = commands.add_parser("scenarios", help="list predefined scenarios")
    listing.add_argument("--dataset", type=Path)
    listing.set_defaults(run=_scenarios)

    optimize = commands.add_parser("optimize", help="solve one scenario")
    optimize.add_argument("scenario")
    optimize.add_argument("--output", type=Path, help="write the full result as JSON")
    _add_solver_options(optimize)
    optimize.set_defaults(run=_optimize)

    benchmark = commands.add_parser(
        "benchmark", help="solve all scenarios; write reports and frontend demonstration data"
    )
    benchmark.add_argument("--output", type=Path, default=REPOSITORY / "benchmarks")
    benchmark.add_argument(
        "--demo-dir", type=Path, default=REPOSITORY / "frontend" / "public" / "demo"
    )
    _add_solver_options(benchmark)
    benchmark.set_defaults(run=_benchmark)

    serve = commands.add_parser("serve", help="start the REST API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(run=_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code: int = args.run(args)
        return code
    except (
        DatasetError,
        ScenarioError,
        InvalidScheduleError,
        ValidationError,
        OSError,
        json.JSONDecodeError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
