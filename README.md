# AI Flight Operations Optimization

Intelligent Airline Operations Planning and Disruption Recovery

An open-source research prototype that repairs an airline schedule after disruptions. A constraint
programming model (Google OR-Tools CP-SAT) reassigns aircraft and gates, retimes flights and decides
on cancellations. Every result is checked by an independent validator and compared with a rule-based
baseline on the same input.

> All data is synthetic. Costs are hypothetical units, not money. This is not a certified or
> operational flight dispatch system.

![Operations overview](docs/images/overview.png)

## Reading the results

| Term | Meaning in this project |
|---|---|
| Synthetic data | Every flight, aircraft, passenger count and disruption is generated. Nothing describes a real airline. |
| Hypothetical cost unit | Result of the weighted objective. It has no currency and does not estimate savings. |
| `OPTIMAL` | Proven: no cheaper schedule exists for this model, input and set of weights. |
| `FEASIBLE` | Valid schedule that passed all checks. Not proven optimal; the reported gap shows how far it could be from the lower bound. |
| Baseline | A simple rule-based recovery on the same input. Not a real airline procedure. |

## Operational problem

When an aircraft breaks down, a gate closes or an inbound flight is late, the published schedule is
no longer feasible. Delays spread along the aircraft rotation and to other flights that need the same
gate. Controllers must decide quickly which flights to delay, which aircraft to swap and what to
cancel. Handling flights one by one can produce avoidable cancellations, because each decision
ignores its effect on later ones.

## Objectives

- Model schedule recovery with explicit, testable constraints.
- Measure the optimizer against a deterministic baseline using identical inputs and metrics.
- Report solver status, bounds and trade-offs, including metrics that get worse.
- Keep the engine usable without the API or the dashboard.

## Features

- Seeded synthetic dataset with input validation, stored as CSV.
- 16 predefined scenarios in six families, plus custom disruptions.
- CP-SAT model for departure times, aircraft, gates and rotation cancellations.
- Deterministic rule-based baseline.
- Independent validator with 17 rules, applied to every schedule before it is returned.
- Explanations that separate observed facts from inferred reasons.
- Command line, REST API with OpenAPI documentation, and a seven-page dashboard.
- Static demonstration build that needs no server.

## Architecture

```mermaid
flowchart TD
    D[Synthetic dataset] --> S[Scenario engine]
    S --> B[Rule-based baseline]
    S --> O[CP-SAT optimizer]
    B --> V[Independent validator]
    O --> V
    V --> M[Metrics and comparison]
    M --> E[Explanations]
    E --> R[RunResult]
    R --> C[CLI]
    R --> A[FastAPI]
    R --> J[Static JSON]
    A --> F[Next.js dashboard]
    J --> F
```

Details: [docs/architecture.md](docs/architecture.md).

| | |
|---|---|
| ![Flight scheduling](docs/images/flights.png) | ![Resource allocation](docs/images/resources.png) |
| ![Disruption management](docs/images/disruptions.png) | ![Optimization results](docs/images/results.png) |

![Scenario simulator in static mode](docs/images/simulator.png)

## Technology

| Area | Tools |
|---|---|
| Engine | Python 3.11+, OR-Tools CP-SAT, NumPy, Pandas, Pydantic |
| API | FastAPI, Uvicorn |
| Frontend | Next.js 16, React 19, TypeScript 5.9 (strict), Tailwind CSS 4, Recharts 3, Lucide |
| Quality | Pytest, Ruff, mypy (strict), Vitest, ESLint, GitHub Actions |

Developed and tested with Python 3.13.5 and Node.js 22.18. Node.js 20.19 or later is required.

## Optimization method

The unit of recovery is the rotation: hub to outstation and back, or one inbound leg for aircraft
that start away from the hub. The model chooses an integer delay per flight, one aircraft per
rotation and one hub gate per flight, or cancels the whole rotation.

Hard constraints cover aircraft and gate overlap, turnaround times, aircraft position, type, range,
seats, outages, gate closures, block times, earliest departures and the maximum delay. The objective
minimizes a weighted sum of flight delay, passenger delay, cancellations, aircraft changes and gate
changes. All weights are configurable.

