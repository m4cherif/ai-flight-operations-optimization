from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from flightops.api import main
from flightops.config import OptimizationConfig
from flightops.models.domain import Dataset
from flightops.models.solution import SolveResult, SolverStats, SolveStatus
from flightops.pipeline import RunResult

from .test_data import published_plan

FAST = {"solver": {"time_limit_seconds": 5, "num_workers": 4}}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()


class StubSolver:
    name = "stub"

    def __init__(self, status: SolveStatus) -> None:
        self._status = status

    def solve(self, dataset: Dataset, config: OptimizationConfig) -> SolveResult:
        solved = self._status is SolveStatus.OPTIMAL
        return SolveResult(
            stats=SolverStats(
                solver=self.name,
                status=self._status,
                objective_value=0 if solved else None,
                wall_time_seconds=0,
                message="stub",
            ),
            solution=published_plan(dataset) if solved else None,
        )


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["synthetic"] is True


def test_scenarios(client: TestClient) -> None:
    listing = client.get("/api/v1/scenarios").json()
    assert len(listing) == 16
    single = client.get("/api/v1/scenarios/combined_low")
    assert single.json() in listing
    assert client.get("/api/v1/scenarios/missing").status_code == 404


@pytest.mark.parametrize(("path", "count"), [("flights", 96), ("aircraft", 20), ("gates", 12)])
def test_resources(client: TestClient, path: str, count: int) -> None:
    assert len(client.get(f"/api/v1/{path}").json()) == count


def test_optimize_predefined_scenario(client: TestClient) -> None:
    response = client.post(
        "/api/v1/optimize", json={"scenario_id": "gate_closure_moderate", **FAST}
    )
    assert response.status_code == 200
    result = RunResult.model_validate_json(response.text)
    assert result.optimized.stats.status is SolveStatus.OPTIMAL
    assert result.optimized.validation
    assert result.optimized.validation.valid
    assert result.comparison
    assert result.recommendations


def test_optimize_custom_disruptions(client: TestClient) -> None:
    custom = {
        "gate_closures": [{"resource_id": "G05", "window": {"start": 400, "end": 700}}],
        "flight_delays": [{"flight_id": "F015A", "minutes": 30}],
        "turnaround_increase": {"minutes": 5, "window": {"start": 0, "end": 600}},
    }
    response = client.post("/api/v1/optimize", json={"custom": custom, **FAST})
    assert response.status_code == 200
    result = RunResult.model_validate_json(response.text)
    assert [d.type for d in result.scenario.disruptions] == [
        "gate_closure",
        "flight_delay",
        "turnaround_increase",
    ]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"scenario_id": "missing"}, 404),
        ({}, 422),
        ({"scenario_id": "normal", "solver": {"time_limit_seconds": 61}}, 422),
        ({"scenario_id": "normal", "solver": {"time_limit_seconds": 0}}, 422),
        ({"scenario_id": "normal", "weights": {"delay_minute": -1}}, 422),
        ({"scenario_id": "normal", "unknown": 1}, 422),
        ({"custom": {"flight_delays": [{"flight_id": "NOPE", "minutes": 5}]}}, 422),
        (
            {
                "custom": {
                    "gate_closures": [{"resource_id": "G01", "window": {"start": 9, "end": 9}}]
                }
            },
            422,
        ),
    ],
)
def test_invalid_requests(client: TestClient, body: dict[str, object], status: int) -> None:
    response = client.post("/api/v1/optimize", json=body)
    assert response.status_code == status
    assert "detail" in response.json()


@pytest.mark.parametrize("status", [SolveStatus.INFEASIBLE, SolveStatus.UNKNOWN])
def test_solver_without_schedule_is_reported(client: TestClient, status: SolveStatus) -> None:
    main.app.dependency_overrides[main.get_optimizer] = lambda: StubSolver(status)
    response = client.post("/api/v1/optimize", json={"scenario_id": "normal"})
    assert response.status_code == 200
    body = response.json()
    assert body["optimized"]["stats"]["status"] == status
    assert body["optimized"]["plans"] is None
    assert body["comparison"] == []


def test_invalid_schedule_is_rejected(client: TestClient) -> None:
    main.app.dependency_overrides[main.get_optimizer] = lambda: StubSolver(SolveStatus.OPTIMAL)
    response = client.post("/api/v1/optimize", json={"scenario_id": "combined_severe"})
    assert response.status_code == 500
    assert "independent validation" in response.json()["detail"]


def test_concurrent_optimization_is_refused(client: TestClient) -> None:
    assert main._solver_slot.acquire(blocking=False)
    try:
        response = client.post("/api/v1/optimize", json={"scenario_id": "normal"})
    finally:
        main._solver_slot.release()
    assert response.status_code == 429
    assert response.headers["Retry-After"]


def test_benchmarks(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(main, "BENCHMARK_FILE", tmp_path / "none.json")
    assert client.get("/api/v1/benchmarks").status_code == 404


def test_openapi_is_published(client: TestClient) -> None:
    assert "/api/v1/optimize" in client.get("/openapi.json").json()["paths"]
