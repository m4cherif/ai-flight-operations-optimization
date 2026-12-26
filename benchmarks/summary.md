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
