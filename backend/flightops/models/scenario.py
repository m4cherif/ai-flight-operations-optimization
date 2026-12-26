"""Disruption and scenario definitions."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from flightops.models.domain import FrozenModel, TimeWindow

Severity = Literal["none", "low", "moderate", "severe"]


class DisruptionType(StrEnum):
    AIRCRAFT_UNAVAILABLE = "aircraft_unavailable"
    GATE_CLOSURE = "gate_closure"
    FLIGHT_DELAY = "flight_delay"
    TURNAROUND_INCREASE = "turnaround_increase"


WINDOWED = {DisruptionType.AIRCRAFT_UNAVAILABLE, DisruptionType.GATE_CLOSURE}


class Disruption(FrozenModel):
    """One operational event.

    ``resource_ids`` holds an aircraft id, a gate id or flight ids depending on the type.
    Windowed types use ``window``; the others use ``minutes``.
    """

    disruption_id: str
    type: DisruptionType
    resource_ids: tuple[str, ...] = Field(min_length=1)
    window: TimeWindow | None = None
    minutes: int | None = Field(default=None, gt=0, le=720)
    severity: Severity = "moderate"
    constraint: str = Field(description="Operational constraint imposed by the event")

    @model_validator(mode="after")
    def _shape(self) -> Disruption:
        if self.type in WINDOWED:
            if self.window is None or self.minutes is not None:
                raise ValueError(f"{self.type} requires a window and no minutes")
        elif self.minutes is None or self.window is not None:
            raise ValueError(f"{self.type} requires minutes and no window")
        return self


class Scenario(FrozenModel):
    scenario_id: str
    family: str
    name: str
    description: str
    severity: Severity
    disruptions: tuple[Disruption, ...] = ()
