"""Small instances with hand-verifiable optima, plus full-size validity checks.

Each ``round_trip`` needs 40 min of preparation, flies 150 min door to door, carries 50
passengers per leg and therefore costs 2 legs * (1 + 0.02 * 50) = 4 units per delay minute.
"""

from __future__ import annotations

import pytest
from flightops.config import ObjectiveWeights, OptimizationConfig, SolverConfig
from flightops.models.domain import Dataset, TimeWindow
from flightops.models.scenario import Scenario
from flightops.models.solution import FlightPlan, SolverStats, SolveStatus
from flightops.optimization.base import RecoverySolver
from flightops.optimization.baseline import BaselineSolver
from flightops.optimization.cpsat import CpSatSolver
from flightops.optimization.objective import CostModel
from flightops.pipeline import run_scenario
from flightops.scenarios.apply import apply_scenario
from flightops.validation.validator import validate_solution

from .conftest import fast_config, gate, plane, round_trip, tiny


def solve(
    problem: Dataset, config: OptimizationConfig | None = None
) -> tuple[SolverStats, dict[str, FlightPlan]]:
    config = config or fast_config()
    result = CpSatSolver().solve(problem, config)
    if result.solution is None:
        return result.stats, {}
    assert validate_solution(problem, result.solution, config.rules).violations == ()
    return result.stats, result.solution.by_flight


def test_undisrupted_schedule_costs_nothing() -> None:
    problem = tiny([plane("P1")], [gate("G1")], round_trip("R1", 100, "P1"))
    stats, _ = solve(problem)
    assert stats.status is SolveStatus.OPTIMAL
    assert stats.objective_value == 0
    assert stats.optimality_gap == 0


def test_overlap_is_resolved_by_minimum_turnaround_delay() -> None:
    # R1 lands at 250, so R2 may leave at 290 instead of 270: 20 min * 4 units = 80.
    flights = [*round_trip("R1", 100, "P1", "G1"), *round_trip("R2", 270, "P1", "G2")]
    stats, plans = solve(tiny([plane("P1")], [gate("G1"), gate("G2")], flights))
    assert plans["R2-out"].departure == 290
    assert stats.objective_value == pytest.approx(80)


def test_swap_is_preferred_when_cheaper_than_delay() -> None:
    # Same conflict with a spare aircraft: one reassignment costs 60 < 80.
    flights = [*round_trip("R1", 100, "P1", "G1"), *round_trip("R2", 270, "P1", "G2")]
    problem = tiny([plane("P1"), plane("P2")], [gate("G1"), gate("G2")], flights)
    stats, plans = solve(problem)
    assert stats.objective_value == pytest.approx(60)
    assert {plans["R1-out"].aircraft_id, plans["R2-out"].aircraft_id} == {"P1", "P2"}
    assert plans["R2-out"].departure == 270


def test_weights_change_the_decision() -> None:
    flights = [*round_trip("R1", 100, "P1", "G1"), *round_trip("R2", 270, "P1", "G2")]
    problem = tiny([plane("P1"), plane("P2")], [gate("G1"), gate("G2")], flights)
    config = fast_config().model_copy(
        update={"weights": ObjectiveWeights(aircraft_reassignment=500)}
    )
    stats, plans = solve(problem, config)
    assert stats.objective_value == pytest.approx(80)
    assert plans["R2-out"].aircraft_id == "P1"


def test_spare_aircraft_is_unusable_when_too_small_incompatible_or_away() -> None:
    flights = [*round_trip("R1", 100, "P1", "G1"), *round_trip("R2", 270, "P1", "G2")]
    fleet = [
        plane("P1"),
        plane("SMALL", capacity=49),
        plane("SHORT", max_block_minutes=59),
        plane("OTHER", aircraft_type="X"),
        plane("AWAY", initial_location="AAA"),
    ]
    stats, plans = solve(tiny(fleet, [gate("G1"), gate("G2")], flights))
    assert stats.objective_value == pytest.approx(80)
    assert {p.aircraft_id for p in plans.values()} == {"P1"}


def test_aircraft_outage_delays_departure_until_prepared() -> None:
    # Released at 90 plus 40 min of preparation: departure at 130, 30 min * 4 units = 120.
    down = plane("P1", unavailable_periods=(TimeWindow(start=50, end=90),))
    stats, plans = solve(tiny([down], [gate("G1")], round_trip("R1", 100, "P1")))
    assert plans["R1-out"].departure == 130
    assert stats.objective_value == pytest.approx(120)


def test_gate_closure_moves_flight_to_open_gate() -> None:
    closed = gate("G1", closures=(TimeWindow(start=60, end=120),))
    stats, plans = solve(tiny([plane("P1")], [closed, gate("G2")], round_trip("R1", 100, "P1")))
    assert plans["R1-out"].gate_id == "G2"
    assert plans["R1-in"].gate_id == "G1"
    assert stats.objective_value == pytest.approx(15)


def test_gate_must_accept_assigned_aircraft_type() -> None:
    closed = gate("G1", closures=(TimeWindow(start=60, end=120),))
    other = gate("GX", compatible_types=("X",))
    _, plans = solve(tiny([plane("P1")], [closed, other], round_trip("R1", 100, "P1")))
    assert plans["R1-out"].gate_id == "G1"
    assert plans["R1-out"].departure == 150  # reopening at 120 plus 30 min of handling


