# T3 results: pump duty sweep (0.9 % saline, room temperature)

Runs: 20261207_T3_sweep_r1  |  V_supply = 7.8 V  |  V_eff = duty/100 × V_supply  |  Ref duty = V_eff / 7.8 V (gravimetric supply)

## Simultaneous dP channels (all read in every sample row)

| Run | Channel | Role | Worst valid share | Zero (Pa) | Max shift with pump (Pa) | Sample rate (Hz) | Row read (ms, mean / max) |
|---|---|---|---|---|---|---|---|
| 20261207_T3_sweep_r1 | chip1 | chip | 100.0% | 4.3 | +1188.5 | 200 | 1.29 / 4.05 |
| 20261207_T3_sweep_r1 | chip2 | open | 100.0% | -32.4 | +0.7 | 200 | 1.29 / 4.05 |

An open-port sensor should stay at its zero (shift within a few Pa); a chip sensor's shift is its chip ΔP.

## Zeros (pump off; ΔP = chip ΔP from the sensor across the chip)

| Run | Flow zero (µL/min) | ΔP zero (Pa) | ΔP zero drift (Pa) |
|---|---|---|---|
| 20261207_T3_sweep_r1 | 0.86 | 4.29 | 5.00 |

## Pump model: Q = a·V_eff + b (pooled over runs)

| Duty range | a (µL/min per V) | b (µL/min) | R² | Residual SD (µL/min) | Max |resid| | n | Run-to-run SD of a |
|---|---|---|---|---|---|---|---|
| 15-38 % ref (1.17-2.96 V) | 583.54 | -197.3 | 0.95601 | 54.48 | 18.0 % | 28 | – |
| 15-27 % ref (1.17-2.11 V) | 598.97 | -221.5 | 0.90368 | 57.34 | 18.2 % | 25 | – |
| 6.5-14 % ref (0.51-1.09 V) | 541.86 | -158.3 | 0.89459 | 35.75 | 50.3 % | 16 | – |

Stall: highest V_eff with no flow = 0.429 V (ref duty 5.5 %); lowest running V_eff = 0.468 V (ref duty 6.0 %).

## Flow sensor vs gravimetric (same effective voltage)

| V_eff (V) | Ref duty | Gravimetric (µL/min) | Sensor (µL/min) | Error | Within ±5 %? |
|---|---|---|---|---|---|
| 2.960 | 37.949 % | 1546.0 | 1503.0 | -2.8 % | yes |
| 2.500 | 32.051 % | 1304.1 | 1263.2 | -3.1 % | yes |
| 2.000 | 25.641 % | 946.4 | 961.1 | +1.6 % | yes |
| 1.500 | 19.231 % | 654.4 | 664.4 | +1.5 % | yes |
| 1.250 | 16.026 % | 534.9 | 587.9 | +9.9 % | **NO** |
| 1.100 | 14.103 % | 407.7 | 484.0 | +18.7 % | **NO** |

Sensor = 0.8989 × gravimetric + 102.55 µL/min (R² 0.99849). Gain ≠ 1 or offset ≠ 0 shows sensor error or a loop difference (gravimetric was open outlet).

## Workbook T3 rows (closest duty point to each target; ΔP = chip ΔP, zero-corrected)

| Target | V_eff (V) | Ref duty | Q mean | Q SD | Within ±5 %? | ΔP − zero | ΔP SD | Fluid T | Ripple f (Hz) | Ripple A (FFT) | A (max−min) | Air samples |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 165 | 0.624 | 8.0 % | 183.3 | 125.83 | no | 93.9 | 53.68 | 26.21 | 0.67 | 0.816 | 2.932 | 0 |
| 250 | 0.819 | 10.5 % | 243.1 | 192.50 | yes | 148.4 | 75.89 | 26.00 | 0.67 | 0.722 | 4.558 | 0 |
| 500 | 1.287 | 16.5 % | 495.9 | 575.21 | yes | 326.3 | 163.87 | 25.63 | 1.33 | 1.008 | 6.438 | 0 |
| 1000 | 1.989 | 25.5 % | 964.3 | 1176.19 | yes | 649.0 | 296.76 | 25.28 | 2.67 | 1.184 | 7.046 | 0 |
| 1500 | 2.964 | 38.0 % | 1504.8 | 2597.05 | yes | 1188.5 | 440.55 | 25.09 | 4.33 | 1.547 | 9.633 | 0 |

Notes: the AMS5915-0100-D clips below zero; if a sensor's zero is negative its <name>_floor count in step_summary.csv is high and its zero SD reads low. Ripple f is only valid if the sample rate is ≥ 10× f (see step_summary.csv sample_hz).