# Data dictionary

The dataset in `datasets/synthetic/` is **synthetic**. It is produced by
`flightops generate-data --seed 42` and does not describe a real airline. Destination codes are real
airports. The hub, the network, the block times, the demand and the aircraft identifiers are invented.

Conventions:

- Timestamps are ISO 8601 in UTC, aligned to whole minutes: `2026-03-02T06:30Z`.
- A window is `start/end`, half-open. Several windows are separated by `;`.
- A list of types is separated by `;`.
- In JSON results and in the API, times are integer minutes from `horizon_start`.

## metadata.json

| Field | Meaning |
|---|---|
| `name` | Dataset name |
| `synthetic` | Always `true` for generated data |
| `seed` | Generator seed, `null` for imported data |
| `horizon_start` | Time zero, with UTC offset |
| `horizon_minutes` | Length of the horizon, at most 4320 |
| `hub` | Hub airport id |

## airports.csv

| Column | Meaning |
|---|---|
| `airport_id` | Code |
| `name` | City name |
| `is_hub` | `True` for the hub |

## aircraft.csv

| Column | Meaning |
|---|---|
| `aircraft_id` | Fictional identifier, `SYN-nn` |
| `aircraft_type` | `E195`, `A320`, `A321` or `A330` |
| `capacity` | Seats |
| `max_block_minutes` | Longest flight this type may operate |
| `initial_location` | Airport at the start of the horizon |
| `availability_windows` | Periods in which the aircraft can be used |
| `unavailable_periods` | Planned maintenance; scenarios add outages here |

## gates.csv

| Column | Meaning |
|---|---|
| `gate_id` | `Gnn` |
| `airport` | Must be the hub |
| `category` | `regional`, `narrow` or `wide` |
| `compatible_types` | Aircraft types the gate accepts |
| `availability_windows` | Opening periods |
| `closures` | Temporary closures; scenarios add closures here |

## flights.csv

| Column | Meaning |
|---|---|
| `flight_id` | Rotation number plus `A` (first leg) or `B` (second leg) |
| `flight_number` | Fictional number, `SYNnnn` |
| `rotation_id` | Rotation the leg belongs to |
| `leg_index` | 0 or 1 |
| `origin`, `destination` | Airport ids |
| `scheduled_departure`, `scheduled_arrival` | Published times |
| `duration` | Block time in minutes; must equal arrival minus departure |
| `scheduled_aircraft` | Published aircraft, identical for both legs |
| `scheduled_gate` | Published hub gate for this leg |
| `compatible_types` | Types permitted for the flight |
| `demand` | Booked passengers |
| `priority` | 1 (standard) to 3 (highest); raises the cancellation cost |
| `initial_delay` | Known delay in minutes; scenarios add delays here |
| `min_turnaround` | Ground time needed before this departure |
| `gate_occupancy` | Hub gate time used by this leg |

## scenarios.json

An export of the predefined scenarios for inspection. The application rebuilds them from the dataset
and the scenario seed; it does not read this file.

| Disruption field | Meaning |
|---|---|
| `disruption_id` | Unique within the scenario |
| `type` | `aircraft_unavailable`, `gate_closure`, `flight_delay` or `turnaround_increase` |
| `resource_ids` | Aircraft, gate or flight ids, depending on the type |
| `window` | For outages and closures |
| `minutes` | For delays and turnaround increases |
| `severity` | `none`, `low`, `moderate` or `severe` |
| `constraint` | Description of the imposed constraint |

## Validation on load

Loading fails with a `DatasetError` if a file or column is missing, a timestamp has no UTC
designator, an id is duplicated or unknown, a block time is inconsistent, a rotation is not a hub
round trip or a single inbound leg, its legs use different aircraft, or a hub turnaround is shorter
than the arrival and departure handling together.