`OPTIMAL` means proven optimal for this model. `FEASIBLE` means valid, with the remaining gap
reported. Formulation: [docs/mathematical-model.md](docs/mathematical-model.md).

## Dataset

Generated with seed 42: 96 flights in 50 rotations, 20 aircraft of four types, 12 hub gates and 15
outstations over a 48-hour horizon. Destination codes are real airports. The hub, network, block
times, demand and aircraft identifiers are invented. Schema:
[docs/data-dictionary.md](docs/data-dictionary.md).

## Scenarios

| Family | Low | Moderate | Severe |
|---|---|---|---|
| Normal operations | four minor delays (single variant) | | |
| Aircraft unavailability, from 06:00 | 1 aircraft, 6 h | 2 aircraft, 10 h | 4 aircraft, 15 h |
| Gate closure, from 07:00 | 2 gates, 4 h | 4 gates, 6 h | 6 gates, 8 h |
| Incoming flight delays | 4 flights, up to 45 min | 7 flights, up to 90 min | 10 flights, up to 150 min |
| Increased turnaround, day 1 08:00–24:00 | +15 min | +30 min | +50 min |
| Combined | the three resource and delay events together | same | same |

Scenario ids are `normal` and `<family>_<severity>`, for example `combined_moderate`. The families are
`aircraft_unavailability`, `gate_closure`, `incoming_delays`, `turnaround_increase` and `combined`.

## Benchmark results

Measured on synthetic data, in hypothetical cost units. One run per scenario. Gap is the distance
between the schedule's cost and the proven lower bound, relative to the cost.

