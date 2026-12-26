"""Apply a scenario to a dataset, producing the disrupted planning problem."""

from __future__ import annotations

from flightops.models.domain import Dataset, TimeWindow
from flightops.models.scenario import Disruption, DisruptionType, Scenario


class ScenarioError(ValueError):
    """Raised when a scenario refers to unknown resources."""


def _check_resources(dataset: Dataset, disruption: Disruption) -> None:
    known: dict[str, object]
    match disruption.type:
        case DisruptionType.AIRCRAFT_UNAVAILABLE:
            known = dict(dataset.aircraft_by_id)
        case DisruptionType.GATE_CLOSURE:
            known = dict(dataset.gate_by_id)
        case _:
            known = dict(dataset.flight_by_id)
    unknown = [r for r in disruption.resource_ids if r not in known]
    if unknown:
        raise ScenarioError(
            f"{disruption.disruption_id} ({disruption.type}): unknown {', '.join(unknown)}"
        )


def apply_scenario(dataset: Dataset, scenario: Scenario) -> Dataset:
    """Return a new dataset with every disruption applied. The input is not modified."""
    aircraft_periods: dict[str, list[TimeWindow]] = {}
    gate_periods: dict[str, list[TimeWindow]] = {}
    delay: dict[str, int] = {}
    turnaround: dict[str, int] = {}
    for disruption in scenario.disruptions:
        _check_resources(dataset, disruption)
        for resource in disruption.resource_ids:
            match disruption.type:
                case DisruptionType.AIRCRAFT_UNAVAILABLE:
                    assert disruption.window is not None
                    aircraft_periods.setdefault(resource, []).append(disruption.window)
                case DisruptionType.GATE_CLOSURE:
                    assert disruption.window is not None
                    gate_periods.setdefault(resource, []).append(disruption.window)
                case DisruptionType.FLIGHT_DELAY:
                    delay[resource] = delay.get(resource, 0) + (disruption.minutes or 0)
                case DisruptionType.TURNAROUND_INCREASE:
                    turnaround[resource] = turnaround.get(resource, 0) + (disruption.minutes or 0)

    # Rebuild through the constructor: ``model_copy`` would keep cached derived data
    # (``rotations``) from the undisrupted dataset and would skip validation.
    return Dataset(
        **{
            **{name: getattr(dataset, name) for name in Dataset.model_fields},
            "aircraft": tuple(
                a.model_copy(
                    update={
                        "unavailable_periods": (
                            *a.unavailable_periods,
                            *aircraft_periods.get(a.aircraft_id, []),
                        )
                    }
                )
                for a in dataset.aircraft
            ),
            "gates": tuple(
                g.model_copy(update={"closures": (*g.closures, *gate_periods.get(g.gate_id, []))})
                for g in dataset.gates
            ),
            "flights": tuple(
                f.model_copy(
                    update={
                        "initial_delay": f.initial_delay + delay.get(f.flight_id, 0),
                        "min_turnaround": f.min_turnaround + turnaround.get(f.flight_id, 0),
                    }
                )
                for f in dataset.flights
            ),
        }
    )
