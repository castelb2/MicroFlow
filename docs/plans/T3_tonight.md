# Plan: current state → T3 results (tonight) — rev 2

Rev 2 (2026-12-03): T3 is redesigned as a **pump duty sweep** that repeats the
gravimetric test's points, run 3 times, with 0.1 % steps from 25 % down to 15 %.
The output is a model that predicts flow from pump drive voltage, plus a check of
the SLF3S-1300F against the gravimetric data.

## 1. What the existing gravimetric data says (`Payload - Parabolic Flight Pump Results.csv`)

Water, open outlet, 120 s collections, 3 repeats per point (the single 60 s row at 100 % is left out because its mass is rounded).

| Duty | Q (µL/min), mean ± SD | CV |
|------|----------------------|----|
| 100 % | 1697 ± 35 | 2.1 % |
| 80 % | 1280 ± 17 | 1.3 % |
| 60 % | 905 ± 2 | 0.2 % |
| 40 % | 566 ± 2 | 0.3 % |
| 30 % | 400 ± 1 | 0.3 % |
| 20 % | 242 ± 1 | 0.2 % |
| 15 % | 165 ± 5 | 2.7 % |
| 14.75 % | 170 ± 5 | 2.7 % |
| 14.1–14.7 % | 160–162 (flat) | ≤ 0.6 % |
| 14.0 % | 151 ± 1 | 0.5 % |
| 13.9 % | **0 (stall)** | — |

Findings:
* **15–40 % is very linear:** Q = 16.02 × duty − 77.3 µL/min, R² = 0.9996, every point within 1.3 %. The 15–25 % fine sweep sits inside this range, so a straight line is the right model there.
* **One line over 15–100 % does not fit** (errors up to 6.5 %; 19 % at 15 %). The slope rises above 40 %, so the model is piecewise: 15–40 % and 40–100 % (or a quadratic above 40 %).
* **Below 15 % the pump stops following the duty.** Flow sits flat at ~161 µL/min from 14.1 to 14.7 %, drops to 151 at 14.0 % and stalls at 13.9 %. **The lowest flow that can be set reliably is about 165 µL/min (15 %),** and the old 150 µL/min target is one 0.1 % step from stall.
* Repeats scatter more at 15 % and 100 % (CV 2–3 %) than in the middle (≤ 0.5 %).

## 2. Redesigned T3: duty sweep

**Pins (system A):** PWMA = GPIO18, AIN1 = GPIO23, AIN2 = GPIO24, STBY = GPIO22.

Each run goes **downward** like the gravimetric test, so the pump is never started from rest close to stall:

| Segment | Duty points | Count |
|---------|-------------|-------|
| Pump off (ΔP and flow zero) | 0 % for 60 s | 1 |
| Coarse, matches gravimetric | 100, 80, 60, 40, 30 % | 5 |
| **Fine** | **25.0 → 15.0 % in 0.1 % steps** | **101** |
| Near stall, matches gravimetric | 14.75, 14.7, 14.6 … 14.0, 13.9 % | 10 |
| Pump off (zero drift) | 0 % for 60 s | 1 |

At each point it sets the duty, waits for the settle time, then logs flow, flow temperature, air-in-line flag, ΔP and duty for the log time. Pump supply voltage is logged too if the ADC is wired, otherwise entered once per run. No prompts after the start, so **all 3 runs can go back to back unattended** (`--repeats 3`).

| Dwell (settle + log) | One run | Three runs |
|----------------------|---------|------------|
| 10 s + 20 s | ~60 min | ~3.0 h |
| **10 s + 30 s (default)** | **~80 min** | **~4.0 h** |
| 30 s + 60 s (closer to gravimetric) | ~3.0 h | ~9 h |

The first run also logs the step response at 100 % → 80 %, which shows whether 10 s of settling is enough.

A single 0.1 % step changes flow by about 1.6 µL/min (~0.7 %), which is smaller than the gravimetric repeat scatter at 15 %. Individual fine points won't separate cleanly, but 101 points × 3 runs pin down the line's slope and intercept tightly and show exactly where it stops being linear.

## 3. Outputs

| Output | How |
|--------|-----|
| **Pump model** `config/calibration/pump_curve_A.json` | Linear fit Q = a·V_eff + b on 15–25 % (and 15–40 %), with V_eff = duty × V_supply; slope, intercept, R², residual SD, valid range, stall duty. Also stored inverted (duty for a target flow) for `pump_control`. |
| Run-to-run repeatability | Fit per run and across all 3; SD of the slope and intercept |
| **Flow sensor vs gravimetric** | At the 16 shared duty points: 1300F mean vs gravimetric Q → error %, gain, offset (sensor accuracy, risk R1) |
| T3 workbook rows | The points closest to the old targets (165\*, 250, 500, 1000, 1700 µL/min) fill Q, ΔP, R_hyd, ripple f/A. \*150 is replaced by the lowest stable flow. |
| Plots | Q vs V_eff with fit and gravimetric points; residuals; ΔP vs Q |

## 4. Steps to results tonight

| # | Who | Step | Time |
|---|-----|------|------|
| 1 | Bryan | Answer the 3 open questions (below) | 5 min |
| 2 | Bryan | Pi: enable I²C at 400 kHz, install git/i2c-tools/venv, clone, wire 1300F (3.3 V), AMS5915, TB6612 on the pins above; `i2cdetect -y 1` shows 0x08 and 0x28 | 30 min |
| 3 | Claude | Code: config + run writer, drivers (1300F, AMS5915, TB6612) + simulators, c01/c02/c03 component tests, `t3_sweep.py`, `t3_fit.py`; unit-tested on simulators; pushed | ~2 h (in parallel with 2) |
| 4 | Bryan | `git pull`; c01, c02 (flow zero, 60 s), c03 (ΔP zero, 120 s); send outputs | 15 min |
| 5 | Bryan | `t3_sweep.py --quick` (5 s dwell, a few points) as a rehearsal | 10 min |
| 6 | Bryan | Prime, level, then `t3_sweep.py --system A --repeats 3` | ~4 h, unattended |
| 7 | Bryan + Claude | `t3_fit.py data/<runs>` → model, sensor-vs-gravimetric table, plots; paste rows into the workbook | 20 min |

## 5. Open questions

1. **PWM frequency:** what drove the pump for the gravimetric test (gpiozero software PWM at its 100 Hz default, pigpio, hardware PWM, other)? Behaviour near stall depends on PWM frequency, so the sweep should use the same one.
2. **Pump supply voltage (TB6612 VM):** bench supply or battery, and what voltage during the gravimetric test? The pump is rated 6 V max, so at 100 % duty on 7.4–8.4 V it sees more than its rating. Flow follows V_eff = duty × V_supply, so the voltage model needs V_supply recorded on every run.
3. **Dwell time:** accept the default 10 s + 30 s (~4 h for 3 runs)?

## 6. Risks
* AMS5915-0100-D only reads one direction: the pump-off zero is clipped at its bottom value, so its SD reads low.
* The SLF3S-1300F is at the bottom of its range here; the comparison against the 16 gravimetric points measures how much this matters.
* The gravimetric data was taken with an open outlet; the sweep runs in the closed loop with the chip. A peristaltic pump should barely care, but any difference shows up as an offset in the sensor-vs-gravimetric table.
