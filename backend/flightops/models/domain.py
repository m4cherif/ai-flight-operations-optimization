"""Operational domain model.

All times are integer minutes relative to ``Dataset.horizon_start`` (UTC).
Models are immutable; scenarios are applied by building modified copies.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Minutes = Annotated[int, Field(ge=0)]
GateCategory = Literal["regional", "narrow", "wide"]


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TimeWindow(FrozenModel):
    """Half-open interval ``[start, end)``."""

    start: Minutes
    end: Minutes

    @model_validator(mode="after")
    def _ordered(self) -> TimeWindow:
        if self.end <= self.start:
            raise ValueError(f"window end ({self.end}) must be after start ({self.start})")
        return self

    def overlaps(self, start: int, end: int) -> bool:
        return start < self.end and self.start < end


class Airport(FrozenModel):
    airport_id: str
    name: str
    is_hub: bool = False


class Aircraft(FrozenModel):
    aircraft_id: str
    aircraft_type: str
    capacity: int = Field(gt=0)
    max_block_minutes: int = Field(gt=0, description="Longest flight this type may operate")
    initial_location: str
    availability_windows: tuple[TimeWindow, ...]
    unavailable_periods: tuple[TimeWindow, ...] = ()


class Gate(FrozenModel):
    gate_id: str
    airport: str
    category: GateCategory
    compatible_types: tuple[str, ...] = Field(min_length=1)
    availability_windows: tuple[TimeWindow, ...]
    closures: tuple[TimeWindow, ...] = ()


class Flight(FrozenModel):
    flight_id: str
    flight_number: str
    rotation_id: str
    leg_index: int = Field(ge=0, le=1, description="Position of the leg inside its rotation")
    origin: str
    destination: str
    scheduled_departure: Minutes
    scheduled_arrival: Minutes
    duration: int = Field(gt=0)
    scheduled_aircraft: str
    scheduled_gate: str = Field(description="Hub gate used by this leg")
    compatible_types: tuple[str, ...] = Field(min_length=1)
    demand: int = Field(ge=0)
    priority: int = Field(ge=1, le=3, description="1 = standard, 3 = highest")
    initial_delay: Minutes = 0
    min_turnaround: int = Field(ge=0, description="Ground time required before departure")
    gate_occupancy: int = Field(gt=0, description="Hub gate time consumed by this leg")

    @model_validator(mode="after")
    def _consistent_times(self) -> Flight:
        if self.scheduled_arrival - self.scheduled_departure != self.duration:
            raise ValueError(f"{self.flight_id}: arrival - departure must equal duration")
        if self.origin == self.destination:
            raise ValueError(f"{self.flight_id}: origin equals destination")
        return self


class Rotation(FrozenModel):
    """One or two consecutive legs operated by a single aircraft, ending at the hub."""

    rotation_id: str
    legs: tuple[Flight, ...]

    @property
    def first(self) -> Flight:
        return self.legs[0]

    @property
    def last(self) -> Flight:
        return self.legs[-1]

    @property
    def scheduled_aircraft(self) -> str:
        return self.first.scheduled_aircraft

    @property
    def origin(self) -> str:
        return self.first.origin


def _require_unique(kind: str, ids: list[str]) -> None:
    duplicates = [key for key, count in Counter(ids).items() if count > 1]
    if duplicates:
        raise ValueError(f"duplicate {kind} ids: {', '.join(sorted(duplicates))}")


class Dataset(FrozenModel):
    """A complete planning problem before (or after) a scenario is applied."""

    name: str
    synthetic: bool
    seed: int | None = None
    horizon_start: datetime
    horizon_minutes: int = Field(gt=0, le=4320)
    hub: str
    airports: tuple[Airport, ...]
    aircraft: tuple[Aircraft, ...]
    gates: tuple[Gate, ...]
    flights: tuple[Flight, ...]

    @model_validator(mode="after")
    def _referential_integrity(self) -> Dataset:
        if self.horizon_start.utcoffset() != timedelta(0):
            raise ValueError("horizon_start must be timezone-aware UTC")
        _require_unique("airport", [a.airport_id for a in self.airports])
        _require_unique("aircraft", [a.aircraft_id for a in self.aircraft])
        _require_unique("gate", [g.gate_id for g in self.gates])
        _require_unique("flight", [f.flight_id for f in self.flights])
        airports = {a.airport_id for a in self.airports}
        aircraft = {a.aircraft_id for a in self.aircraft}
        gates = {g.gate_id for g in self.gates}
        if self.hub not in airports:
            raise ValueError(f"unknown hub {self.hub}")
        for plane in self.aircraft:
            if plane.initial_location not in airports:
                raise ValueError(f"{plane.aircraft_id}: unknown location {plane.initial_location}")
        for gate in self.gates:
            if gate.airport != self.hub:
                raise ValueError(f"{gate.gate_id}: only hub gates are modelled")
        for flight in self.flights:
            if not {flight.origin, flight.destination} <= airports:
                raise ValueError(f"{flight.flight_id}: unknown airport")
            if flight.scheduled_aircraft not in aircraft:
                raise ValueError(
                    f"{flight.flight_id}: unknown aircraft {flight.scheduled_aircraft}"
                )
            if flight.scheduled_gate not in gates:
                raise ValueError(f"{flight.flight_id}: unknown gate {flight.scheduled_gate}")
        self._check_rotations()
        return self

    def _check_rotations(self) -> None:
        for rotation in self.rotations:
            rid, legs = rotation.rotation_id, rotation.legs
            if [leg.leg_index for leg in legs] != list(range(len(legs))):
                raise ValueError(f"rotation {rid}: leg indices must be 0..n-1")
            if rotation.last.destination != self.hub:
                raise ValueError(f"rotation {rid}: must end at the hub")
            if len(legs) == 2 and (
                legs[0].origin != self.hub or legs[0].destination != legs[1].origin
            ):
                raise ValueError(f"rotation {rid}: legs are not a hub round trip")
            if len({leg.scheduled_aircraft for leg in legs}) != 1:
                raise ValueError(f"rotation {rid}: legs must share one scheduled aircraft")
        # Arrival and departure handling of one aircraft may use different gates, so the
        # hub turnaround must be long enough to contain both without overlap.
        arrival_occupancy = max(
            (f.gate_occupancy for f in self.flights if f.destination == self.hub), default=0
        )
        for flight in self.flights:
            if (
                flight.origin == self.hub
                and flight.min_turnaround < flight.gate_occupancy + arrival_occupancy
            ):
                raise ValueError(
                    f"{flight.flight_id}: hub turnaround must cover arrival and departure handling"
                )

    @cached_property
    def rotations(self) -> tuple[Rotation, ...]:
        """Rotations ordered by scheduled departure, then id."""
        groups: dict[str, list[Flight]] = {}
        for flight in self.flights:
            groups.setdefault(flight.rotation_id, []).append(flight)
        rotations = [
            Rotation(rotation_id=rid, legs=tuple(sorted(legs, key=lambda f: f.leg_index)))
            for rid, legs in groups.items()
        ]
        return tuple(sorted(rotations, key=lambda r: (r.first.scheduled_departure, r.rotation_id)))

    @cached_property
    def aircraft_by_id(self) -> dict[str, Aircraft]:
        return {a.aircraft_id: a for a in self.aircraft}

    @cached_property
    def gate_by_id(self) -> dict[str, Gate]:
        return {g.gate_id: g for g in self.gates}

    @cached_property
    def flight_by_id(self) -> dict[str, Flight]:
        return {f.flight_id: f for f in self.flights}

    def to_utc(self, minute: int) -> datetime:
        return self.horizon_start + timedelta(minutes=minute)


def blocked_periods(
    windows: tuple[TimeWindow, ...], closures: tuple[TimeWindow, ...], horizon: int
) -> list[TimeWindow]:
    """Merge explicit closures with the complement of the availability windows."""
    raw = [(c.start, min(c.end, horizon)) for c in closures if c.start < horizon]
    cursor = 0
    for window in sorted(windows, key=lambda w: w.start):
        if window.start > cursor:
            raw.append((cursor, window.start))
        cursor = max(cursor, window.end)
    if cursor < horizon:
        raw.append((cursor, horizon))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(raw):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return [TimeWindow(start=s, end=e) for s, e in merged]


def rotation_can_use(rotation: Rotation, aircraft: Aircraft) -> bool:
    """Static compatibility: type, range and seat capacity for every leg."""
    return all(
        aircraft.aircraft_type in leg.compatible_types
        and leg.duration <= aircraft.max_block_minutes
        and leg.demand <= aircraft.capacity
        for leg in rotation.legs
    )
