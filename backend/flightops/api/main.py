"""FastAPI adapter around the optimization engine."""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from flightops import __version__
from flightops.api.schemas import ErrorResponse, HealthResponse, OptimizeRequest
from flightops.data.io import DatasetError, load_dataset
from flightops.evaluation.benchmark import BenchmarkReport
from flightops.models.domain import Aircraft, Dataset, Flight, Gate
from flightops.models.scenario import Scenario
from flightops.optimization.base import RecoverySolver
from flightops.optimization.cpsat import CpSatSolver
from flightops.pipeline import InvalidScheduleError, RunResult, run_scenario
from flightops.scenarios.apply import ScenarioError
from flightops.scenarios.custom import customize
from flightops.scenarios.library import build_scenarios

logger = logging.getLogger(__name__)
BENCHMARK_FILE = Path(__file__).resolve().parents[3] / "benchmarks" / "results.json"

# CP-SAT is multi-threaded, so solves are serialized instead of competing for cores.
_solver_slot = BoundedSemaphore(1)


@lru_cache(maxsize=1)
def get_dataset() -> Dataset:
    directory = os.environ.get("FLIGHTOPS_DATASET_DIR")
    return load_dataset(Path(directory) if directory else None)


@lru_cache(maxsize=1)
def get_scenarios() -> dict[str, Scenario]:
    return {s.scenario_id: s for s in build_scenarios(get_dataset())}


def get_optimizer() -> RecoverySolver:
    return CpSatSolver()


DatasetDep = Annotated[Dataset, Depends(get_dataset)]
ScenariosDep = Annotated[dict[str, Scenario], Depends(get_scenarios)]
OptimizerDep = Annotated[RecoverySolver, Depends(get_optimizer)]

app = FastAPI(
    title="AI Flight Operations Optimization API",
    version=__version__,
    description=(
        "Airline disruption recovery on a synthetic dataset. Research prototype; not for "
        "operational use. Times are integer minutes from the dataset's `horizon_start` (UTC)."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.environ.get(
            "FLIGHTOPS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        ).split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(ScenarioError)
def _scenario_error(_: Request, error: ScenarioError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(error)})


@app.exception_handler(DatasetError)
def _dataset_error(_: Request, error: DatasetError) -> JSONResponse:
    logger.error("dataset unavailable: %s", error)
    return JSONResponse(status_code=503, content={"detail": f"Dataset unavailable: {error}"})


@app.exception_handler(InvalidScheduleError)
def _invalid_schedule(_: Request, error: InvalidScheduleError) -> JSONResponse:
    logger.error("schedule rejected: %s", error)
    return JSONResponse(
        status_code=500,
        content={"detail": f"The schedule failed independent validation: {error}"},
    )


@app.get("/health")
def health(dataset: DatasetDep) -> HealthResponse:
    return HealthResponse(
        status="ok", version=__version__, dataset=dataset.name, synthetic=dataset.synthetic
    )


@app.get("/api/v1/scenarios")
def list_scenarios(scenarios: ScenariosDep) -> list[Scenario]:
    return list(scenarios.values())


@app.get("/api/v1/scenarios/{scenario_id}", responses={404: {"model": ErrorResponse}})
def get_scenario(scenario_id: str, scenarios: ScenariosDep) -> Scenario:
    if scenario_id not in scenarios:
        raise HTTPException(404, f"Unknown scenario '{scenario_id}'")
    return scenarios[scenario_id]


@app.get("/api/v1/flights")
def list_flights(dataset: DatasetDep) -> tuple[Flight, ...]:
    return dataset.flights


@app.get("/api/v1/aircraft")
def list_aircraft(dataset: DatasetDep) -> tuple[Aircraft, ...]:
    return dataset.aircraft


@app.get("/api/v1/gates")
def list_gates(dataset: DatasetDep) -> tuple[Gate, ...]:
    return dataset.gates


@app.post(
    "/api/v1/optimize",
    responses={
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
def optimize(
    request: OptimizeRequest,
    dataset: DatasetDep,
    scenarios: ScenariosDep,
    optimizer: OptimizerDep,
) -> RunResult:
    """Solve a scenario.

    INFEASIBLE and UNKNOWN are valid outcomes: they return 200 with the solver status and no
    optimized schedule.
    """
    if request.scenario_id is not None and request.scenario_id not in scenarios:
        raise HTTPException(404, f"Unknown scenario '{request.scenario_id}'")
    base = scenarios[request.scenario_id] if request.scenario_id else None
    scenario = customize(dataset, base, request.custom)
    if not _solver_slot.acquire(blocking=False):
        raise HTTPException(
            429, "Another optimization is running. Try again shortly.", {"Retry-After": "10"}
        )
    try:
        return run_scenario(dataset, scenario, request.config(), optimizer)
    finally:
        _solver_slot.release()


@app.get("/api/v1/benchmarks", responses={404: {"model": ErrorResponse}})
def benchmarks() -> BenchmarkReport:
    """Return the last benchmark written by ``flightops benchmark``."""
    if not BENCHMARK_FILE.exists():
        raise HTTPException(404, "No benchmark report found. Run 'flightops benchmark' first.")
    return BenchmarkReport.model_validate_json(BENCHMARK_FILE.read_text(encoding="utf-8"))
