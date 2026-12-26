"""User-defined disruptions, optionally added on top of a predefined scenario."""

from __future__ import annotations

from pydantic import Field

from flightops.models.domain import Dataset, FrozenModel, TimeWindow
from flightops.models.scenario import Disruption, DisruptionType, Scenario
from flightops.scenarios.apply import ScenarioError


class ResourceOutage(FrozenModel):
    resource_id: str
    window: TimeWindow


class FlightDelay(FrozenModel):
    flight_id: str
    minutes: int = Field(gt=0, le=720)


class TurnaroundIncrease(FrozenModel):
    """Applies to hub departures scheduled inside the window."""

    minutes: int = Field(gt=0, le=240)
    window: TimeWindow


class CustomDisruptions(FrozenModel):
    aircraft_unavailability: tuple[ResourceOutage, ...] = Field(default=(), max_length=20)
    gate_closures: tuple[ResourceOutage, ...] = Field(default=(), max_length=20)
    flight_delays: tuple[FlightDelay, ...] = Field(default=(), max_length=50)
    turnaround_increase: TurnaroundIncrease | None = None

    @property
    def is_empty(self) -> bool:
        return not (
            self.aircraft_unavailability
            or self.gate_closures
            or self.flight_delays
            or self.turnaround_increase
        )


def customize(dataset: Dataset, base: Scenario | None, custom: CustomDisruptions) -> Scenario:
    """Combine a base scenario with custom disruptions."""
    if custom.is_empty:
        if base is None:
            raise ScenarioError("provide a scenario_id, at least one custom disruption, or both")
        return base
    added: list[Disruption] = []

    def add(
        kind: DisruptionType,
        resources: tuple[str, ...],
        constraint: str,
        window: TimeWindow | None = None,
        minutes: int | None = None,
    ) -> None:
        added.append(
            Disruption(
                disruption_id=f"C{len(added) + 1}",
                type=kind,
                resource_ids=resources,
                window=window,
                minutes=minutes,
                constraint=constraint,
            )
        )

    for outage in custom.aircraft_unavailability:
        add(
            DisruptionType.AIRCRAFT_UNAVAILABLE,
            (outage.resource_id,),
            "Aircraft cannot fly or be prepared for departure",
            window=outage.window,
        )
    for outage in custom.gate_closures:
        add(
            DisruptionType.GATE_CLOSURE,
            (outage.resource_id,),
            "No arrival or departure handling at the gate",
            window=outage.window,
        )
    for delay in custom.flight_delays:
        add(
            DisruptionType.FLIGHT_DELAY,
            (delay.flight_id,),
            f"Cannot depart before scheduled time + {delay.minutes} min",
            minutes=delay.minutes,
        )
    if custom.turnaround_increase:
        increase = custom.turnaround_increase
        flights = tuple(
            f.flight_id
            for f in dataset.flights
            if f.origin == dataset.hub
            and increase.window.start <= f.scheduled_departure < increase.window.end
        )
        if not flights:
            raise ScenarioError("no hub departures are scheduled in the turnaround window")
        add(
            DisruptionType.TURNAROUND_INCREASE,
            flights,
            f"Hub turnaround before departure extended by {increase.minutes} min",
            minutes=increase.minutes,
        )
    return Scenario(
        scenario_id="custom",
        family="custom",
        name=f"{base.name} (customized)" if base else "Custom Scenario",
        description=(
            f"{len(added)} user-defined disruption(s)"
            + (f" added to {base.scenario_id}." if base else ".")
        ),
        severity=base.severity if base else "moderate",
        disruptions=(*(base.disruptions if base else ()), *added),
    )
