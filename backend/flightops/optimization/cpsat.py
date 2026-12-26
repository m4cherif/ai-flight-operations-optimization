"""CP-SAT disruption recovery model.

The formulation is documented in ``docs/mathematical-model.md``; constraint tags such as
``[C6]`` refer to that document.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from flightops.config import COST_SCALE, OptimizationConfig
from flightops.models.domain import (
    Dataset,
    Flight,
    Rotation,
    blocked_periods,
    rotation_can_use,
)
from flightops.models.solution import (
    FlightPlan,
    Solution,
    SolveResult,
    SolverStats,
    SolveStatus,
)
from flightops.optimization.baseline import BaselineSolver
from flightops.optimization.objective import CostModel

_STATUS = {
    cp_model.OPTIMAL: SolveStatus.OPTIMAL,
    cp_model.FEASIBLE: SolveStatus.FEASIBLE,
    cp_model.INFEASIBLE: SolveStatus.INFEASIBLE,
    cp_model.UNKNOWN: SolveStatus.UNKNOWN,
    cp_model.MODEL_INVALID: SolveStatus.MODEL_INVALID,
}

_MESSAGE = {
    SolveStatus.OPTIMAL: "Proven optimal for the configured model and weights.",
    SolveStatus.FEASIBLE: (
        "Feasible schedule found before the time limit; optimality was not proven."
    ),
    SolveStatus.INFEASIBLE: "Proven infeasible: no schedule satisfies all hard constraints.",
    SolveStatus.UNKNOWN: "Time limit reached before a schedule or a proof was found.",
    SolveStatus.MODEL_INVALID: "CP-SAT rejected the model as invalid.",
}


def _slack(rotation: Rotation) -> int:
    """Scheduled outstation ground time beyond the minimum turnaround."""
    outbound, inbound = rotation.legs
    return inbound.scheduled_departure - outbound.scheduled_arrival - inbound.min_turnaround


def _maximal_cliques(graph: dict[int, set[int]]) -> list[set[int]]:
    """Bron-Kerbosch with pivoting; the conflict graphs here have at most ~50 nodes."""
    found: list[set[int]] = []

    def expand(clique: set[int], candidates: set[int], excluded: set[int]) -> None:
        if not candidates and not excluded:
            found.append(clique)
            return
        pivot = max(candidates | excluded, key=lambda n: (len(graph[n] & candidates), -n))
        for node in sorted(candidates - graph[pivot]):
            expand(clique | {node}, candidates & graph[node], excluded & graph[node])
            candidates = candidates - {node}
            excluded = excluded | {node}

    expand(set(), set(graph), set())
    return found


@dataclass
class _Variables:
    present: dict[str, cp_model.IntVar] = field(default_factory=dict)
    """Rotation is operated."""
    delay: dict[str, cp_model.IntVar] = field(default_factory=dict)
    """Departure delay of a leg in minutes; zero when cancelled."""
    aircraft: dict[tuple[str, str], cp_model.IntVar] = field(default_factory=dict)
    """(aircraft, rotation) assignment, created only for compatible pairs."""
    gate: dict[tuple[str, str], cp_model.IntVar] = field(default_factory=dict)
    """(gate, flight) assignment, created only for potentially compatible pairs."""


class RecoveryModel:
    """Builds the CP-SAT model for one disrupted dataset."""

    def __init__(self, dataset: Dataset, config: OptimizationConfig) -> None:
        self.dataset = dataset
        self.config = config
        self.model = cp_model.CpModel()
        self.vars = _Variables()
        self._cost = CostModel(config.weights)
        self._outages = {
            a.aircraft_id: [
                (p.start, p.end)
                for p in blocked_periods(
                    a.availability_windows, a.unavailable_periods, dataset.horizon_minutes
                )
            ]
            for a in dataset.aircraft
        }
        self._add_timing()
        self._add_aircraft()
        self._add_strengthening()
        self._add_gates()
        self._add_objective()

    def _departure(self, flight: Flight) -> cp_model.LinearExpr:
        return self.vars.delay[flight.flight_id] + flight.scheduled_departure

    def _arrival(self, flight: Flight) -> cp_model.LinearExpr:
        # [C12] Block time is a constant, so arrival is an expression of departure.
        return self._departure(flight) + flight.duration

    def _add_timing(self) -> None:
        model, limit = self.model, self.config.rules.max_delay_minutes
        for rotation in self.dataset.rotations:
            rid = rotation.rotation_id
            present = model.new_bool_var(f"present[{rid}]")
            self.vars.present[rid] = present
            if not self.config.rules.allow_cancellation:
                model.add(present == 1)
            for flight in rotation.legs:
                # [C13] The domain bounds the total departure delay.
                delay = model.new_int_var(0, limit, f"delay[{flight.flight_id}]")
                self.vars.delay[flight.flight_id] = delay
                # [C11] No departure before the permitted time. If the known delay already
                # exceeds the limit this forces cancellation.
                if flight.initial_delay > limit:
                    model.add(present == 0)
                else:
                    model.add(delay >= flight.initial_delay * present)
                # [C15] Cancelled legs carry no delay.
                model.add(delay == 0).only_enforce_if(~present)
            if len(rotation.legs) == 2:
                # [C6, C7] Outstation turnaround inside the rotation.
                outbound, inbound = rotation.legs
                model.add(
                    self.vars.delay[inbound.flight_id]
                    >= self.vars.delay[outbound.flight_id] - _slack(rotation) * present
                )
            model.add(
                self._departure(rotation.first) >= rotation.first.min_turnaround
            ).only_enforce_if(present)
            model.add(
                self._arrival(rotation.last) + rotation.last.gate_occupancy
                <= self.dataset.horizon_minutes
            ).only_enforce_if(present)

    def _add_aircraft(self) -> None:
        model, hub = self.model, self.dataset.hub
        by_rotation: dict[str, list[cp_model.IntVar]] = {
            r.rotation_id: [] for r in self.dataset.rotations
        }
        for plane in self.dataset.aircraft:
            aid = plane.aircraft_id
            # [C2, C14] Unavailable time is a fixed interval nothing may overlap.
            intervals = [
                model.new_fixed_size_interval_var(start, end - start, f"out[{aid},{i}]")
                for i, (start, end) in enumerate(self._outages[aid])
            ]
            positioning: list[tuple[Rotation, cp_model.IntVar]] = []
            from_hub: list[tuple[Rotation, cp_model.IntVar]] = []
            for rotation in self.dataset.rotations:
                # [C3, C4] Incompatible pairs get no variable.
                # [C5] A rotation starting away from the hub needs an aircraft based there.
                if rotation.origin not in (hub, plane.initial_location) or not rotation_can_use(
                    rotation, plane
                ):
                    continue
                rid = rotation.rotation_id
                assigned = model.new_bool_var(f"x[{aid},{rid}]")
                self.vars.aircraft[aid, rid] = assigned
                by_rotation[rid].append(assigned)
                (from_hub if rotation.origin == hub else positioning).append((rotation, assigned))
                # [C1, C6] The block includes the preparation time before departure.
                start = self._departure(rotation.first) - rotation.first.min_turnaround
                end = self._arrival(rotation.last)
                size = model.new_int_var(0, self.dataset.horizon_minutes, f"block[{aid},{rid}]")
                intervals.append(
                    model.new_optional_interval_var(start, size, end, assigned, f"i[{aid},{rid}]")
                )
            model.add_no_overlap(intervals)
            if plane.initial_location != hub:
                # [C5] The aircraft reaches the hub through exactly one inbound rotation
                # before it can operate anything from the hub.
                model.add_at_most_one(var for _, var in positioning)
                for rotation, assigned in from_hub:
                    model.add_bool_or([var for _, var in positioning]).only_enforce_if(assigned)
                    for inbound, flown in positioning:
                        model.add(
                            self._departure(rotation.first) - rotation.first.min_turnaround
                            >= self._arrival(inbound.last)
                        ).only_enforce_if(assigned, flown)
        for rid, options in by_rotation.items():
            # [C7, C15] One aircraft for the whole rotation, none if cancelled.
            model.add(sum(options) == self.vars.present[rid])

    def _earliest_arrival(self, rotation: Rotation) -> int:
        """Lower bound on the hub arrival, considering this rotation alone."""
        delay = rotation.first.initial_delay
        if len(rotation.legs) == 2:
            delay = max(delay - _slack(rotation), rotation.last.initial_delay)
        return rotation.last.scheduled_arrival + delay

    def _first_delay(self, rotation: Rotation, aircraft_id: str, ready: int) -> int:
        """Smallest first-leg delay if the aircraft is ready at ``ready``.

        Unavailable periods that the whole block cannot avoid push the departure later.
        """
        first = rotation.first
        length = rotation.last.scheduled_arrival - first.scheduled_departure
        if len(rotation.legs) == 2:
            length -= max(0, _slack(rotation))
        departure = max(
            first.scheduled_departure + first.initial_delay, ready + first.min_turnaround
        )
        for start, end in self._outages[aircraft_id]:
            if departure - first.min_turnaround < end and start < departure + length:
                departure = end + first.min_turnaround
        return departure - first.scheduled_departure

    def _add_strengthening(self) -> None:
        """Redundant constraints that tighten the bound without removing any schedule.

        [R1] The first-leg delay is at least the minimum implied by the chosen aircraft.
        [R2] Rotations that cannot share an aircraft in either order, even at the maximum
        delay, form cliques of which each aircraft operates at most one.
        [R3] At any time, the rotations restricted to a group of aircraft cannot exceed the
        number of available aircraft in that group.
        """
        model, limit = self.model, self.config.rules.max_delay_minutes
        for rotation in self.dataset.rotations:
            rid = rotation.rotation_id
            terms = []
            for plane in self.dataset.aircraft:
                assigned = self.vars.aircraft.get((plane.aircraft_id, rid))
                if assigned is None:
                    continue
                minimum = self._first_delay(rotation, plane.aircraft_id, 0)
                if minimum > limit:
                    model.add(assigned == 0)
                elif minimum:
                    terms.append(minimum * assigned)
            if terms:
                model.add(self.vars.delay[rotation.first.flight_id] >= sum(terms))

        for plane in self.dataset.aircraft:
            aid = plane.aircraft_id
            options = [
                r for r in self.dataset.rotations if (aid, r.rotation_id) in self.vars.aircraft
            ]

            def separable(before: Rotation, after: Rotation, aid: str = aid) -> bool:
                return self._first_delay(after, aid, self._earliest_arrival(before)) <= limit

            graph = {
                i: {
                    j
                    for j, other in enumerate(options)
                    if i != j and not separable(rotation, other) and not separable(other, rotation)
                }
                for i, rotation in enumerate(options)
            }
            for clique in _maximal_cliques(graph):
                if len(clique) > 1:
                    model.add_at_most_one(
                        self.vars.aircraft[aid, options[i].rotation_id] for i in sorted(clique)
                    )

        self._add_fleet_cumulatives()

    def _add_fleet_cumulatives(self) -> None:
        model = self.model
        blocks: dict[str, cp_model.IntervalVar] = {}
        by_fleet: dict[frozenset[str], list[str]] = {}
        for rotation in self.dataset.rotations:
            rid = rotation.rotation_id
            blocks[rid] = model.new_optional_interval_var(
                self._departure(rotation.first) - rotation.first.min_turnaround,
                model.new_int_var(0, self.dataset.horizon_minutes, f"size[{rid}]"),
                self._arrival(rotation.last),
                self.vars.present[rid],
                f"rotation[{rid}]",
            )
            fleet = frozenset(aid for aid, other in self.vars.aircraft if other == rid)
            by_fleet.setdefault(fleet, []).append(rid)
        groups = sorted({a | b for a in by_fleet for b in by_fleet}, key=lambda g: sorted(g))
        for group in groups:
            members = [
                blocks[rid] for fleet, rids in by_fleet.items() if fleet <= group for rid in rids
            ]
            if len(members) <= len(group):
                continue
            members += [
                model.new_fixed_size_interval_var(start, end - start, f"down[{aid},{start}]")
                for aid in sorted(group)
                for start, end in self._outages[aid]
            ]
            model.add_cumulative(members, [1] * len(members), len(group))

    def _add_gates(self) -> None:
        model, hub = self.model, self.dataset.hub
        types = {a.aircraft_id: a.aircraft_type for a in self.dataset.aircraft}
        # Aircraft-type indicator per rotation as a linear expression.
        type_vars: dict[str, dict[str, list[cp_model.IntVar]]] = {}
        for (aid, rid), var in self.vars.aircraft.items():
            type_vars.setdefault(rid, {}).setdefault(types[aid], []).append(var)

        gate_intervals: dict[str, list[cp_model.IntervalVar]] = {
            g.gate_id: [
                # [C10] Closures are fixed intervals.
                model.new_fixed_size_interval_var(
                    w.start, w.end - w.start, f"closed[{g.gate_id},{i}]"
                )
                for i, w in enumerate(
                    blocked_periods(
                        g.availability_windows, g.closures, self.dataset.horizon_minutes
                    )
                )
            ]
            for g in self.dataset.gates
        }
        for flight in self.dataset.flights:
            fid, rid = flight.flight_id, flight.rotation_id
            start = (
                self._departure(flight) - flight.gate_occupancy
                if flight.origin == hub
                else self._arrival(flight)
            )
            options: list[cp_model.IntVar] = []
            for gate in self.dataset.gates:
                usable = [
                    var
                    for kind, variables in type_vars.get(rid, {}).items()
                    if kind in gate.compatible_types
                    for var in variables
                ]
                if not usable:
                    continue
                assigned = model.new_bool_var(f"y[{gate.gate_id},{fid}]")
                self.vars.gate[gate.gate_id, fid] = assigned
                options.append(assigned)
                # [C9] The gate must accept the type of the aircraft actually assigned.
                model.add(assigned <= sum(usable))
                gate_intervals[gate.gate_id].append(
                    model.new_optional_fixed_size_interval_var(
                        start, flight.gate_occupancy, assigned, f"g[{gate.gate_id},{fid}]"
                    )
                )
            # [C15] Exactly one gate if operated, none if cancelled.
            model.add(sum(options) == self.vars.present[rid])
        for intervals in gate_intervals.values():
            model.add_no_overlap(intervals)  # [C8]

    def _add_objective(self) -> None:
        cost, terms = self._cost, []
        for rotation in self.dataset.rotations:
            rid = rotation.rotation_id
            present = self.vars.present[rid]
            terms.append(sum(cost.cancellation(f) for f in rotation.legs) * (1 - present))
            kept = self.vars.aircraft.get((rotation.scheduled_aircraft, rid), 0)
            terms.append(cost.aircraft_change * (present - kept))
            for flight in rotation.legs:
                fid = flight.flight_id
                terms.append((cost.delay + cost.passenger_delay(flight)) * self.vars.delay[fid])
                kept_gate = self.vars.gate.get((flight.scheduled_gate, fid), 0)
                terms.append(cost.gate_change * (present - kept_gate))
        self.model.minimize(sum(terms))

    def add_hint(self, solution: Solution) -> None:
        plans = solution.by_flight
        for rotation in self.dataset.rotations:
            plan = plans[rotation.first.flight_id]
            self.model.add_hint(self.vars.present[rotation.rotation_id], not plan.cancelled)
        for flight in self.dataset.flights:
            departure = plans[flight.flight_id].departure
            delay = 0 if departure is None else departure - flight.scheduled_departure
            self.model.add_hint(self.vars.delay[flight.flight_id], delay)
        first_leg = {r.rotation_id: r.first.flight_id for r in self.dataset.rotations}
        for (aid, rid), var in self.vars.aircraft.items():
            self.model.add_hint(var, plans[first_leg[rid]].aircraft_id == aid)
        for (gid, fid), var in self.vars.gate.items():
            self.model.add_hint(var, plans[fid].gate_id == gid)

    def extract(self, solver: cp_model.CpSolver) -> Solution:
        aircraft = {
            rid: aid for (aid, rid), var in self.vars.aircraft.items() if solver.boolean_value(var)
        }
        gates = {
            fid: gid for (gid, fid), var in self.vars.gate.items() if solver.boolean_value(var)
        }
        plans = []
        for flight in self.dataset.flights:
            fid, rid = flight.flight_id, flight.rotation_id
            if not solver.boolean_value(self.vars.present[rid]):
                plans.append(FlightPlan(flight_id=fid, cancelled=True))
                continue
            departure = flight.scheduled_departure + solver.value(self.vars.delay[fid])
            plans.append(
                FlightPlan(
                    flight_id=fid,
                    cancelled=False,
                    departure=departure,
                    arrival=departure + flight.duration,
                    aircraft_id=aircraft[rid],
                    gate_id=gates[fid],
                )
            )
        return Solution(plans=tuple(plans))


class CpSatSolver:
    """Constraint-programming recovery. Usable without the API or the frontend."""

    name = "ortools_cp_sat"

    def solve(self, dataset: Dataset, config: OptimizationConfig) -> SolveResult:
        built = RecoveryModel(dataset, config)
        if config.solver.warm_start:
            baseline = BaselineSolver().solve(dataset, config)
            if baseline.solution:
                built.add_hint(baseline.solution)
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = config.solver.time_limit_seconds
        solver.parameters.random_seed = config.solver.random_seed
        solver.parameters.num_workers = config.solver.num_workers
        code = solver.solve(built.model)
        status = _STATUS[code]
        found = status in (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
        objective = solver.objective_value / COST_SCALE if found else None
        bound = solver.best_objective_bound / COST_SCALE if found else None
        gap = None
        if objective is not None and bound is not None:
            gap = max(0.0, (objective - bound) / objective) if objective > 0 else 0.0
        message = _MESSAGE[status]
        if status is SolveStatus.MODEL_INVALID:
            message = f"{message} {built.model.validate()}".strip()
        proto = built.model.proto
        return SolveResult(
            stats=SolverStats(
                solver=self.name,
                status=status,
                objective_value=objective,
                best_bound=bound,
                optimality_gap=gap,
                wall_time_seconds=solver.wall_time,
                num_variables=len(proto.variables),
                num_constraints=len(proto.constraints),
                message=message,
            ),
            solution=built.extract(solver) if found else None,
        )
