"""Solver interface.

Any future method (robust, stochastic, learned, quantum-hybrid) can be evaluated by the
existing pipeline by implementing this protocol.
"""

from __future__ import annotations

from typing import Protocol

from flightops.config import OptimizationConfig
from flightops.models.domain import Dataset
from flightops.models.solution import SolveResult


class RecoverySolver(Protocol):
    name: str

    def solve(self, dataset: Dataset, config: OptimizationConfig) -> SolveResult:
        """Solve a disrupted planning problem."""
        ...
