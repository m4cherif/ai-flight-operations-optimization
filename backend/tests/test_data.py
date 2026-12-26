from __future__ import annotations

from pathlib import Path

import pytest
from flightops.config import RecoveryRules
from flightops.data.generator import generate_dataset
from flightops.data.io import DatasetError, default_dataset_dir, load_dataset, save_dataset
from flightops.models.domain import Dataset, TimeWindow, blocked_periods
from flightops.models.scenario import Disruption, DisruptionType, Scenario
from flightops.models.solution import FlightPlan, Solution
from flightops.scenarios.apply import ScenarioError, apply_scenario
from flightops.scenarios.library import build_scenarios
from flightops.validation.validator import validate_solution
from pydantic import ValidationError

from .conftest import gate, plane, round_trip, tiny


def published_plan(dataset: Dataset) -> Solution:
    return Solution(
        plans=tuple(
            FlightPlan(
                flight_id=f.flight_id,
                cancelled=False,
                departure=f.scheduled_departure,
                arrival=f.scheduled_arrival,
                aircraft_id=f.scheduled_aircraft,
                gate_id=f.scheduled_gate,
            )
            for f in dataset.flights
        )
    )


def test_generation_is_reproducible_and_seed_dependent(dataset: Dataset) -> None:
    assert generate_dataset() == dataset
    assert generate_dataset(seed=1) != dataset


def test_dataset_size_matches_specification(dataset: Dataset) -> None:
    assert 60 <= len(dataset.flights) <= 100
    assert 15 <= len(dataset.aircraft) <= 25
    assert 10 <= len(dataset.gates) <= 15
    assert len({a.aircraft_type for a in dataset.aircraft}) > 1


@pytest.mark.parametrize("seed", [1, 2, 3, 42])
def test_published_schedule_is_conflict_free(seed: int) -> None:
    dataset = generate_dataset(seed)
    report = validate_solution(dataset, published_plan(dataset), RecoveryRules())
    assert report.violations == ()


def test_csv_round_trip(dataset: Dataset, tmp_path: Path) -> None:
    save_dataset(dataset, tmp_path)
    assert load_dataset(tmp_path) == dataset


def test_committed_dataset_matches_generator(dataset: Dataset) -> None:
    assert load_dataset(default_dataset_dir()) == dataset


def test_load_reports_missing_and_malformed_files(dataset: Dataset, tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="missing"):
        load_dataset(tmp_path)
    save_dataset(dataset, tmp_path)
    flights = tmp_path / "flights.csv"
    text = flights.read_text(encoding="utf-8")
    flights.write_text(text.replace("SYN-05", "SYN-99"), encoding="utf-8")
    with pytest.raises(DatasetError, match="unknown aircraft SYN-99"):
        load_dataset(tmp_path)
    flights.write_text(text.replace("2026-03-02T03:00Z", "2026-03-02T03:00"), encoding="utf-8")
    with pytest.raises(DatasetError, match="UTC"):
        load_dataset(tmp_path)


def test_dataset_rejects_inconsistent_rotation() -> None:
    flights = round_trip("R1", 100, "P1")
    broken = flights[1].model_copy(update={"scheduled_aircraft": "P2"})
    with pytest.raises(ValidationError, match="share one scheduled aircraft"):
        tiny([plane("P1"), plane("P2")], [gate("G1")], [flights[0], broken])


def test_blocked_periods_merge_windows_and_closures() -> None:
    blocked = blocked_periods(
        (TimeWindow(start=10, end=80),), (TimeWindow(start=70, end=90),), horizon=100
    )
    assert [(b.start, b.end) for b in blocked] == [(0, 10), (70, 100)]


def test_scenarios_are_reproducible_and_complete(dataset: Dataset) -> None:
    first, second = build_scenarios(dataset), build_scenarios(dataset)
    assert first == second
    assert {s.family for s in first} == {
        "normal",
        "aircraft_unavailability",
        "gate_closure",
        "incoming_delays",
        "turnaround_increase",
        "combined",
    }
    assert build_scenarios(dataset, seed=99) != first


def test_apply_scenario_updates_flights_rotations_and_resources(dataset: Dataset) -> None:
    assert dataset.rotations  # populate the cache that a naive copy would keep
    flight = dataset.flights[0]
    window = TimeWindow(start=100, end=200)
    scenario = Scenario(
        scenario_id="t",
        family="t",
        name="t",
        description="",
        severity="low",
        disruptions=(
            Disruption(
                disruption_id="1",
                type=DisruptionType.FLIGHT_DELAY,
                resource_ids=(flight.flight_id,),
                minutes=25,
                constraint="",
            ),
            Disruption(
                disruption_id="2",
                type=DisruptionType.GATE_CLOSURE,
                resource_ids=("G01",),
                window=window,
                constraint="",
            ),
        ),
    )
    changed = apply_scenario(dataset, scenario)
    assert changed.flight_by_id[flight.flight_id].initial_delay == 25
    legs = {leg.flight_id: leg for r in changed.rotations for leg in r.legs}
    assert legs[flight.flight_id].initial_delay == 25
    assert changed.gate_by_id["G01"].closures == (window,)
    assert dataset.flights[0].initial_delay == 0


def test_apply_scenario_rejects_unknown_resource(dataset: Dataset) -> None:
    scenario = Scenario(
        scenario_id="t",
        family="t",
        name="t",
        description="",
        severity="low",
        disruptions=(
            Disruption(
                disruption_id="1",
                type=DisruptionType.GATE_CLOSURE,
                resource_ids=("G99",),
                window=TimeWindow(start=0, end=10),
                constraint="",
            ),
        ),
    )
    with pytest.raises(ScenarioError, match="G99"):
        apply_scenario(dataset, scenario)


def test_disruption_shape_is_validated() -> None:
    with pytest.raises(ValidationError, match="requires a window"):
        Disruption(
            disruption_id="1",
            type=DisruptionType.GATE_CLOSURE,
            resource_ids=("G01",),
            minutes=5,
            constraint="",
        )
