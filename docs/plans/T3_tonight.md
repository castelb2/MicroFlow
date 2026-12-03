# Plan: current state → T3 results (tonight)

Lean SE scope cut: tonight needs only the flow sensor, the ΔP sensor, the pump, a run writer, the T3 script and its reduction. Everything else waits.

**Critical path ≈ 6.5 h:** A 15 min → (B 30 min ∥ C 2 h) → D 30 min → E 3–3.5 h → F 30 min.

## A. Unblock (Bryan, 15 min, now)
| # | Step | Done when |
|---|------|-----------|
| A1 | Pump type: DC motor through the TB6612 (PWM) or a stepper? Which GPIO pins? | Answer sent |
| A2 | Is there an open outlet branch to a vial for weighing? What is the balance resolution? (150 µL/min × 120 s ≈ 0.30 g, so 1 mg resolution is needed for ~0.3 %) | Answer sent |
| A3 | Use git on the Pi (Linux), not on Windows. The PowerShell git problem doesn't block tonight. | — |

## B. Pi ready (Bryan, 30 min, in parallel with C)
| # | Step | Done when |
|---|------|-----------|
| B1 | Enable I²C: `sudo raspi-config nonint do_i2c 0`; add `dtparam=i2c_arm_baudrate=400000` to `/boot/firmware/config.txt`; reboot | — |
| B2 | `sudo apt install -y git i2c-tools python3-venv`; clone the repo; check out the branch | — |
| B3 | Wire: SLF3S-1300F on **3.3 V** (3.2–3.8 V only) + SDA/SCL/GND; AMS5915 on its rated supply + SDA/SCL/GND; TB6612 PWM/IN1/IN2/STBY to GPIO, VM from the battery or bench supply, pump on A01/A02 | — |
| B4 | `i2cdetect -y 1` | **Checkpoint 1:** 0x08 (flow) and 0x28 (ΔP) visible |

## C. Code (Claude, ~2 h, tested on simulated sensors, pushed in small commits)
| # | Deliverable |
|---|-------------|
| C1 | `pyproject.toml`, `config/system_A.yaml`, `config/bench.yaml` (T3 section, saline), `microflow/config.py`, `microflow/run.py` (run folder, timestamped CSVs, events, run_log) |
| C2 | Drivers + simulated versions: `flow_slf3s.py` (1300F: water mode, scale factor from config, temperature, air-in-line flag), `dp_ams5915.py`, `pump_tb6612.py` |
| C3 | Component tests: `c01_bus_scan`, `c02_flow` (60 s zero, flag), `c03_dp` (120 s zero), `c07_pump` (quick duty sweep → stall duty + rough curve) |
| C4 | `tests/bench/t3_sweep.py`: prompts (prime, level, sync tap) → 60 s pump-off ΔP zero → 10 s fast burst → for each target 150, 250, 500, 1000, 1700, 1700, 1000, 500, 250, 150: find the duty that gives sensor ±5 %, then **hold duty fixed** (so the controller adds no ripple), settle 60 s, log 120 s, mark gravimetric start/stop on ENTER → 60 s pump-off. `--resume-at N` restarts at any step after a crash; `--quick` runs the same flow with 10 s windows for a rehearsal |
| C5 | `analysis/reduce.py` + `ripple.py`: one row per step in the T3 sheet's column order (Q mean/SD, ΔP mean/SD, zero, fluid T, f, A, air flag) and the gravimetric table's "sensor mean during collection" |
| C6 | Unit tests on the simulated sensors; push |

## D. Hardware check (Bryan, 30 min)
| # | Step | Done when |
|---|------|-----------|
| D1 | `git pull`; run c01, c02, c03, c07 | **Checkpoint 2:** outputs sent; flow zero offset, ΔP zero, pump stall duty known |
| D2 | `t3_sweep.py --quick` on the primed loop (~15 min) | **Checkpoint 3 (TRR):** a complete run folder that `reduce.py` reads |

## E. T3 run (Bryan, 3–3.5 h)
| # | Step |
|---|------|
| E1 | Prime until no bubbles and the air flag is clear; bubble level on the chip; taps at the same height; tap the payload once to mark sync |
| E2 | `t3_sweep.py --system A`; follow the prompts; write each run in the workbook Run log |
| E3 | Gravimetric: capped vial, weigh empty, press ENTER at start and stop of a 120 s collection, weigh full; 3 repeats at each target (if short on time: 3× only at 150 and 1700, as in the original matrix, saving ~25 min) |
| E4 | If a leak, bubble, stall or flag occurs: stop, note it, don't change the plumbing, use `--resume-at` |

## F. Results (Bryan + Claude, 30 min)
| # | Step |
|---|------|
| F1 | `python -m analysis.reduce data/<run>` → paste the yellow cells into the T3 sheet; Inputs: density +6.4 kg/m³, viscosity × 1.02 (saline) |
| F2 | Check: fit R², sensor vs gravimetric error per target, up − down hysteresis |
| F3 | Copy raw data to the shared folder; commit the reduce output (raw data stays out of git) |

## Known risks for tonight
* **AMS5915-0100-D is one-directional:** readings below zero are clipped at the bottom count, so the pump-off zero's SD reads low. The reduce output will flag samples at the bottom count.
* **SLF3S-1300F at the bottom of its range** (risk R1): the zero offset from C02 is subtracted, and the gravimetric runs decide the real error.
* **Pump stall near 150 µL/min:** C07 finds the stall duty before T3.
