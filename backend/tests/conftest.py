from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from flightops.config import OptimizationConfig, RecoveryRules, SolverConfig
from flightops.data.generator import generate_dataset
from flightops.models.domain import Aircraft, Airport, Dataset, Flight, Gate, TimeWindow
from flightops.models.scenario import Scenario
from flightops.scenarios.library import build_scenarios

DAY = 1440


def plane(aircraft_id: str, **changes: Any) -> Aircraft:
    base: dict[str, Any] = {
        "aircraft_id": aircraft_id,
        "aircraft_type": "N",
        "capacity": 100,
        "max_block_minutes": 300,
        "initial_location": "HUB",
        "availability_windows": (TimeWindow(start=0, end=DAY),),
    }
    return Aircraft(**(base | changes))


def gate(gate_id: str, **changes: Any) -> Gate:
    base: dict[str, Any] = {
        "gate_id": gate_id,
        "airport": "HUB",
        "category": "narrow",
        "compatible_types": ("N",),
        "availability_windows": (TimeWindow(start=0, end=DAY),),
    }
    return Gate(**(base | changes))


def round_trip(
    rotation_id: str, departure: int, aircraft_id: str, gate_id: str = "G1", **changes: Any
) -> list[Flight]:
    """Two 60-minute legs with a 30-minute outstation stop: 150 minutes in total."""
    base: dict[str, Any] = {
        "rotation_id": rotation_id,
        "duration": 60,
        "scheduled_aircraft": aircraft_id,
        "scheduled_gate": gate_id,
        "compatible_types": ("N",),
        "demand": 50,
        "priority": 1,
    }
    outbound = {
        "flight_id": f"{rotation_id}-out",
        "flight_number": f"SYN{rotation_id}1",
        "leg_index": 0,
        "origin": "HUB",
        "destination": "AAA",
        "scheduled_departure": departure,
        "scheduled_arrival": departure + 60,
        "min_turnaround": 40,
        "gate_occupancy": 30,
    }
    inbound = {
        "flight_id": f"{rotation_id}-in",
        "flight_number": f"SYN{rotation_id}2",
        "leg_index": 1,
        "origin": "AAA",
        "destination": "HUB",
        "scheduled_departure": departure + 90,
        "scheduled_arrival": departure + 150,
        "min_turnaround": 30,
        "gate_occupancy": 10,
    }
    return [Flight(**(base | leg | changes)) for leg in (outbound, inbound)]


def tiny(aircraft: list[Aircraft], gates: list[Gate], flights: list[Flight]) -> Dataset:
    return Dataset(
        name="tiny",
        synthetic=True,
        horizon_start=datetime(2026, 1, 1, tzinfo=UTC),
        horizon_minutes=DAY,
        hub="HUB",
        airports=(
            Airport(airport_id="HUB", name="Hub", is_hub=True),
            Airport(airport_id="AAA", name="Outstation"),
        ),
        aircraft=tuple(aircraft),
        gates=tuple(gates),
        flights=tuple(flights),
    )


def fast_config(**rules: Any) -> OptimizationConfig:
    return OptimizationConfig(
        rules=RecoveryRules(**rules), solver=SolverConfig(time_limit_seconds=10, num_workers=4)
    )


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return generate_dataset()


@pytest.fixture(scope="session")
def scenarios(dataset: Dataset) -> dict[str, Scenario]:
    return {s.scenario_id: s for s in build_scenarios(dataset)}
