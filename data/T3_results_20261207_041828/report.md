# T3 results: pump duty sweep (0.9 % saline, room temperature)

Runs: 20261207_T3_sweep_r2  |  V_supply = 7.8 V  |  V_eff = duty/100 × V_supply  |  Ref duty = V_eff / 7.8 V (gravimetric supply)

## Simultaneous dP channels (all read in every sample row)

| Run | Channel | Role | Worst valid share | Zero (Pa) | Max shift with pump (Pa) | Sample rate (Hz) | Row read (ms, mean / max) |
|---|---|---|---|---|---|---|---|
| 20261207_T3_sweep_r2 | chip1 | chip | 100.0% | 4.7 | +1300.9 | 200 | 1.30 / 4.51 |
| 20261207_T3_sweep_r2 | chip2 | open | 100.0% | -32.3 | +0.9 | 200 | 1.30 / 4.51 |

An open-port sensor should stay at its zero (shift within a few Pa); a chip sensor's shift is its chip ΔP.

## Zeros (pump off; ΔP = chip ΔP from the sensor across the chip)

| Run | Flow zero (µL/min) | ΔP zero (Pa) | ΔP zero drift (Pa) |
|---|---|---|---|
| 20261207_T3_sweep_r2 | 1.54 | 4.72 | 1.58 |

## Pump model: Q = a·V_eff + b (pooled over runs)

| Duty range | a (µL/min per V) | b (µL/min) | R² | Residual SD (µL/min) | Max |resid| | n | Run-to-run SD of a |
|---|---|---|---|---|---|---|---|
| 15-38 % ref (1.17-2.96 V) | 612.99 | -249.8 | 0.95961 | 54.74 | 23.0 % | 28 | – |
| 15-27 % ref (1.17-2.11 V) | 618.42 | -258.3 | 0.90741 | 57.92 | 22.7 % | 25 | – |
| 6.5-14 % ref (0.51-1.09 V) | 466.32 | -91.6 | 0.61328 | 71.17 | 104.7 % | 16 | – |

Stall: highest V_eff with no flow = – (ref duty None %); lowest running V_eff = 0.429 V (ref duty 5.5 %).

## Flow sensor vs gravimetric (same effective voltage)

| V_eff (V) | Ref duty | Gravimetric (µL/min) | Sensor (µL/min) | Error | Within ±5 %? |
|---|---|---|---|---|---|
| 2.960 | 37.949 % | 1546.0 | 1551.1 | +0.3 % | yes |
| 2.500 | 32.051 % | 1304.1 | 1284.8 | -1.5 % | yes |
| 2.000 | 25.641 % | 946.4 | 1134.5 | +19.9 % | **NO** |
| 1.500 | 19.231 % | 654.4 | 662.5 | +1.2 % | yes |
| 1.250 | 16.026 % | 534.9 | 512.2 | -4.2 % | yes |
| 1.100 | 14.103 % | 407.7 | 413.1 | +1.3 % | yes |

Sensor = 1.0078 × gravimetric + 20.47 µL/min (R² 0.97019). Gain ≠ 1 or offset ≠ 0 shows sensor error or a loop difference (gravimetric was open outlet).

## Workbook T3 rows (closest duty point to each target; ΔP = chip ΔP, zero-corrected)

| Target | V_eff (V) | Ref duty | Q mean | Q SD | Within ±5 %? | ΔP − zero | ΔP SD | Fluid T | Ripple f (Hz) | Ripple A (FFT) | A (max−min) | Air samples |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 165 | 0.585 | 7.5 % | 164.4 | 99.60 | yes | 99.4 | 49.32 | 26.59 | 0.33 | 0.728 | 2.700 | 0 |
| 250 | 0.780 | 10.0 % | 267.7 | 252.58 | no | 166.0 | 87.95 | 26.28 | 0.67 | 0.788 | 5.619 | 0 |
| 500 | 1.209 | 15.5 % | 503.1 | 469.73 | yes | 328.1 | 153.40 | 25.99 | 1.33 | 0.963 | 5.120 | 0 |
| 1000 | 2.028 | 26.0 % | 986.9 | 1307.44 | yes | 734.3 | 315.27 | 25.58 | 2.67 | 1.157 | 5.699 | 0 |
| 1500 | 2.964 | 38.0 % | 1553.1 | 2292.50 | yes | 1300.9 | 444.01 | 25.25 | 4.33 | 1.446 | 6.828 | 0 |

Notes: the AMS5915-0100-D clips below zero; if a sensor's zero is negative its <name>_floor count in step_summary.csv is high and its zero SD reads low. Ripple f is only valid if the sample rate is ≥ 10× f (see step_summary.csv sample_hz).