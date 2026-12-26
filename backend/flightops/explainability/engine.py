"""Deterministic explanations derived from the finished schedule.

``observed`` items restate facts readable from the input or the schedule (for example a
closure overlapping the planned gate time). ``inferred`` items are consistent with the
schedule but not proven, and are worded that way. No language model is involved.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from flightops.config import OptimizationConfig
from flightops.evaluation.metrics import MetricComparison
from flightops.models.domain import (
    Dataset,
    Flight,
    FrozenModel,
    Rotation,
    blocked_periods,
    rotation_can_use,
)
from flightops.models.scenario import DisruptionType, Scenario
from flightops.models.solution import FlightPlan, Solution, SolverStats, SolveStatus

Category = Literal[
    "solver", "disruption", "delay", "aircraft", "gate", "cancellation", "improvement", "tradeoff"
]
Evidence = Literal["observed", "inferred"]


class Reason(FrozenModel):
    code: str
    evidence: Evidence
    text: str


class Recommendation(FrozenModel):
    """Structured finding intended for both the dashboard and downstream software."""

    category: Category
    title: str
    detail: str
    reasons: tuple[Reason, ...] = ()
    flight_ids: tuple[str, ...] = ()
    aircraft_ids: tuple[str, ...] = ()
    gate_ids: tuple[str, ...] = ()
    disruption_ids: tuple[str, ...] = ()
    values: dict[str, float] = Field(default_factory=dict)


def _observed(code: str, text: str) -> Reason:
    return Reason(code=code, evidence="observed", text=text)


def _inferred(code: str, text: str) -> Reason:
    return Reason(code=code, evidence="inferred", text=text)


def _number(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


class ExplanationEngine:
    def __init__(
        self,
        dataset: Dataset,
        scenario: Scenario,
        config: OptimizationConfig,
        solution: Solution,
        stats: SolverStats,
        comparison: tuple[MetricComparison, ...],
    ) -> None:
        self._data = dataset
        self._scenario = scenario
        self._config = config
        self._plans = solution.by_flight
        self._stats = stats
        self._comparison = comparison
        self._horizon = dataset.horizon_minutes
        self._rotations = {r.rotation_id: r for r in dataset.rotations}

    def build(self) -> tuple[Recommendation, ...]:
        items = [self._solver(), *self._disruptions()]
        for rotation in self._data.rotations:
            plan = self._plans[rotation.first.flight_id]
            if plan.cancelled:
                items.append(self._cancellation(rotation))
            elif plan.aircraft_id != rotation.scheduled_aircraft:
                items.append(self._aircraft_change(rotation, plan))
        for flight in self._data.flights:
            plan = self._plans[flight.flight_id]
            if plan.departure is None:
                continue
            if plan.departure > flight.scheduled_departure:
                items.append(self._delay(flight, plan))
            if plan.gate_id != flight.scheduled_gate:
                items.append(self._gate_change(flight, plan))
        items.extend(self._performance())
        return tuple(items)

    # --- shared schedule queries -------------------------------------------------

    def _clock(self, minute: int) -> str:
        return self._data.to_utc(minute).strftime("%d %b %H:%M UTC")

    def _gate_span(self, flight: Flight, departure: int) -> tuple[int, int]:
        if flight.origin == self._data.hub:
            return departure - flight.gate_occupancy, departure
        arrival = departure + flight.duration
        return arrival, arrival + flight.gate_occupancy

    def _gate_users(self, gate_id: str, excluding: str) -> list[tuple[int, int, Flight]]:
        return [
            (*self._gate_span(f, plan.departure), f)
            for f in self._data.flights
            if f.flight_id != excluding
            and (plan := self._plans[f.flight_id]).gate_id == gate_id
            and plan.departure is not None
        ]

    def _blocks(self, aircraft_id: str, excluding: str) -> list[tuple[int, int, Rotation]]:
        """Rotation blocks (preparation to final arrival) flown by an aircraft."""
        blocks = []
        for rotation in self._data.rotations:
            first = self._plans[rotation.first.flight_id]
            last = self._plans[rotation.last.flight_id]
            if (
                rotation.rotation_id != excluding
                and first.aircraft_id == aircraft_id
                and first.departure is not None
                and last.arrival is not None
            ):
                blocks.append(
                    (first.departure - rotation.first.min_turnaround, last.arrival, rotation)
                )
        return blocks

    def _outages(self, aircraft_id: str) -> list[tuple[int, int]]:
        plane = self._data.aircraft_by_id[aircraft_id]
        periods = blocked_periods(
            plane.availability_windows, plane.unavailable_periods, self._horizon
        )
        return [(p.start, p.end) for p in periods]

    def _closures(self, gate_id: str) -> list[tuple[int, int]]:
        gate = self._data.gate_by_id[gate_id]
        periods = blocked_periods(gate.availability_windows, gate.closures, self._horizon)
        return [(p.start, p.end) for p in periods]

    def _disruptions_for(self, *resources: str) -> tuple[str, ...]:
        return tuple(
            d.disruption_id
            for d in self._scenario.disruptions
            if set(d.resource_ids) & set(resources)
        )

    # --- individual findings -----------------------------------------------------

    def _solver(self) -> Recommendation:
        stats = self._stats
        gap = f"{100 * (stats.optimality_gap or 0):.2f}%"
        if stats.status is SolveStatus.OPTIMAL:
            title = "Schedule is proven optimal for this model"
            detail = (
                f"CP-SAT proved optimality in {stats.wall_time_seconds:.2f} s. The proof covers "
                "the modelled constraints and weights only."
            )
        else:
            title = "Schedule is feasible, not proven optimal"
            detail = (
                f"CP-SAT stopped after {stats.wall_time_seconds:.2f} s with a remaining gap of "
                f"{gap}. A cheaper schedule may exist."
            )
        return Recommendation(category="solver", title=title, detail=detail)

    def _disruptions(self) -> list[Recommendation]:
        items = []
        for disruption in self._scenario.disruptions:
            ids = disruption.resource_ids
            affected = self.affected_flights(disruption.disruption_id)
            window = disruption.window
            match disruption.type:
                case DisruptionType.AIRCRAFT_UNAVAILABLE:
                    title = f"Aircraft {ids[0]} unavailable"
                case DisruptionType.GATE_CLOSURE:
                    title = f"Gate {ids[0]} closed"
                case DisruptionType.FLIGHT_DELAY:
                    number = self._data.flight_by_id[ids[0]].flight_number
                    title = f"{number} delayed by {disruption.minutes} min"
                case _:
                    title = f"Turnaround +{disruption.minutes} min on {len(ids)} departures"
            when = (
                f" from {self._clock(window.start)} to {self._clock(window.end)}" if window else ""
            )
            items.append(
                Recommendation(
                    category="disruption",
                    title=title,
                    detail=(
                        f"{disruption.constraint}{when}. "
                        f"{len(affected)} scheduled flight(s) directly affected."
                    ),
                    flight_ids=affected,
                    aircraft_ids=ids
                    if disruption.type is DisruptionType.AIRCRAFT_UNAVAILABLE
                    else (),
                    gate_ids=ids if disruption.type is DisruptionType.GATE_CLOSURE else (),
                    disruption_ids=(disruption.disruption_id,),
                )
            )
        return items

    def affected_flights(self, disruption_id: str) -> tuple[str, ...]:
        """Flights whose published plan directly conflicts with the disruption."""
        disruption = next(d for d in self._scenario.disruptions if d.disruption_id == disruption_id)
        if disruption.window is None:
            return disruption.resource_ids
        window, resource = disruption.window, disruption.resource_ids[0]
        affected: list[str] = []
        if disruption.type is DisruptionType.GATE_CLOSURE:
            affected = [
                f.flight_id
                for f in self._data.flights
                if f.scheduled_gate == resource
                and window.overlaps(*self._gate_span(f, f.scheduled_departure))
            ]
        else:
            for rotation in self._data.rotations:
                start = rotation.first.scheduled_departure - rotation.first.min_turnaround
                if rotation.scheduled_aircraft == resource and window.overlaps(
                    start, rotation.last.scheduled_arrival
                ):
                    affected.extend(f.flight_id for f in rotation.legs)
        return tuple(affected)

    def _delay(self, flight: Flight, plan: FlightPlan) -> Recommendation:
        assert plan.departure is not None
        assert plan.aircraft_id is not None
        assert plan.gate_id is not None
        minutes = plan.departure - flight.scheduled_departure
        ready = plan.departure - flight.min_turnaround
        reasons: list[Reason] = []
        if flight.initial_delay:
            known = f"The scenario prevents departure for {flight.initial_delay} min."
            reasons.append(_observed("initial_delay", known))
        if flight.leg_index == 1:
            outbound = self._rotations[flight.rotation_id].first
            if self._plans[outbound.flight_id].arrival == ready:
                reasons.append(
                    _observed(
                        "outbound_leg",
                        f"Departure is exactly the arrival of {outbound.flight_id} plus the "
                        f"{flight.min_turnaround} min turnaround.",
                    )
                )
        else:
            reasons.extend(
                _observed(
                    "previous_rotation",
                    f"{plan.aircraft_id} arrives from {rotation.last.flight_id} exactly "
                    f"{flight.min_turnaround} min earlier, the minimum turnaround.",
                )
                for _, end, rotation in self._blocks(plan.aircraft_id, flight.rotation_id)
                if end == ready
            )
            reasons.extend(
                _observed(
                    "aircraft_release",
                    f"{plan.aircraft_id} returns to service at {self._clock(end)} and needs "
                    f"{flight.min_turnaround} min of preparation.",
                )
                for _, end in self._outages(plan.aircraft_id)
                if end == ready
            )
        gate_start, _ = self._gate_span(flight, plan.departure)
        reasons.extend(
            _observed("gate_occupied", f"{plan.gate_id} is released by {other.flight_id} then.")
            for _, end, other in self._gate_users(plan.gate_id, flight.flight_id)
            if end == gate_start
        )
        reasons.extend(
            _observed("gate_reopening", f"{plan.gate_id} reopens at that time.")
            for _, end in self._closures(plan.gate_id)
            if end == gate_start
        )
        if flight.initial_delay < minutes and not [r for r in reasons if r.code != "initial_delay"]:
            reasons.append(
                _inferred(
                    "schedule_tradeoff",
                    "No single constraint is tight at this departure time; the delay is "
                    "consistent with a trade-off elsewhere in the schedule.",
                )
            )
        return Recommendation(
            category="delay",
            title=f"{flight.flight_number} departs {minutes} min late",
            detail=(
                f"{flight.origin}-{flight.destination} moves from "
                f"{self._clock(flight.scheduled_departure)} to {self._clock(plan.departure)}."
            ),
            reasons=tuple(reasons),
            flight_ids=(flight.flight_id,),
            aircraft_ids=(plan.aircraft_id,),
            gate_ids=(plan.gate_id,),
            disruption_ids=self._disruptions_for(flight.flight_id, plan.aircraft_id, plan.gate_id),
            values={"delay_minutes": minutes, "passengers": flight.demand},
        )

    def _aircraft_change(self, rotation: Rotation, plan: FlightPlan) -> Recommendation:
        planned = rotation.scheduled_aircraft
        assert plan.departure is not None
        assert plan.aircraft_id is not None
        last_arrival = self._plans[rotation.last.flight_id].arrival
        assert last_arrival is not None
        turnaround = rotation.first.min_turnaround
        scheduled = (
            rotation.first.scheduled_departure - turnaround,
            rotation.last.scheduled_arrival,
        )
        actual = (plan.departure - turnaround, last_arrival)
        reasons = [
            _observed(
                "planned_aircraft_unavailable",
                f"{planned} is unavailable from {self._clock(start)} to {self._clock(end)}, "
                "which overlaps the published rotation.",
            )
            for start, end in self._outages(planned)
            if start < scheduled[1] and scheduled[0] < end
        ]
        reasons += [
            _observed(
                "planned_aircraft_busy",
                f"{planned} operates {other.rotation_id} during this rotation in the "
                "recovered schedule.",
            )
            for start, end, other in self._blocks(planned, rotation.rotation_id)
            if start < actual[1] and actual[0] < end
        ]
        if not reasons:
            reasons.append(
                _inferred(
                    "schedule_tradeoff",
                    f"{planned} is not blocked at this time; the change is consistent with "
                    "lower total cost elsewhere in the schedule.",
                )
            )
        return Recommendation(
            category="aircraft",
            title=f"{rotation.rotation_id} moves from {planned} to {plan.aircraft_id}",
            detail=(
                f"{len(rotation.legs)} leg(s) via "
                f"{rotation.last.origin}; the replacement seats "
                f"{self._data.aircraft_by_id[plan.aircraft_id].capacity} for a peak demand of "
                f"{max(f.demand for f in rotation.legs)}."
            ),
            reasons=tuple(reasons),
            flight_ids=tuple(f.flight_id for f in rotation.legs),
            aircraft_ids=(planned, plan.aircraft_id),
            disruption_ids=self._disruptions_for(planned),
        )

    def _gate_change(self, flight: Flight, plan: FlightPlan) -> Recommendation:
        assert plan.departure is not None
        assert plan.aircraft_id is not None
        assert plan.gate_id is not None
        planned = flight.scheduled_gate
        start, end = self._gate_span(flight, plan.departure)
        aircraft_type = self._data.aircraft_by_id[plan.aircraft_id].aircraft_type
        reasons: list[Reason] = []
        if any(s < end and start < e for s, e in self._closures(planned)):
            reasons.append(
                _observed("planned_gate_closed", f"{planned} is closed during the operation.")
            )
        if aircraft_type not in self._data.gate_by_id[planned].compatible_types:
            reasons.append(
                _observed(
                    "planned_gate_incompatible", f"{planned} does not accept {aircraft_type}."
                )
            )
        reasons += [
            _observed("planned_gate_occupied", f"{planned} is occupied by {other.flight_id}.")
            for s, e, other in self._gate_users(planned, flight.flight_id)
            if s < end and start < e
        ]
        if not reasons:
            reasons.append(
                _inferred(
                    "schedule_tradeoff",
                    f"{planned} is free at this time; no single blocking cause was found.",
                )
            )
        return Recommendation(
            category="gate",
            title=f"{flight.flight_number} uses {plan.gate_id} instead of {planned}",
            detail=f"Gate time {self._clock(start)} to {self._clock(end)}.",
            reasons=tuple(reasons),
            flight_ids=(flight.flight_id,),
            gate_ids=(planned, plan.gate_id),
            disruption_ids=self._disruptions_for(planned),
        )

    def _cancellation(self, rotation: Rotation) -> Recommendation:
        """Test whether any single aircraft could still absorb the rotation."""
        limit = self._config.rules.max_delay_minutes
        first, last = rotation.first, rotation.last

        def arrival(departure: int) -> int:
            """Earliest hub arrival if the first leg departs at ``departure``."""
            if last is first:
                return departure + first.duration
            ready = departure + first.duration + last.min_turnaround
            return max(ready, last.scheduled_departure + last.initial_delay) + last.duration

        earliest = first.scheduled_departure + first.initial_delay
        latest = first.scheduled_departure + limit
        compatible = [a for a in self._data.aircraft if rotation_can_use(rotation, a)]
        free = []
        for plane in compatible:
            busy = [(s, e) for s, e, _ in self._blocks(plane.aircraft_id, rotation.rotation_id)]
            busy += self._outages(plane.aircraft_id)
            if any(
                all(e <= t - first.min_turnaround or arrival(t) <= s for s, e in busy)
                for t in range(earliest, latest + 1)
            ):
                free.append(plane.aircraft_id)
        reasons = [
            _observed(
                "compatible_fleet",
                f"{len(compatible)} of {len(self._data.aircraft)} aircraft meet its type, range "
                "and seat requirements.",
            )
        ]
        if free:
            reasons.append(
                _inferred(
                    "schedule_tradeoff",
                    f"{', '.join(free)} has a time gap long enough, so location, gates or total "
                    "cost limited the recovery rather than aircraft time alone.",
                )
            )
        else:
            reasons.append(
                _observed(
                    "no_aircraft_gap",
                    f"With the other assignments fixed, no compatible aircraft has a gap within "
                    f"the {limit} min delay limit.",
                )
            )
        return Recommendation(
            category="cancellation",
            title=f"{rotation.rotation_id} is cancelled",
            detail=(
                f"{len(rotation.legs)} leg(s) and {sum(f.demand for f in rotation.legs)} booked "
                "passengers are not carried. The rotation is cancelled as a unit to keep the "
                "aircraft position consistent."
            ),
            reasons=tuple(reasons),
            flight_ids=tuple(f.flight_id for f in rotation.legs),
            aircraft_ids=(rotation.scheduled_aircraft,),
            disruption_ids=self._disruptions_for(
                rotation.scheduled_aircraft, *(f.flight_id for f in rotation.legs)
            ),
            values={"passengers": sum(f.demand for f in rotation.legs)},
        )

    def _performance(self) -> list[Recommendation]:
        items = []
        for row in self._comparison:
            if not row.difference or row.higher_is_better is None:
                continue
            assert row.baseline is not None
            assert row.optimized is not None
            better = (row.difference > 0) == row.higher_is_better
            percent = (
                f" ({abs(row.improvement_percent):.1f}% {'better' if better else 'worse'})"
                if row.improvement_percent is not None
                else ""
            )
            scale, unit = (100, "%") if row.unit == "ratio" else (1, f" {row.unit}")
            items.append(
                Recommendation(
                    category="improvement" if better else "tradeoff",
                    title=f"{row.label}: {'better' if better else 'worse'} than the baseline",
                    detail=(
                        f"Baseline {_number(scale * row.baseline)}{unit}, optimized "
                        f"{_number(scale * row.optimized)}{unit}{percent}."
                    ),
                    values={"baseline": row.baseline, "optimized": row.optimized},
                )
            )
        return items
