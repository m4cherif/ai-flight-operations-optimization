"""Seeded generator for the synthetic single-hub airline.

The schedule is built aircraft by aircraft. Every rotation is placed only where the
aircraft and two hub gates are free, so the undisrupted schedule is conflict-free by
construction (and is still checked by the independent validator in the tests).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import NamedTuple

import numpy as np

from flightops.models.domain import (
    Aircraft,
    Airport,
    Dataset,
    Flight,
    Gate,
    TimeWindow,
)

DEFAULT_SEED = 42
HUB = "HUB"
HORIZON_START = datetime(2026, 3, 2, tzinfo=UTC)
HORIZON_MINUTES = 48 * 60
LAST_DEPARTURE = 34 * 60
ARRIVAL_OCCUPANCY = 20
FULL_WINDOW = (TimeWindow(start=0, end=HORIZON_MINUTES),)


class TypeSpec(NamedTuple):
    capacity: int
    max_block: int
    hub_turnaround: int
    outstation_turnaround: int
    departure_occupancy: int
    fleet: int
    rotations: tuple[int, int]
    """Minimum and maximum rotations scheduled per aircraft."""


TYPES: dict[str, TypeSpec] = {
    "E195": TypeSpec(120, 170, 55, 35, 35, 4, (2, 4)),
    "A320": TypeSpec(180, 280, 60, 45, 40, 7, (2, 3)),
    "A321": TypeSpec(220, 330, 65, 50, 45, 5, (2, 3)),
    "A330": TypeSpec(300, 600, 90, 75, 60, 4, (1, 2)),
}

# Assumed block minutes from the fictional hub. Codes are real; the network is not.
DESTINATIONS: dict[str, tuple[str, int]] = {
    "BAH": ("Bahrain", 65),
    "DXB": ("Dubai", 70),
    "KWI": ("Kuwait City", 85),
    "MCT": ("Muscat", 95),
    "RUH": ("Riyadh", 90),
    "AMM": ("Amman", 165),
    "CAI": ("Cairo", 200),
    "KHI": ("Karachi", 150),
    "BOM": ("Mumbai", 210),
    "IST": ("Istanbul", 260),
    "ATH": ("Athens", 270),
    "NBO": ("Nairobi", 310),
    "FCO": ("Rome", 325),
    "LHR": ("London", 420),
    "CDG": ("Paris", 405),
    "SIN": ("Singapore", 455),
}

NETWORK: dict[str, tuple[str, ...]] = {
    "E195": ("BAH", "DXB", "KWI", "MCT", "RUH", "KHI"),
    "A320": ("DXB", "RUH", "AMM", "CAI", "KHI", "BOM"),
    "A321": ("AMM", "CAI", "BOM", "IST", "ATH", "NBO"),
    "A330": ("FCO", "LHR", "CDG", "SIN", "IST"),
}

# Aircraft that spent the night away and start with a single inbound leg.
OUTSTATION_STARTS: dict[str, int] = {"E195": 1, "A320": 1, "A321": 1, "A330": 1}

GATE_PLAN: tuple[tuple[str, tuple[str, ...], int], ...] = (
    ("regional", ("E195", "A320"), 2),
    ("narrow", ("E195", "A320", "A321"), 6),
    ("wide", ("A320", "A321", "A330"), 4),
)


class _GateBook:
    """Tracks gate occupancy while the schedule is being built."""

    def __init__(self, gates: tuple[Gate, ...]) -> None:
        self._gates = gates
        self._busy: dict[str, list[tuple[int, int]]] = {g.gate_id: [] for g in gates}

    def find(self, aircraft_type: str, start: int, end: int) -> str | None:
        candidates = [
            (len(gate.compatible_types), len(self._busy[gate.gate_id]), gate.gate_id)
            for gate in self._gates
            if aircraft_type in gate.compatible_types
            and all(end <= s or e <= start for s, e in self._busy[gate.gate_id])
        ]
        return min(candidates)[2] if candidates else None

    def reserve(self, gate_id: str, start: int, end: int) -> None:
        self._busy[gate_id].append((start, end))


def _build_gates() -> tuple[Gate, ...]:
    gates: list[Gate] = []
    for category, types, count in GATE_PLAN:
        for _ in range(count):
            gates.append(
                Gate.model_validate(
                    {
                        "gate_id": f"G{len(gates) + 1:02d}",
                        "airport": HUB,
                        "category": category,
                        "compatible_types": types,
                        "availability_windows": FULL_WINDOW,
                    }
                )
            )
    return tuple(gates)


def _round5(value: float) -> int:
    return int(-(-value // 5) * 5)


def _in_operating_day(minute: int) -> int:
    """Shift hub departures out of the 22:30-05:00 UTC quiet period."""
    clock = minute % 1440
    if clock < 300:
        return minute - clock + 300
    if clock > 1350:
        return minute - clock + 1440 + 300
    return minute


def generate_dataset(seed: int = DEFAULT_SEED) -> Dataset:
    """Build the synthetic dataset. The same seed always yields identical data."""
    rng = np.random.default_rng(seed)
    gates = _build_gates()
    book = _GateBook(gates)
    aircraft: list[Aircraft] = []
    flights: list[Flight] = []

    def compatible_types(duration: int) -> tuple[str, ...]:
        return tuple(name for name, spec in TYPES.items() if spec.max_block >= duration)

    def add_rotation(plane: Aircraft, outstation: str, earliest: int, round_trip: bool) -> int:
        """Append a rotation at the first slot with free gates; return its arrival."""
        spec = TYPES[plane.aircraft_type]
        block = DESTINATIONS[outstation][1]
        slack = int(rng.integers(0, 4)) * 5
        load = rng.uniform(0.62, 0.97, size=2)
        priority = int(rng.choice([1, 2, 3], p=[0.6, 0.3, 0.1]))
        departure = _round5(earliest)
        while True:
            if round_trip:
                departure = _in_operating_day(departure)
            inbound = (
                departure + block + spec.outstation_turnaround + slack if round_trip else departure
            )
            arrival = inbound + block
            out_gate = (
                book.find(plane.aircraft_type, departure - spec.departure_occupancy, departure)
                if round_trip
                else None
            )
            in_gate = book.find(plane.aircraft_type, arrival, arrival + ARRIVAL_OCCUPANCY)
            if in_gate and (out_gate or not round_trip):
                break
            departure += 5

        number = len({f.rotation_id for f in flights}) + 1
        common = {
            "rotation_id": f"R{number:03d}",
            "duration": block,
            "scheduled_aircraft": plane.aircraft_id,
            "compatible_types": compatible_types(block),
            "priority": priority,
        }
        if round_trip and out_gate:
            book.reserve(out_gate, departure - spec.departure_occupancy, departure)
            flights.append(
                Flight.model_validate(
                    common
                    | {
                        "flight_id": f"F{number:03d}A",
                        "flight_number": f"SYN{100 + 2 * number}",
                        "leg_index": 0,
                        "origin": HUB,
                        "destination": outstation,
                        "scheduled_departure": departure,
                        "scheduled_arrival": departure + block,
                        "scheduled_gate": out_gate,
                        "demand": int(spec.capacity * load[0]),
                        "min_turnaround": spec.hub_turnaround,
                        "gate_occupancy": spec.departure_occupancy,
                    }
                )
            )
        book.reserve(in_gate, arrival, arrival + ARRIVAL_OCCUPANCY)
        flights.append(
            Flight.model_validate(
                common
                | {
                    "flight_id": f"F{number:03d}{'B' if round_trip else 'A'}",
                    "flight_number": f"SYN{101 + 2 * number}",
                    "leg_index": 1 if round_trip else 0,
                    "origin": outstation,
                    "destination": HUB,
                    "scheduled_departure": inbound,
                    "scheduled_arrival": arrival,
                    "scheduled_gate": in_gate,
                    "demand": int(spec.capacity * load[1]),
                    "min_turnaround": spec.outstation_turnaround,
                    "gate_occupancy": ARRIVAL_OCCUPANCY,
                }
            )
        )
        return arrival

    index = 0
    for type_name, spec in TYPES.items():
        for position in range(spec.fleet):
            index += 1
            network = NETWORK[type_name]
            away = position < OUTSTATION_STARTS[type_name]
            start = str(rng.choice(network)) if away else HUB
            plane = Aircraft(
                aircraft_id=f"SYN-{index:02d}",
                aircraft_type=type_name,
                capacity=spec.capacity,
                max_block_minutes=spec.max_block,
                initial_location=start,
                availability_windows=FULL_WINDOW,
            )
            aircraft.append(plane)
            # Departures start in a morning bank so that gates and aircraft are contended.
            ready = 330 + int(rng.integers(0, 40)) * 5
            if away:
                arrival = add_rotation(plane, start, 180 + int(rng.integers(0, 24)) * 5, False)
                ready = arrival + spec.hub_turnaround + int(rng.integers(0, 5)) * 5
            low, high = spec.rotations
            for _ in range(int(rng.integers(low, high + 1))):
                if ready > LAST_DEPARTURE:
                    break
                arrival = add_rotation(plane, str(rng.choice(network)), ready, True)
                ready = arrival + spec.hub_turnaround + int(rng.integers(0, 9)) * 5

    # Two aircraft carry planned maintenance after their last scheduled arrival.
    for position in sorted(rng.choice(len(aircraft), size=2, replace=False).tolist()):
        plane = aircraft[position]
        last = max(
            f.scheduled_arrival for f in flights if f.scheduled_aircraft == plane.aircraft_id
        )
        begin = last + 60
        aircraft[position] = plane.model_copy(
            update={
                "unavailable_periods": (
                    TimeWindow(start=begin, end=min(begin + 480, HORIZON_MINUTES)),
                )
            }
        )

    used = {f.origin for f in flights} | {f.destination for f in flights}
    airports = [Airport(airport_id=HUB, name="Central Hub (fictional)", is_hub=True)]
    airports += [
        Airport(airport_id=code, name=name)
        for code, (name, _) in DESTINATIONS.items()
        if code in used
    ]
    return Dataset(
        name="synthetic-hub",
        synthetic=True,
        seed=seed,
        horizon_start=HORIZON_START,
        horizon_minutes=HORIZON_MINUTES,
        hub=HUB,
        airports=tuple(airports),
        aircraft=tuple(aircraft),
        gates=gates,
        flights=tuple(sorted(flights, key=lambda f: (f.scheduled_departure, f.flight_id))),
    )
