"""Predefined, seeded disruption scenarios.

Each family is generated at three severities (``normal`` has one variant). Resource
choice depends only on the dataset and the seed, so scenarios are reproducible.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from flightops.models.domain import Dataset, Flight, TimeWindow
from flightops.models.scenario import Disruption, DisruptionType, Scenario, Severity

DEFAULT_SCENARIO_SEED = 7
SEVERITIES: tuple[Severity, ...] = ("low", "moderate", "severe")

# Documented scenario parameters: value per severity.
AIRCRAFT_OUTAGES = {"low": (1, 360), "moderate": (2, 600), "severe": (4, 900)}
"""(number of aircraft, outage minutes)."""
GATE_CLOSURES = {"low": (2, 240), "moderate": (4, 360), "severe": (6, 480)}
"""(number of gates, closure minutes)."""
INCOMING_DELAYS = {"low": (4, 45), "moderate": (7, 90), "severe": (10, 150)}
"""(number of delayed inbound legs, maximum delay minutes)."""
TURNAROUND_INCREASES = {"low": 15, "moderate": 30, "severe": 50}
"""Extra hub turnaround minutes for departures inside TURNAROUND_WINDOW."""

OUTAGE_START = 6 * 60
CLOSURE_START = 7 * 60
TURNAROUND_WINDOW = TimeWindow(start=8 * 60, end=24 * 60)
NORMAL_DELAYS = (4, 20)
"""(number of flights, maximum minutes) of routine variability in normal operations."""


class ScenarioFactory:
    def __init__(self, dataset: Dataset, seed: int) -> None:
        self._dataset = dataset
        self._seed = seed

    def _rng(self, *key: int) -> np.random.Generator:
        return np.random.default_rng([self._seed, *key])

    def _flight_delays(
        self, pool: list[Flight], count: int, limit: int, severity: Severity, prefix: str, key: int
    ) -> list[Disruption]:
        rng = self._rng(key)
        chosen = sorted(rng.choice(len(pool), size=min(count, len(pool)), replace=False).tolist())
        disruptions = []
        for index, position in enumerate(chosen, start=1):
            minutes = int(rng.integers(max(1, limit // 10), limit // 5 + 1)) * 5
            disruptions.append(
                Disruption(
                    disruption_id=f"{prefix}{index}",
                    type=DisruptionType.FLIGHT_DELAY,
                    resource_ids=(pool[position].flight_id,),
                    minutes=minutes,
                    severity=severity,
                    constraint=f"Cannot depart before scheduled time + {minutes} min",
                )
            )
        return disruptions

    def normal(self) -> list[Disruption]:
        count, limit = NORMAL_DELAYS
        return self._flight_delays(list(self._dataset.flights), count, limit, "none", "N", 1)

    def aircraft(self, severity: Severity) -> list[Disruption]:
        count, minutes = AIRCRAFT_OUTAGES[severity]
        window = TimeWindow(start=OUTAGE_START, end=OUTAGE_START + minutes)
        affected = sorted(
            {
                f.scheduled_aircraft
                for f in self._dataset.flights
                if window.overlaps(f.scheduled_departure, f.scheduled_arrival)
                and self._dataset.aircraft_by_id[f.scheduled_aircraft].initial_location
                == self._dataset.hub
            }
        )
        # One permutation for all severities keeps the affected sets nested.
        order = self._rng(2).permutation(len(affected)).tolist()
        return [
            Disruption(
                disruption_id=f"A{index}",
                type=DisruptionType.AIRCRAFT_UNAVAILABLE,
                resource_ids=(affected[position],),
                window=window,
                severity=severity,
                constraint="Aircraft cannot fly or be prepared for departure",
            )
            for index, position in enumerate(order[:count], start=1)
        ]

    def gates(self, severity: Severity) -> list[Disruption]:
        count, minutes = GATE_CLOSURES[severity]
        window = TimeWindow(start=CLOSURE_START, end=CLOSURE_START + minutes)
        ids = [g.gate_id for g in self._dataset.gates]
        order = self._rng(3).permutation(len(ids)).tolist()
        return [
            Disruption(
                disruption_id=f"G{index}",
                type=DisruptionType.GATE_CLOSURE,
                resource_ids=(ids[position],),
                window=window,
                severity=severity,
                constraint="No arrival or departure handling at the gate",
            )
            for index, position in enumerate(order[:count], start=1)
        ]

    def delays(self, severity: Severity) -> list[Disruption]:
        count, limit = INCOMING_DELAYS[severity]
        inbound = [
            f
            for f in self._dataset.flights
            if f.destination == self._dataset.hub and f.scheduled_departure < 18 * 60
        ]
        return self._flight_delays(
            inbound, count, limit, severity, "D", 40 + SEVERITIES.index(severity)
        )

    def turnaround(self, severity: Severity) -> list[Disruption]:
        minutes = TURNAROUND_INCREASES[severity]
        flights = tuple(
            f.flight_id
            for f in self._dataset.flights
            if f.origin == self._dataset.hub
            and TURNAROUND_WINDOW.start <= f.scheduled_departure < TURNAROUND_WINDOW.end
        )
        return [
            Disruption(
                disruption_id="T1",
                type=DisruptionType.TURNAROUND_INCREASE,
                resource_ids=flights,
                minutes=minutes,
                severity=severity,
                constraint=f"Hub turnaround before departure extended by {minutes} min",
            )
        ]

    def combined(self, severity: Severity) -> list[Disruption]:
        return [*self.aircraft(severity), *self.gates(severity), *self.delays(severity)]


def build_scenarios(dataset: Dataset, seed: int = DEFAULT_SCENARIO_SEED) -> tuple[Scenario, ...]:
    """Return all predefined scenarios for a dataset."""
    factory = ScenarioFactory(dataset, seed)
    families: tuple[tuple[str, str, str, Callable[[Severity], list[Disruption]]], ...] = (
        (
            "aircraft_unavailability",
            "Aircraft Unavailability",
            "Aircraft are withdrawn from service from 06:00 UTC on day 1.",
            factory.aircraft,
        ),
        (
            "gate_closure",
            "Gate Closure",
            "Hub gates are closed from 07:00 UTC on day 1.",
            factory.gates,
        ),
        (
            "incoming_delays",
            "Incoming Flight Delays",
            "Selected day-1 inbound legs leave their outstation late.",
            factory.delays,
        ),
        (
            "turnaround_increase",
            "Increased Turnaround Time",
            "Hub departures scheduled 08:00-24:00 UTC on day 1 need longer turnarounds.",
            factory.turnaround,
        ),
        (
            "combined",
            "Combined Operational Disruption",
            "Aircraft unavailability, gate closures and incoming delays occur together.",
            factory.combined,
        ),
    )
    scenarios = [
        Scenario(
            scenario_id="normal",
            family="normal",
            name="Normal Operations",
            description="Published schedule with four minor departure delays.",
            severity="none",
            disruptions=tuple(factory.normal()),
        )
    ]
    for family, name, description, build in families:
        for severity in SEVERITIES:
            scenarios.append(
                Scenario(
                    scenario_id=f"{family}_{severity}",
                    family=family,
                    name=name,
                    description=description,
                    severity=severity,
                    disruptions=tuple(build(severity)),
                )
            )
    return tuple(scenarios)
