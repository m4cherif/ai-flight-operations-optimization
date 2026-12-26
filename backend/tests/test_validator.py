"""The validator must detect each broken rule in a hand-made schedule."""

from __future__ import annotations

from typing import Any

import pytest
from flightops.config import RecoveryRules
from flightops.models.domain import Dataset, TimeWindow
from flightops.models.solution import Solution
from flightops.validation.validator import Rule, validate_solution

from .conftest import DAY, gate, plane, round_trip, tiny
from .test_data import published_plan


@pytest.fixture
def problem() -> Dataset:
    return tiny(
        [
            plane("P1"),
            plane("P2"),
            plane("SMALL", capacity=10),
            plane("OTHER", aircraft_type="X"),
            plane("SHORT", max_block_minutes=30),
            plane("AWAY", initial_location="AAA"),
            plane("DOWN", unavailable_periods=(TimeWindow(start=200, end=260),)),
            plane("MIDSTOP", unavailable_periods=(TimeWindow(start=165, end=168),)),
            plane("LATE", availability_windows=(TimeWindow(start=90, end=DAY),)),
        ],
        [
            gate("G1"),
            gate("G2"),
            gate("GX", compatible_types=("X",)),
            gate("SHUT", closures=(TimeWindow(start=80, end=90),)),
        ],
        [
            *round_trip("R1", 100, "P1", "G1"),
            *round_trip("R2", 300, "P1", "G1"),
        ],
    )


def altered(problem: Dataset, changes: dict[str, dict[str, Any]]) -> set[Rule]:
    base = published_plan(problem)
    plans = tuple(p.model_copy(update=changes.get(p.flight_id, {})) for p in base.plans)
    report = validate_solution(problem, Solution(plans=plans), RecoveryRules(max_delay_minutes=60))
    assert report.valid == (not report.violations)
    return {v.rule for v in report.violations}


def both(aircraft_id: str) -> dict[str, dict[str, Any]]:
    return {leg: {"aircraft_id": aircraft_id} for leg in ("R1-out", "R1-in")}


def shifted(departure: int) -> dict[str, Any]:
    return {"departure": departure, "arrival": departure + 60}


def test_published_plan_is_valid(problem: Dataset) -> None:
    assert altered(problem, {}) == set()


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        (both("SMALL"), Rule.AIRCRAFT_CAPACITY),
        (both("OTHER"), Rule.AIRCRAFT_COMPATIBILITY),
        (both("SHORT"), Rule.AIRCRAFT_COMPATIBILITY),
        (both("AWAY"), Rule.AIRCRAFT_LOCATION),
        (both("DOWN"), Rule.AIRCRAFT_AVAILABILITY),
        (both("MIDSTOP"), Rule.AIRCRAFT_AVAILABILITY),
        (both("LATE"), Rule.AIRCRAFT_AVAILABILITY),
        ({"R1-in": {"aircraft_id": "P2"}}, Rule.ROTATION_CONSISTENCY),
        ({"R1-out": {"gate_id": "GX"}}, Rule.GATE_COMPATIBILITY),
        ({"R1-out": {"gate_id": "SHUT"}}, Rule.GATE_AVAILABILITY),
        ({"R1-out": {"arrival": 165}}, Rule.FLIGHT_DURATION),
        ({"R1-out": shifted(99)}, Rule.EARLIEST_DEPARTURE),
        ({"R2-in": shifted(451)}, Rule.MAX_DELAY),
        ({"R1-in": shifted(189)}, Rule.TURNAROUND),
        ({"R1-in": shifted(210)}, Rule.TURNAROUND),
        ({"R1-in": shifted(250)}, Rule.AIRCRAFT_OVERLAP),
        ({"R1-in": shifted(220)}, Rule.GATE_OVERLAP),
        ({"R1-out": {"cancelled": True}}, Rule.CANCELLED_RESOURCES),
        ({"R1-out": {"gate_id": None}}, Rule.COMPLETENESS),
    ],
)
def test_detects_violation(
    problem: Dataset, changes: dict[str, dict[str, Any]], rule: Rule
) -> None:
    assert rule in altered(problem, changes)


def test_detects_missing_and_duplicate_flights(problem: Dataset) -> None:
    plans = published_plan(problem).plans
    rules = RecoveryRules()
    missing = validate_solution(problem, Solution(plans=plans[1:]), rules)
    duplicate = validate_solution(problem, Solution(plans=(*plans, plans[0])), rules)
    assert {v.rule for v in missing.violations} >= {Rule.COMPLETENESS}
    assert {v.rule for v in duplicate.violations} == {Rule.COMPLETENESS}


def test_cancellation_policy(problem: Dataset) -> None:
    plans = tuple(
        p.model_copy(
            update={
                "cancelled": True,
                "departure": None,
                "arrival": None,
                "aircraft_id": None,
                "gate_id": None,
            }
        )
        for p in published_plan(problem).plans
    )
    solution = Solution(plans=plans)
    assert validate_solution(problem, solution, RecoveryRules()).valid
    report = validate_solution(problem, solution, RecoveryRules(allow_cancellation=False))
    assert {v.rule for v in report.violations} == {Rule.CANCELLATION_POLICY}
