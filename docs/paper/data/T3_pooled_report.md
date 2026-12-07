# T3 results: pump duty sweep (0.9 % saline, room temperature)

Runs: 20261207_T3_sweep_r1, 20261207_T3_sweep_r2, 20261207_T3_sweep_r3  |  V_supply = 7.8 V, 7.8 V, 7.8 V  |  V_eff = duty/100 × V_supply  |  Ref duty = V_eff / 7.8 V (gravimetric supply)

## Simultaneous dP channels (all read in every sample row)

| Run | Channel | Role | Worst valid share | Zero (Pa) | Max shift with pump (Pa) | Sample rate (Hz) | Row read (ms, mean / max) |
|---|---|---|---|---|---|---|---|
| 20261207_T3_sweep_r1 | chip1 | chip | 100.0% | 4.3 | +1188.5 | 200 | 1.29 / 4.05 |
| 20261207_T3_sweep_r1 | chip2 | open | 100.0% | -32.4 | +0.7 | 200 | 1.29 / 4.05 |
| 20261207_T3_sweep_r2 | chip1 | chip | 100.0% | 4.7 | +1300.9 | 200 | 1.30 / 4.51 |
| 20261207_T3_sweep_r2 | chip2 | open | 100.0% | -32.3 | +0.9 | 200 | 1.30 / 4.51 |
| 20261207_T3_sweep_r3 | chip1 | chip | 100.0% | 4.4 | +1356.3 | 200 | 1.30 / 4.29 |
| 20261207_T3_sweep_r3 | chip2 | open | 100.0% | -31.8 | +0.6 | 200 | 1.30 / 4.29 |

An open-port sensor should stay at its zero (shift within a few Pa); a chip sensor's shift is its chip ΔP.

## Zeros (pump off; ΔP = chip ΔP from the sensor across the chip)

| Run | Flow zero (µL/min) | ΔP zero (Pa) | ΔP zero drift (Pa) |
|---|---|---|---|
| 20261207_T3_sweep_r1 | 0.86 | 4.29 | 5.00 |
| 20261207_T3_sweep_r2 | 1.54 | 4.72 | 1.58 |
| 20261207_T3_sweep_r3 | 0.94 | 4.36 | 16.99 |

## Pump model: Q = a·V_eff + b (pooled over runs)

| Duty range | a (µL/min per V) | b (µL/min) | R² | Residual SD (µL/min) | Max |resid| | n | Run-to-run SD of a |
|---|---|---|---|---|---|---|---|
| 15-38 % ref (1.17-2.96 V) | 589.61 | -218.7 | 0.95217 | 56.10 | 25.1 % | 84 | 21.01 |
| 15-27 % ref (1.17-2.11 V) | 593.54 | -225.1 | 0.89285 | 58.61 | 25.0 % | 75 | 27.99 |
| 6.5-14 % ref (0.51-1.09 V) | 522.37 | -142.4 | 0.80602 | 47.06 | 115.2 % | 48 | 49.28 |

Stall: highest V_eff with no flow = 0.429 V (ref duty 5.5 %); lowest running V_eff = 0.429 V (ref duty 5.5 %).

## Flow sensor vs gravimetric (same effective voltage)

| V_eff (V) | Ref duty | Gravimetric (µL/min) | Sensor (µL/min) | Error | Within ±5 %? |
|---|---|---|---|---|---|
| 2.960 | 37.949 % | 1546.0 | 1509.7 | -2.3 % | yes |
| 2.500 | 32.051 % | 1304.1 | 1262.9 | -3.2 % | yes |
| 2.000 | 25.641 % | 946.4 | 1025.5 | +8.4 % | **NO** |
| 1.500 | 19.231 % | 654.4 | 644.2 | -1.6 % | yes |
| 1.250 | 16.026 % | 534.9 | 549.7 | +2.8 % | yes |
| 1.100 | 14.103 % | 407.7 | 453.1 | +11.1 % | **NO** |

Sensor = 0.9395 × gravimetric + 63.00 µL/min (R² 0.99174). Gain ≠ 1 or offset ≠ 0 shows sensor error or a loop difference (gravimetric was open outlet).

## Workbook T3 rows (closest duty point to each target; ΔP = chip ΔP, zero-corrected)

| Target | V_eff (V) | Ref duty | Q mean | Q SD | Within ±5 %? | ΔP − zero | ΔP SD | Fluid T | Ripple f (Hz) | Ripple A (FFT) | A (max−min) | Air samples |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 165 | 0.546 | 7.0 % | 166.4 | 112.74 | yes | 89.6 | 51.39 | 26.66 | 0.89 | 0.711 | 3.546 | 0 |
| 250 | 0.819 | 10.5 % | 265.3 | 204.48 | no | 158.0 | 73.42 | 26.37 | 0.67 | 0.807 | 4.689 | 0 |
| 500 | 1.170 | 15.0 % | 495.1 | 524.53 | yes | 326.0 | 154.13 | 26.09 | 1.44 | 1.018 | 6.442 | 0 |
| 1000 | 2.106 | 27.0 % | 1026.4 | 1460.35 | yes | 759.0 | 334.52 | 25.55 | 3.00 | 1.187 | 8.037 | 0 |
| 1500 | 2.964 | 38.0 % | 1511.7 | 2589.17 | yes | 1281.9 | 444.44 | 25.36 | 4.33 | 1.542 | 8.443 | 0 |

Notes: the AMS5915-0100-D clips below zero; if a sensor's zero is negative its <name>_floor count in step_summary.csv is high and its zero SD reads low. Ripple f is only valid if the sample rate is ≥ 10× f (see step_summary.csv sample_hz).