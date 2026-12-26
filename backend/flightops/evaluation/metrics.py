"""Operational metrics. Definitions are documented in ``docs/evaluation-methodology.md``."""

from __future__ import annotations

from statistics import mean, median

from flightops.config import ON_TIME_THRESHOLD_MINUTES
from flightops.models.domain import Dataset, FrozenModel, TimeWindow, blocked_periods
from flightops.models.solution import Solution
from flightops.optimization.objective import CostBreakdown, CostModel


class ResourceUtilization(FrozenModel):
    resource_id: str
    busy_minutes: int
    available_minutes: int
    utilization: float | None


class Metrics(FrozenModel):
    """``None`` marks a metric that is undefined because its denominator is zero."""

    scheduled_flights: int
    operated_flights: int
    cancelled_flights: int
    cancelled_passengers: int
    on_time_rate: float | None
    average_delay: float | None
    median_delay: float | None
    max_delay: int | None
    total_delay_minutes: int
    passenger_delay_minutes: int
    aircraft_utilization: float | None
    gate_utilization: float | None
    aircraft_reassignments: int
    gate_reassignments: int
    cost: CostBreakdown
    aircraft: tuple[ResourceUtilization, ...]
    gates: tuple[ResourceUtilization, ...]


class MetricComparison(FrozenModel):
    metric: str
    label: str
    unit: str
    higher_is_better: bool | None
    baseline: float | None
    optimized: float | None
    difference: float | None
    improvement_percent: float | None
    """Positive means better. ``None`` when undefined or when no direction is preferable."""


def evaluation_window(dataset: Dataset) -> TimeWindow:
    """Fixed by the published schedule, so it is identical for every solution."""
    return TimeWindow(
        start=min(f.scheduled_departure for f in dataset.flights),
        end=max(f.scheduled_arrival for f in dataset.flights),
    )


def _clip(start: int, end: int, window: TimeWindow) -> int:
    return max(0, min(end, window.end) - max(start, window.start))


def _usage(
    resource_id: str, busy: int, blocked: list[TimeWindow], window: TimeWindow
) -> ResourceUtilization:
    available = (window.end - window.start) - sum(_clip(b.start, b.end, window) for b in blocked)
    return ResourceUtilization(
        resource_id=resource_id,
        busy_minutes=busy,
        available_minutes=available,
        utilization=busy / available if available else None,
    )


def _overall(resources: list[ResourceUtilization]) -> float | None:
    available = sum(r.available_minutes for r in resources)
    return sum(r.busy_minutes for r in resources) / available if available else None


def compute_metrics(dataset: Dataset, solution: Solution, cost_model: CostModel) -> Metrics:
    window = evaluation_window(dataset)
    plans = solution.by_flight
    delays: list[int] = []
    passenger_delay = cancelled_passengers = aircraft_changes = gate_changes = 0
    aircraft_busy = {a.aircraft_id: 0 for a in dataset.aircraft}
    gate_busy = {g.gate_id: 0 for g in dataset.gates}
    for flight in dataset.flights:
        plan = plans[flight.flight_id]
        if plan.departure is None or plan.arrival is None:
            cancelled_passengers += flight.demand
            continue
        assert plan.aircraft_id is not None
        assert plan.gate_id is not None
        delay = plan.departure - flight.scheduled_departure
        delays.append(delay)
        passenger_delay += delay * flight.demand
        aircraft_changes += flight.leg_index == 0 and plan.aircraft_id != flight.scheduled_aircraft
        gate_changes += plan.gate_id != flight.scheduled_gate
        aircraft_busy[plan.aircraft_id] += _clip(plan.departure, plan.arrival, window)
        start = (
            plan.departure - flight.gate_occupancy if flight.origin == dataset.hub else plan.arrival
        )
        gate_busy[plan.gate_id] += _clip(start, start + flight.gate_occupancy, window)

    horizon = dataset.horizon_minutes
    aircraft = [
        _usage(
            a.aircraft_id,
            aircraft_busy[a.aircraft_id],
            blocked_periods(a.availability_windows, a.unavailable_periods, horizon),
            window,
        )
        for a in dataset.aircraft
    ]
    gates = [
        _usage(
            g.gate_id,
            gate_busy[g.gate_id],
            blocked_periods(g.availability_windows, g.closures, horizon),
            window,
        )
        for g in dataset.gates
    ]
    operated = len(delays)
    on_time = sum(d <= ON_TIME_THRESHOLD_MINUTES for d in delays)
    return Metrics(
        scheduled_flights=len(dataset.flights),
        operated_flights=operated,
        cancelled_flights=len(dataset.flights) - operated,
        cancelled_passengers=cancelled_passengers,
        on_time_rate=on_time / operated if operated else None,
        average_delay=mean(delays) if delays else None,
        median_delay=median(delays) if delays else None,
        max_delay=max(delays) if delays else None,
        total_delay_minutes=sum(delays),
        passenger_delay_minutes=passenger_delay,
        aircraft_utilization=_overall(aircraft),
        gate_utilization=_overall(gates),
        aircraft_reassignments=aircraft_changes,
        gate_reassignments=gate_changes,
        cost=cost_model.evaluate(dataset, solution),
        aircraft=tuple(aircraft),
        gates=tuple(gates),
    )


_COMPARED: tuple[tuple[str, str, str, bool | None], ...] = (
    ("operated_flights", "Operated flights", "flights", True),
    ("cancelled_flights", "Cancelled flights", "flights", False),
    ("cancelled_passengers", "Passengers on cancelled flights", "passengers", False),
    ("on_time_rate", "On-time departure rate", "ratio", True),
    ("average_delay", "Average departure delay", "min", False),
    ("median_delay", "Median departure delay", "min", False),
    ("max_delay", "Maximum departure delay", "min", False),
    ("total_delay_minutes", "Total delay", "min", False),
    ("passenger_delay_minutes", "Passenger-weighted delay", "passenger-min", False),
    ("aircraft_utilization", "Aircraft utilization", "ratio", None),
    ("gate_utilization", "Gate utilization", "ratio", None),
    ("aircraft_reassignments", "Aircraft reassignments", "rotations", False),
    ("gate_reassignments", "Gate reassignments", "flights", False),
    ("operational_cost", "Operational cost", "cost units", False),
)


def compare_metrics(baseline: Metrics, optimized: Metrics) -> tuple[MetricComparison, ...]:
    rows = []
    for metric, label, unit, direction in _COMPARED:
        if metric == "operational_cost":
            before: float | None = baseline.cost.total
            after: float | None = optimized.cost.total
        else:
            before, after = getattr(baseline, metric), getattr(optimized, metric)
        difference = after - before if before is not None and after is not None else None
        improvement = None
        if direction is not None and difference is not None and before:
            improvement = 100 * difference / before * (1 if direction else -1)
        rows.append(
            MetricComparison(
                metric=metric,
                label=label,
                unit=unit,
                higher_is_better=direction,
                baseline=before,
                optimized=after,
                difference=difference,
                improvement_percent=improvement,
            )
        )
    return tuple(rows)
