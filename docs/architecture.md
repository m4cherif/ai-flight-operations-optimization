# Architecture

## Layers

```mermaid
flowchart TD
    CSV[CSV dataset] --> IO[data: ingestion and validation]
    IO --> APPLY[scenarios: apply disruptions]
    LIB[scenarios: library and custom input] --> APPLY
    APPLY --> BASE[optimization: rule-based baseline]
    APPLY --> CP[optimization: CP-SAT model]
    BASE -. solution hint .-> CP
    BASE --> VAL[validation: independent checks]
    CP --> VAL
    VAL --> MET[evaluation: metrics and comparison]
    MET --> EXP[explainability: findings]
    EXP --> RES[RunResult]
    RES --> CLI[CLI]
    RES --> API[FastAPI]
    RES --> JSON[Static demo JSON]
    API --> UI[Next.js dashboard]
    JSON --> UI
```

`flightops.pipeline.run_scenario` executes the whole chain and returns one `RunResult`. The CLI,
the API and the static demonstration files all use this structure, so the frontend renders live
and precomputed results with the same code.

| Package | Responsibility | Depends on |
|---|---|---|
| `models` | Immutable domain, scenario and solution types | – |
| `config` | Objective weights, recovery rules, solver settings | `models` |
| `data` | Synthetic generator, CSV reading and writing | `models` |
| `scenarios` | Predefined and custom disruptions, applying them | `models` |
| `optimization` | `RecoverySolver` protocol, baseline, CP-SAT, cost model | `models`, `config` |
| `validation` | Rule checks on finished schedules | `models`, `config` |
| `evaluation` | Metrics, comparison, benchmark export | all of the above |
| `explainability` | Findings derived from a finished schedule | `models`, `config`, `evaluation` |
| `api`, `cli` | Interfaces | `pipeline` |

No engine package imports `api` or `cli`.

## Design decisions

**The rotation is the unit of recovery.** Aircraft assignment and cancellation apply to a whole
hub–outstation–hub rotation. This keeps aircraft positions consistent without a general
network-flow model. The cost is that a single leg cannot be cancelled or reassigned.

**Validation does not trust the solver.** `validation/validator.py` rebuilds each aircraft's chain
of flights and each gate's list of operations from the finished schedule. It shares data types with
the solvers, but no logic. `pipeline` raises `InvalidScheduleError` if a schedule breaks a rule, or
if the reported objective differs from the independently recomputed cost.

**Disrupted datasets are rebuilt, not patched.** `apply_scenario` calls the `Dataset` constructor,
so referential checks run again and cached derived data cannot be stale.

**The baseline is also the warm start.** CP-SAT receives the baseline schedule as a hint. This
guarantees nothing by itself: CP-SAT may discard or fail to complete a hint, and the model contains no
constraint that bounds the objective by the baseline cost. Only an `OPTIMAL` status proves that the
result costs no more than the baseline, because the baseline is a feasible solution of the same model.
A `FEASIBLE` result can be worse, and a short time limit can end in `UNKNOWN`. The pipeline does not
replace such results with the baseline; the comparison shows them as they are.

**One solve at a time in the API.** CP-SAT uses several threads. A second concurrent request gets
HTTP 429 instead of slowing down both.

## Frontend modes

| | Static demonstration | Live optimization |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | unset | URL of the API |
| Data | `/demo/*.json`, written by `flightops benchmark` | the same files, plus `POST /api/v1/optimize` |
| Simulator form | disabled, with instructions | enabled when `/health` responds |
| Label in the header | "Precomputed demonstration result" | "Live optimization result" after a run |

The build is always a static export. Live mode only adds browser calls to the API.

## Extension points

- **Other solvers.** Implement `RecoverySolver` (`optimization/base.py`) and pass the object to
  `run_scenario(..., optimizer=...)`. Validation, metrics and explanations then apply unchanged. This
  is the intended route for robust, stochastic, learned or quantum-hybrid methods.
- **Delay prediction.** A model can produce `FlightDelay` entries for `CustomDisruptions`, or
  complete `Disruption` objects.
- **Other datasets.** Convert them to the CSV schema in [data-dictionary.md](data-dictionary.md) and
  load them with `load_dataset`, `--dataset` or `FLIGHTOPS_DATASET_DIR`.
- **Aviation AI Copilot.** `RunResult.recommendations` is structured: category, resources,
  disruption ids, reason codes and evidence type. `timetable` provides UTC timestamps.

These are interfaces only. None of the listed integrations is implemented.