| Setting | Value |
|---|---|
| Command | `flightops benchmark --time-limit 60` |
| Solver | OR-Tools 9.15.6755 CP-SAT, random seed 42, 12 workers, baseline hint enabled |
| Rules and weights | Defaults: maximum delay 240 min, cancellation allowed ([weights](docs/mathematical-model.md#objective)) |
| Dataset and scenario seeds | 42 and 7 |
| Hardware | Intel Core i7-1355U laptop, 10 cores and 12 threads, 16 GB RAM |
| Software | Windows 11, Python 3.13.5, package versions in [constraints.txt](constraints.txt) |

<!-- benchmark:start -->

| Scenario | Status | Gap | Solve time | Cost (baseline → optimized) | Cost change | Cancelled flights | Total delay (min) | On-time rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| normal | OPTIMAL | 0.0% | 0.7 s | 310 → 310 | +0.0% | 0 → 0 | 65 → 65 | 100.0% → 100.0% |
| aircraft_unavailability_low | OPTIMAL | 0.0% | 41.4 s | 12,337 → 2,301 | -81.3% | 2 → 0 | 360 → 500 | 95.7% → 95.8% |
| aircraft_unavailability_moderate | FEASIBLE | 35.3% | 60.1 s | 21,278 → 9,017 | -57.6% | 4 → 2 | 390 → 705 | 95.7% → 89.4% |
| aircraft_unavailability_severe | FEASIBLE | 57.0% | 60.1 s | 35,739 → 20,435 | -42.8% | 4 → 4 | 3,720 → 2,035 | 63.0% → 71.7% |
| gate_closure_low | OPTIMAL | 0.0% | 0.7 s | 30 → 30 | +0.0% | 0 → 0 | 0 → 0 | 100.0% → 100.0% |
| gate_closure_moderate | OPTIMAL | 0.0% | 0.8 s | 105 → 90 | -14.3% | 0 → 0 | 0 → 0 | 100.0% → 100.0% |
| gate_closure_severe | OPTIMAL | 0.0% | 0.9 s | 228 → 150 | -34.2% | 0 → 0 | 10 → 0 | 100.0% → 100.0% |
| incoming_delays_low | OPTIMAL | 0.0% | 1.3 s | 911 → 852 | -6.4% | 0 → 0 | 205 → 190 | 93.8% → 93.8% |
| incoming_delays_moderate | FEASIBLE | 37.5% | 60.1 s | 14,475 → 3,115 | -78.5% | 2 → 0 | 865 → 730 | 84.0% → 87.5% |
| incoming_delays_severe | FEASIBLE | 31.4% | 60.1 s | 9,692 → 8,005 | -17.4% | 0 → 0 | 1,990 → 1,750 | 74.0% → 81.2% |
| turnaround_increase_low | OPTIMAL | 0.0% | 10.6 s | 906 → 785 | -13.3% | 0 → 0 | 220 → 165 | 99.0% → 100.0% |
| turnaround_increase_moderate | FEASIBLE | 53.6% | 60.1 s | 2,739 → 2,059 | -24.8% | 0 → 0 | 695 → 340 | 78.1% → 87.5% |
| turnaround_increase_severe | FEASIBLE | 74.5% | 60.1 s | 6,020 → 4,329 | -28.1% | 0 → 0 | 1,500 → 950 | 61.5% → 76.0% |
| combined_low | OPTIMAL | 0.0% | 50.3 s | 13,241 → 3,102 | -76.6% | 2 → 0 | 580 → 690 | 91.5% → 92.7% |
| combined_moderate | FEASIBLE | 36.8% | 60.1 s | 24,134 → 11,706 | -51.5% | 4 → 2 | 1,035 → 1,390 | 81.5% → 81.9% |
| combined_severe | FEASIBLE | 44.7% | 60.1 s | 44,357 → 29,783 | -32.9% | 6 → 4 | 4,140 → 4,310 | 57.8% → 55.4% |

<!-- benchmark:end -->

How to read this:

- No scenario cost more than the baseline in this run. This is guaranteed only for `OPTIMAL` rows. The
  baseline is a starting hint for the solver, not a bound, so a `FEASIBLE` result could be worse.
- In `normal` and `gate_closure_low` the simple rules were already optimal.
- Lower cost does not mean every metric improves. In several scenarios the optimizer avoids
  cancellations by accepting more total delay.
- Most moderate and severe scenarios keep a gap of 31% or more. Their schedules are valid, but
  may be far from optimal.
- Data, scenarios and baseline results are exactly reproducible, and so is the cost of a solve that ends
  with `OPTIMAL`. Solves that stop at the time limit are not. In a repeat run on the same machine their
  costs differed by up to 3.0%, and `combined_low` reached the same cost without completing the proof.
  See [repeatability](docs/evaluation-methodology.md#repeatability).

Definitions and caveats: [docs/evaluation-methodology.md](docs/evaluation-methodology.md). Raw data:
[benchmarks/](benchmarks/).

## Installation

```bash
git clone https://github.com/m4cherif/ai-flight-operations-optimization.git
cd ai-flight-operations-optimization
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]" -c constraints.txt   # exact versions used for the benchmark
cd frontend && npm ci && cd ..
```

If `npm ci` or `npm install` fails with `Cannot read properties of null (reading 'edgesOut')`, use a
newer npm: `npx npm@11 ci`. This happened with npm 10.9.3.

## Command line

```bash
flightops generate-data                              # write datasets/synthetic
flightops scenarios                                  # list scenarios
flightops optimize combined_moderate --time-limit 30 # solve one scenario
flightops optimize combined_low --output result.json # save the full result
flightops benchmark --time-limit 60                  # all scenarios, reports and demo data
flightops serve                                      # REST API on port 8000
```

`flightops optimize --help` lists the options for seed, workers, maximum delay, cancellation policy
and a JSON configuration file. A configuration file has this form; omitted values keep their defaults:

```json
{ "weights": { "aircraft_reassignment": 100 }, "rules": { "max_delay_minutes": 180 } }
```

`flightops benchmark` overwrites `benchmarks/` and `frontend/public/demo/`. With a 60 s limit it takes
about ten minutes.

## Static demonstration

The dashboard runs without a backend on precomputed results.

```bash
cd frontend
npm run dev        # development server on http://localhost:3000
npm run build      # static site in frontend/out
npm run preview    # serve the static site locally
```

For Cloudflare Pages use root directory `frontend`, build command `npm run build` and output directory
`out`. Leave `NEXT_PUBLIC_API_BASE_URL` unset. Any static file host works the same way.

## Live optimization

Start the API in one terminal:

```bash
flightops serve
```

Point the frontend to it in a second terminal:

```bash
cd frontend
echo "NEXT_PUBLIC_API_BASE_URL=http://localhost:8000" > .env.local
npm run dev
```

The Scenario Simulator then enables **Run optimization**. Delete `.env.local` to return to static mode.
If the frontend has another origin, set `FLIGHTOPS_CORS_ORIGINS` for the API. The variables are
listed in [.env.example](.env.example).

The API has no authentication. Do not expose it publicly without adding access control.

## API

Interactive documentation: <http://localhost:8000/docs>.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Service and dataset status |
| GET | `/api/v1/scenarios`, `/api/v1/scenarios/{scenario_id}` | Predefined scenarios |
| GET | `/api/v1/flights`, `/aircraft`, `/gates` (under `/api/v1`) | Dataset |
| POST | `/api/v1/optimize` | Solve a scenario, custom disruptions, or both |
| GET | `/api/v1/benchmarks` | Last benchmark report |

```bash
curl -X POST http://localhost:8000/api/v1/optimize \
  -H "Content-Type: application/json" \
  -d '{
    "scenario_id": "normal",
    "custom": {
      "aircraft_unavailability": [
        { "resource_id": "SYN-08", "window": { "start": 360, "end": 960 } }
      ],
      "flight_delays": [{ "flight_id": "F015A", "minutes": 45 }]
    },
    "rules": { "max_delay_minutes": 180 },
    "solver": { "time_limit_seconds": 15 }
  }'
```

Times are minutes from the start of the horizon (2026-03-02 00:00 UTC). The time limit is at most 60 s.
`INFEASIBLE` and `UNKNOWN` return HTTP 200 with the solver status and no optimized schedule. Invalid
input returns 422, an unknown scenario 404, and a request during another solve 429.

## Tests

```bash
ruff check backend && ruff format --check backend && mypy && pytest

cd frontend
npm run lint && npm run typecheck && npm test && npm run build
```

Backend tests include small instances whose optimal cost can be checked by hand, and hand-made invalid
schedules that the validator must reject.

## Repository structure

```text
backend/flightops/     engine: models, data, scenarios, optimization, validation,
                       evaluation, explainability, api, cli.py, pipeline.py
backend/tests/         Pytest suite
frontend/              Next.js application: app, components, features, lib, types, tests
frontend/public/demo/  precomputed results for the static demonstration
datasets/synthetic/    generated CSV dataset and scenario export
constraints.txt        exact Python package versions used for the benchmark
benchmarks/            benchmark reports in JSON, CSV and Markdown
docs/                  architecture, mathematical model, data dictionary, evaluation
```

## Limitations

- Crew, passenger connections, maintenance planning, fuel, slots, air traffic control, weather and
  regulatory rules are not modelled.
- One hub. Outstations have unlimited capacity, and only whole rotations can be cancelled.
- All disruptions are known in advance, and durations are certain.
- The baseline is simple. Improvements over it do not predict benefits for a real airline.
- Published results come from one synthetic dataset and one run per scenario, plus one repeat run.
- Large disruptions are not solved to proven optimality within 60 s.

## Roadmap

None of these is implemented yet.

- Decomposition or column generation to close the gaps on severe scenarios.
- Benchmarks over several datasets and seeds.
- Rolling recovery, where disruptions become known over time.
- Delay prediction as model input; robust, stochastic and multi-objective variants.
- Reinforcement learning and quantum-hybrid solvers behind the same `RecoverySolver` interface.
- Integration with Flight Data Intelligence and an Aviation AI Copilot.

## Author

Mohamed Cherif, <https://github.com/m4cherif>

## License

[MIT](LICENSE)
