"""Independent schedule validator.

Checks a finished schedule directly against the operational rules. It deliberately shares
no logic with the baseline or the CP-SAT model; only the data classes are common.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from enum import StrEnum

from flightops.config import RecoveryRules
from flightops.models.domain import Dataset, Flight, FrozenModel, TimeWindow
from flightops.models.solution import FlightPlan, Solution


class Rule(StrEnum):
    COMPLETENESS = "completeness"
    CANCELLED_RESOURCES = "cancelled_resources"
    CANCELLATION_POLICY = "cancellation_policy"
    FLIGHT_DURATION = "flight_duration"
    EARLIEST_DEPARTURE = "earliest_departure"
    MAX_DELAY = "max_delay"
    HORIZON = "horizon"
    ROTATION_CONSISTENCY = "rotation_consistency"
    AIRCRAFT_COMPATIBILITY = "aircraft_compatibility"
    AIRCRAFT_CAPACITY = "aircraft_capacity"
    AIRCRAFT_OVERLAP = "aircraft_overlap"
    AIRCRAFT_LOCATION = "aircraft_location"
    TURNAROUND = "turnaround"
    AIRCRAFT_AVAILABILITY = "aircraft_availability"
    GATE_COMPATIBILITY = "gate_compatibility"
    GATE_AVAILABILITY = "gate_availability"
    GATE_OVERLAP = "gate_overlap"


class Violation(FrozenModel):
    rule: Rule
    message: str
    flight_ids: tuple[str, ...] = ()


class ValidationReport(FrozenModel):
    valid: bool
    rules_checked: tuple[Rule, ...] = tuple(Rule)
    violations: tuple[Violation, ...] = ()


class _Operated(FrozenModel):
    """An operated leg whose times and resources are known to be present."""

    flight: Flight
    departure: int
    arrival: int
    aircraft_id: str
    gate_id: str


def _inside(windows: tuple[TimeWindow, ...], start: int, end: int) -> bool:
    """True when ``[start, end)`` is fully covered by the union of the windows."""
    cursor = start
    for window in sorted(windows, key=lambda w: w.start):
        if window.start <= cursor < window.end:
            cursor = window.end
    return cursor >= end


class _Checker:
    def __init__(self, dataset: Dataset, rules: RecoveryRules) -> None:
        self._data = dataset
        self._rules = rules
        self.violations: list[Violation] = []

    def _fail(self, rule: Rule, message: str, *flight_ids: str) -> None:
        self.violations.append(Violation(rule=rule, message=message, flight_ids=flight_ids))

    def check(self, solution: Solution) -> None:
        counts = Counter(p.flight_id for p in solution.plans)
        expected = {f.flight_id for f in self._data.flights}
        for fid in sorted(expected | set(counts)):
            if fid not in expected or counts[fid] != 1:
                self._fail(Rule.COMPLETENESS, f"{fid}: planned {counts[fid]} times", fid)
        plans = solution.by_flight
        operated = [
            leg
            for flight in self._data.flights
            if flight.flight_id in plans
            and (leg := self._check_leg(flight, plans[flight.flight_id])) is not None
        ]
        self._check_rotations(plans)
        self._check_aircraft(operated)
        self._check_gates(operated)

    def _check_leg(self, flight: Flight, plan: FlightPlan) -> _Operated | None:
        fid = flight.flight_id
        fields = (plan.departure, plan.arrival, plan.aircraft_id, plan.gate_id)
        if plan.cancelled:
            if any(value is not None for value in fields):
                self._fail(Rule.CANCELLED_RESOURCES, f"{fid}: cancelled but holds resources", fid)
            if not self._rules.allow_cancellation:
                self._fail(Rule.CANCELLATION_POLICY, f"{fid}: cancellation is not allowed", fid)
            return None
        if (
            plan.departure is None
            or plan.arrival is None
            or plan.aircraft_id not in self._data.aircraft_by_id
            or plan.gate_id not in self._data.gate_by_id
        ):
            self._fail(Rule.COMPLETENESS, f"{fid}: operated with missing or unknown values", fid)
            return None
        if plan.arrival - plan.departure != flight.duration:
            self._fail(Rule.FLIGHT_DURATION, f"{fid}: block time changed", fid)
        if plan.departure < flight.scheduled_departure + flight.initial_delay:
            self._fail(Rule.EARLIEST_DEPARTURE, f"{fid}: departs before permitted time", fid)
        if plan.departure - flight.scheduled_departure > self._rules.max_delay_minutes:
            self._fail(Rule.MAX_DELAY, f"{fid}: exceeds the maximum recovery delay", fid)
        plane = self._data.aircraft_by_id[plan.aircraft_id]
        if (
            plane.aircraft_type not in flight.compatible_types
            or flight.duration > plane.max_block_minutes
        ):
            self._fail(
                Rule.AIRCRAFT_COMPATIBILITY, f"{fid}: {plane.aircraft_type} not permitted", fid
            )
        if flight.demand > plane.capacity:
            self._fail(Rule.AIRCRAFT_CAPACITY, f"{fid}: demand exceeds seats", fid)
        if plane.aircraft_type not in self._data.gate_by_id[plan.gate_id].compatible_types:
            self._fail(Rule.GATE_COMPATIBILITY, f"{fid}: type not accepted at {plan.gate_id}", fid)
        return _Operated(
            flight=flight,
            departure=plan.departure,
            arrival=plan.arrival,
            aircraft_id=plan.aircraft_id,
            gate_id=plan.gate_id,
        )

    def _check_rotations(self, plans: dict[str, FlightPlan]) -> None:
        for rotation in self._data.rotations:
            legs = [plans[f.flight_id] for f in rotation.legs if f.flight_id in plans]
            if len({(leg.cancelled, leg.aircraft_id) for leg in legs}) > 1:
                self._fail(
                    Rule.ROTATION_CONSISTENCY,
                    f"{rotation.rotation_id}: legs differ in aircraft or cancellation",
                    *(leg.flight_id for leg in legs),
                )

    def _check_aircraft(self, operated: list[_Operated]) -> None:
        chains: dict[str, list[_Operated]] = defaultdict(list)
        for leg in operated:
            chains[leg.aircraft_id].append(leg)
        for aid, chain in chains.items():
            plane = self._data.aircraft_by_id[aid]
            chain.sort(key=lambda leg: (leg.departure, leg.arrival))
            location = plane.initial_location
            previous: _Operated | None = None
            for leg in chain:
                fid = leg.flight.flight_id
                if leg.flight.origin != location:
                    self._fail(
                        Rule.AIRCRAFT_LOCATION,
                        f"{fid}: {aid} is at {location}, not {leg.flight.origin}",
                        fid,
                    )
                location = leg.flight.destination
                prepared_from = leg.departure - leg.flight.min_turnaround
                if previous and leg.departure < previous.arrival:
                    self._fail(
                        Rule.AIRCRAFT_OVERLAP,
                        f"{aid}: {previous.flight.flight_id} and {fid} overlap",
                        previous.flight.flight_id,
                        fid,
                    )
                elif previous and prepared_from < previous.arrival:
                    self._fail(
                        Rule.TURNAROUND,
                        f"{aid}: turnaround before {fid} is too short",
                        previous.flight.flight_id,
                        fid,
                    )
                if not _inside(plane.availability_windows, prepared_from, leg.arrival) or any(
                    p.overlaps(prepared_from, leg.arrival) for p in plane.unavailable_periods
                ):
                    self._fail(Rule.AIRCRAFT_AVAILABILITY, f"{fid}: {aid} is unavailable", fid)
                # Ground time between the legs of one rotation also needs the aircraft.
                if (
                    previous
                    and previous.flight.rotation_id == leg.flight.rotation_id
                    and any(
                        p.start < leg.departure and previous.arrival < p.end
                        for p in plane.unavailable_periods
                    )
                    and not any(
                        p.overlaps(prepared_from, leg.arrival) for p in plane.unavailable_periods
                    )
                ):
                    self._fail(
                        Rule.AIRCRAFT_AVAILABILITY,
                        f"{fid}: {aid} is unavailable during the outstation stop",
                        fid,
                    )
                previous = leg

    def _check_gates(self, operated: list[_Operated]) -> None:
        usage: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
        for leg in operated:
            flight = leg.flight
            if flight.origin == self._data.hub:
                span = (leg.departure - flight.gate_occupancy, leg.departure)
            else:
                span = (leg.arrival, leg.arrival + flight.gate_occupancy)
            if span[0] < 0 or max(span[1], leg.arrival) > self._data.horizon_minutes:
                self._fail(
                    Rule.HORIZON, f"{flight.flight_id}: outside the horizon", flight.flight_id
                )
            usage[leg.gate_id].append((*span, flight.flight_id))
        for gid, spans in usage.items():
            gate = self._data.gate_by_id[gid]
            spans.sort()
            for start, end, fid in spans:
                if not _inside(gate.availability_windows, start, end) or any(
                    c.overlaps(start, end) for c in gate.closures
                ):
                    self._fail(Rule.GATE_AVAILABILITY, f"{fid}: {gid} is closed", fid)
            for index, (_, end, fid) in enumerate(spans):
                for start, _, other in spans[index + 1 :]:
                    if start >= end:
                        break
                    self._fail(Rule.GATE_OVERLAP, f"{gid}: {fid} and {other} overlap", fid, other)


def validate_solution(
    dataset: Dataset, solution: Solution, rules: RecoveryRules
) -> ValidationReport:
    """Validate a schedule against the disrupted dataset it was built for."""
    checker = _Checker(dataset, rules)
    checker.check(solution)
    return ValidationReport(valid=not checker.violations, violations=tuple(checker.violations))
