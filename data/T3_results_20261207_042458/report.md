# T3 results: pump duty sweep (0.9 % saline, room temperature)

Runs: 20261207_T3_sweep_r3  |  V_supply = 7.8 V  |  V_eff = duty/100 × V_supply  |  Ref duty = V_eff / 7.8 V (gravimetric supply)

## Simultaneous dP channels (all read in every sample row)

| Run | Channel | Role | Worst valid share | Zero (Pa) | Max shift with pump (Pa) | Sample rate (Hz) | Row read (ms, mean / max) |
|---|---|---|---|---|---|---|---|
| 20261207_T3_sweep_r3 | chip1 | chip | 100.0% | 4.4 | +1356.3 | 200 | 1.30 / 4.29 |
| 20261207_T3_sweep_r3 | chip2 | open | 100.0% | -31.8 | +0.6 | 200 | 1.30 / 4.29 |

An open-port sensor should stay at its zero (shift within a few Pa); a chip sensor's shift is its chip ΔP.

## Zeros (pump off; ΔP = chip ΔP from the sensor across the chip)

| Run | Flow zero (µL/min) | ΔP zero (Pa) | ΔP zero drift (Pa) |
|---|---|---|---|
| 20261207_T3_sweep_r3 | 0.94 | 4.36 | 16.99 |

## Pump model: Q = a·V_eff + b (pooled over runs)

| Duty range | a (µL/min per V) | b (µL/min) | R² | Residual SD (µL/min) | Max |resid| | n | Run-to-run SD of a |
|---|---|---|---|---|---|---|---|
| 15-38 % ref (1.17-2.96 V) | 572.30 | -209.2 | 0.95236 | 55.72 | 28.4 % | 28 | – |
| 15-27 % ref (1.17-2.11 V) | 563.24 | -195.5 | 0.88739 | 58.83 | 28.7 % | 25 | – |
| 6.5-14 % ref (0.51-1.09 V) | 558.93 | -177.4 | 0.94476 | 25.98 | 42.2 % | 16 | – |

Stall: highest V_eff with no flow = – (ref duty None %); lowest running V_eff = 0.429 V (ref duty 5.5 %).

## Flow sensor vs gravimetric (same effective voltage)

| V_eff (V) | Ref duty | Gravimetric (µL/min) | Sensor (µL/min) | Error | Within ±5 %? |
|---|---|---|---|---|---|
| 2.960 | 37.949 % | 1546.0 | 1475.1 | -4.6 % | yes |
| 2.500 | 32.051 % | 1304.1 | 1240.7 | -4.9 % | yes |
| 2.000 | 25.641 % | 946.4 | 981.0 | +3.7 % | yes |
| 1.500 | 19.231 % | 654.4 | 605.5 | -7.5 % | **NO** |
| 1.250 | 16.026 % | 534.9 | 549.0 | +2.6 % | yes |
| 1.100 | 14.103 % | 407.7 | 462.2 | +13.4 % | **NO** |

Sensor = 0.9118 × gravimetric + 65.98 µL/min (R² 0.99202). Gain ≠ 1 or offset ≠ 0 shows sensor error or a loop difference (gravimetric was open outlet).

## Workbook T3 rows (closest duty point to each target; ΔP = chip ΔP, zero-corrected)

| Target | V_eff (V) | Ref duty | Q mean | Q SD | Within ±5 %? | ΔP − zero | ΔP SD | Fluid T | Ripple f (Hz) | Ripple A (FFT) | A (max−min) | Air samples |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 165 | 0.663 | 8.5 % | 157.9 | 142.08 | yes | 124.4 | 51.07 | 26.95 | 0.33 | 1.056 | 4.465 | 0 |
| 250 | 0.780 | 10.0 % | 252.3 | 235.45 | yes | 182.3 | 80.14 | 26.80 | 0.67 | 0.853 | 5.245 | 0 |
| 500 | 1.209 | 15.5 % | 486.4 | 456.58 | yes | 312.6 | 145.68 | 26.60 | 1.33 | 0.883 | 4.707 | 0 |
| 1000 | 1.989 | 25.5 % | 994.1 | 1775.58 | yes | 761.5 | 327.27 | 26.34 | 2.67 | 1.217 | 9.559 | 0 |
| 1500 | 2.964 | 38.0 % | 1477.1 | 2877.96 | yes | 1356.3 | 448.77 | 25.72 | 4.33 | 1.632 | 8.869 | 0 |

Notes: the AMS5915-0100-D clips below zero; if a sensor's zero is negative its <name>_floor count in step_summary.csv is high and its zero SD reads low. Ripple f is only valid if the sample rate is ≥ 10× f (see step_summary.csv sample_hz).