def test_single_gate_separates_simultaneous_departures() -> None:
    flights = [*round_trip("R1", 100, "P1"), *round_trip("R2", 100, "P2")]
    _, plans = solve(tiny([plane("P1"), plane("P2")], [gate("G1")], flights))
    departures = sorted(p.departure for fid, p in plans.items() if fid.endswith("out"))
    assert departures == [100, 130]


def test_rotation_is_cancelled_as_a_unit_beyond_the_delay_limit() -> None:
    down = plane("P1", unavailable_periods=(TimeWindow(start=50, end=400),))
    stats, plans = solve(
        tiny([down], [gate("G1")], round_trip("R1", 100, "P1")), fast_config(max_delay_minutes=60)
    )
    assert all(p.cancelled and p.aircraft_id is None and p.gate_id is None for p in plans.values())
    assert stats.objective_value == pytest.approx(2 * (1500 + 8 * 50))


def test_infeasible_when_cancellation_is_forbidden() -> None:
    down = plane("P1", unavailable_periods=(TimeWindow(start=50, end=400),))
    problem = tiny([down], [gate("G1")], round_trip("R1", 100, "P1"))
    config = fast_config(max_delay_minutes=60, allow_cancellation=False)
    stats, plans = solve(problem, config)
    assert stats.status is SolveStatus.INFEASIBLE
    assert stats.objective_value is None
    assert plans == {}
    assert BaselineSolver().solve(problem, config).solution is None


def test_priority_decides_which_rotation_is_cancelled() -> None:
    flights = [
        *round_trip("R1", 100, "P1", "G1"),
        *round_trip("R2", 100, "P1", "G2", priority=3),
    ]
    problem = tiny([plane("P1")], [gate("G1"), gate("G2")], flights)
    _, plans = solve(problem, fast_config(max_delay_minutes=30))
    assert plans["R1-out"].cancelled
    assert not plans["R2-out"].cancelled


def test_outstation_aircraft_flies_home_before_hub_rotation() -> None:
    inbound = round_trip("R0", 10, "AWAY")[1].model_copy(update={"leg_index": 0})
    flights = [inbound, *round_trip("R1", 170, "AWAY")]
    problem = tiny([plane("AWAY", initial_location="AAA")], [gate("G1")], flights)
    _, plans = solve(problem)
    # Inbound lands at 160; 40 min of turnaround allows departure at 200.
    assert plans["R0-in"].arrival == 160
    assert plans["R1-out"].departure == 200


def test_solver_objective_equals_independent_cost() -> None:
    flights = [
        *round_trip("R1", 100, "P1", "G1", initial_delay=17, demand=73),
        *round_trip("R2", 270, "P1", "G2", demand=31, priority=2),
    ]
    problem = tiny([plane("P1")], [gate("G1"), gate("G2")], flights)
    config = fast_config()
    result = CpSatSolver().solve(problem, config)
    assert result.solution is not None
    cost = CostModel(config.weights).evaluate(problem, result.solution)
    assert result.stats.objective_value == pytest.approx(cost.total)


def test_unknown_status_when_time_is_exhausted(
    dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    problem = apply_scenario(dataset, scenarios["combined_severe"])
    config = OptimizationConfig(solver=SolverConfig(time_limit_seconds=0.001, warm_start=False))
    result = CpSatSolver().solve(problem, config)
    assert result.stats.status is SolveStatus.UNKNOWN
    assert result.solution is None


def test_baseline_keeps_published_plan_and_waits_its_turn() -> None:
    flights = [*round_trip("R1", 100, "P1", "G1"), *round_trip("R2", 270, "P1", "G2")]
    problem = tiny([plane("P1"), plane("P2")], [gate("G1"), gate("G2")], flights)
    result = BaselineSolver().solve(problem, fast_config())
    assert result.solution is not None
    plans = result.solution.by_flight
    # A 20 min delay is below the swap threshold, so the rule keeps P1.
    assert plans["R2-out"].aircraft_id == "P1"
    assert plans["R2-out"].departure == 290
    assert result.stats.status is SolveStatus.FEASIBLE


def test_every_scenario_has_valid_deterministic_baseline(
    dataset: Dataset, scenarios: dict[str, Scenario]
) -> None:
    config = OptimizationConfig()
    solver: RecoverySolver = BaselineSolver()
    for scenario in scenarios.values():
        problem = apply_scenario(dataset, scenario)
        first, second = solver.solve(problem, config), solver.solve(problem, config)
        assert first.solution is not None
        assert first.solution == second.solution
        assert validate_solution(problem, first.solution, config.rules).violations == ()


@pytest.mark.parametrize("scenario_id", ["normal", "gate_closure_severe", "combined_moderate"])
def test_full_size_optimization_is_valid(
    dataset: Dataset, scenarios: dict[str, Scenario], scenario_id: str
) -> None:
    config = OptimizationConfig(solver=SolverConfig(time_limit_seconds=20))
    result = run_scenario(dataset, scenarios[scenario_id], config)
    assert result.optimized.validation is not None
    assert result.optimized.validation.valid
    assert result.baseline.metrics is not None
    assert result.optimized.metrics is not None
    # Only a proof of optimality guarantees this: the baseline is a hint, not a bound.
    if result.optimized.stats.status is SolveStatus.OPTIMAL:
        assert result.optimized.metrics.cost.total <= result.baseline.metrics.cost.total
