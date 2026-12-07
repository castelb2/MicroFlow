# MicroFlow (µ-Flow) Payload — Code Architecture (Proposal, rev C)

Status: **design proposal, no code yet.** Lean SE phase: **Phase 1→2 (software
requirements and architecture), heading to Gate 1 (SRR).**
Sources: TEDP (Coathup 2026, final), `Microflow2_bench_test_matrix_2026-12-01.xlsx`,
`Lean_Systems_Engineering_Framework.md`.

**Rev C (2026-12-03), decisions by Bryan:**
* **Fluid: 0.9 % saline only.** Blood and mucus modes are deferred (SW-04, SW-05, T3b, flight_blood/mucus configs).
* **#1 benchmark: characterize flow at room temperature** (T3 with a gravimetric reference).
* **Bench data cut line moves to 2026-12-07.**
* **Pi 4 Model B. Flow sensor: Sensirion SLF3S-1300F** (for now).
* **Heater and thermocouple ADC: stretch goal** (T5, C09).

Rev B applied the Lean SE framework to rev A. Step 1 questioned the
requirements, and Step 2 deleted or merged 16 of 58 proposed items (logged in
§9 and in `DELETE_LOG.md`). Automation (Step 5) is held back until Phase 4.

---

## 0. Assumptions and open decisions (two-way doors unless marked)

| # | Decision | Default taken | Owner |
|---|----------|---------------|-------|
| D1 | Flight computer | **Decided:** Raspberry Pi 4 Model B, systems **A** and **B**, one codebase, system chosen by config | Bryan |
| D2 | Languages | Python on the Pi; MATLAB kept for the T7 tracker and the FFT/PSD vibration scripts | Bryan / Eveliina |
| D3 | ITO heater | **Decided: stretch goal**, bench only (T5); not in flight config (TEDP: no heat source in flight; one-way door) | Bryan |
| D4 | Flow sensor model | **Decided: SLF3S-1300F for now.** The driver reads the model and scale factor from config, so the 0600F/4000B can be swapped in without code changes. See risk R1. | Bryan |
| D5 | ADXL355 bus | SPI (the PMDZ board is SPI); the TEDP says all I²C | Bryan |
| D6 | Thermocouple reader (T5) | **Decided: the ADC Bryan has, as a stretch goal.** Its driver is written only after the core tests pass. | Bryan |
| D8 | Test fluid | **Decided: 0.9 % saline.** Workbook Inputs: density +6.4 kg/m³, viscosity × 1.02 (approximate; weighing a known volume is better, and T3's gravimetric runs give it for free) | Bryan |
| D7 | Bench numbers source of truth | **The bench-matrix workbook.** Python produces only its yellow input cells (means, SDs, times); the workbook keeps computing gain, R_hyd, τw, etc. | Bryan |

---

## 1. Step 1 — Requirement interrogation (results)

Only the requirements that drive the software are listed. Full matrix:
`docs/requirements.md`.

| ID | Requirement (shall) | Owner | Origin | Interrogation result | Verify |
|----|---------------------|-------|--------|----------------------|--------|
| SW-01 | Log flow, ΔP, fluid T, accel (ADXL355 + BNO055), baro, pump command, all on one time base | Bryan | TEDP §7, §10 | Keep | T: C-tests, I01 |
| SW-02 | Record chip video at **10 fps**, frames timestamped on the same time base | Bryan | TEDP §7 | Keep 10 fps. **1080p questioned:** at 35–45 µm beads, check whether 720p resolves them, which halves storage and CPU. Decide in C09. | T: C09, I01 |
| SW-03 | Drive the pump to a flow setpoint within ±5 % | Bryan | Matrix (sensor accuracy) | Keep | T: C07, T3, T4 |
| SW-04 | ~~Blood mode: 250 µL/min with 1–2 Hz pulse~~ | Melanie / Bryan | TEDP §8.1 | **Deferred (rev C)**: saline only for now. `pump_control` keeps the sine waveform, so nothing blocks it later. | — |
| SW-05 | ~~Mucus mode: 5 µL/min~~ | Melanie / Bryan | TEDP §8.1 | **Deferred (rev C).** Still flagged: below the pump stall point and the sensor's useful range. | — |
| SW-13 | **Measure flow with the SLF3S-1300F against a gravimetric reference at room temperature, 150–1700 µL/min, with stated error per setpoint** | Bryan | Rev C, benchmark #1 | Keep. Errors stay ≤ 5 % unless the sensor's low-flow spec says otherwise, in which case use a correction curve (R1). | T: C02, T3 |
| SW-06 | Run autonomously from power-on for ≥ 75 min, with no screen or network | Bryan | TEDP §10.5 | Keep | D: I02 |
| SW-07 | Shut down safely (pump off, files closed) on fault or low storage | Bryan | TEDP §14, P6 | Keep. Simplified: no fault recovery, go straight to SAFE. | T: unit + I02 |
| SW-08 | Identify clean µg windows: all axes < ±0.005 g for ≥ 4 s | Eveliina | TEDP §7 success criterion | Keep, **post-flight only.** Live detection is deleted: the flight program records continuously and never acts on phase, so live detection would add risk and no value. | A: post-flight script on I02 data |
| SW-09 | ADXL355 noise ≤ 1 mg at rest | Bryan | TEDP goal ±0.001 g | Keep | T: C05, T6 |
| SW-10 | ΔP zero noise ≤ 1.7 Pa | Bryan | Matrix Inputs ("my pick") | Keep. The number is an owned pick, so it can be relaxed if the paper allows. | T: C03, T1 |
| SW-11 | Heater holds 37 ± 0.5 °C; hard cutoff at 45 °C | Bryan | Matrix T5 safety | Keep, bench only | T: C10, T5 |
| SW-12 | Bench runs named `YYYYMMDD_T#_setpoint_rN` and logged one line per run | Bryan | Matrix instructions | Keep | I: inspection |

---

## 2. Folder layout (after Step 2 deletion and Step 3 simplification)

```
MicroFlow/
├── README.md                  Install, run a component/bench test, run flight, copy data off (rsync line)
├── DELETE_LOG.md              Lean SE deletion log (+ "added back" column)
├── pyproject.toml             Dependencies: smbus2, spidev, gpiozero, numpy, scipy, opencv, pyyaml, pytest
│
├── config/                    ── every number lives here, once ──
│   ├── system_A.yaml            Pins, bus addresses, sensor model/scale, calibration file paths
│   ├── system_B.yaml
│   ├── flight_saline.yaml       Constant flow, rates, camera settings (blood/mucus deferred)
│   ├── bench.yaml               T1–T7 setpoints, durations, limits; fluid = saline (one file, not seven)
│   └── calibration/             pump_curve_A/B.csv (C07), flow_correction_A/B.csv (T3 gravimetric)
│
├── microflow/                 ── Python package that runs on the Pi ──
│   ├── config.py                Load + validate YAML; merge system + mode
│   ├── run.py                   Run folder, metadata.json, run_log.csv, CSV writers with timestamps (monotonic ns + UTC), fsync
│   ├── safety.py                Limits (45 °C, stall, air-in-line, disk), go to SAFE
│   ├── drivers/
│   │   ├── base.py              Common interface: open / read / close / self_test
│   │   ├── flow_slf3s.py        Flow, temperature, air-in-line flag (I²C)
│   │   ├── dp_ams5915.py        Differential pressure (I²C)
│   │   ├── imu_bno055.py        Accel/gyro (I²C)
│   │   ├── accel_adxl355.py     High-resolution accel (SPI)
│   │   ├── baro_bmp388.py       Pressure, temperature (I²C)
│   │   ├── pump_tb6612.py       PWM + direction
│   │   ├── camera.py            UVC microscope + LED backlight (GPIO), frame timestamps
│   │   ├── heater.py            ITO heater PWM + 45 °C cutoff (bench only)
│   │   └── sim.py               Simulated versions of all of the above (laptop runs, unit tests)
│   ├── sensor_hub.py            Fixed-rate polling of all sensors → CSV; counts missed deadlines
│   ├── video.py                 Video recording in its own process, segmented files
│   ├── pump_control.py          Waveforms (constant, sine, step) + pump curve + optional flow feedback + stall detect
│   ├── heater_pid.py            PID to 37 °C (bench only)
│   └── flight.py                State machine BOOT → SELF_TEST → PRIME → RUN → SAFE; systemd entry point
│
├── analysis/                  ── laptop side, reads run folders ──
│   ├── reduce.py                Mean/SD/min/max per event-marked window → the matrix's yellow cells (all tests)
│   ├── ripple.py                FFT fundamental f and amplitude A (T3, T3b)
│   └── microgravity.py          Clean µg windows (SW-08), PSD
│
├── tests/
│   ├── unit/                  pytest with drivers/sim.py: config, run folder, safety, waveforms, reduce, ripple, microgravity
│   ├── components/            c01 … c09 (§4)
│   ├── bench/                 t1 … t7 + t3b acquire scripts, common.py (prompts, sync tap, 60 s pump-off) (§5)
│   └── integration/           i01_pump_camera_sensors.py, i02_flight_rehearsal.py (§6)
│
├── matlab/                    Existing tracker (T7, post-flight) and vibration FFT/PSD scripts
├── deploy/
│   ├── setup_pi.sh            Enable I²C/SPI, set /boot/config.txt, install package, set system A/B
│   └── microflow.service      systemd unit → flight.py at boot
│
└── docs/                      ── the 6 Lean SE living artifacts, nothing more ──
    ├── ARCHITECTURE.md          This file
    ├── mission.md               1. Mission + success criteria (from TEDP)
    ├── requirements.md          2+6. Requirements matrix with owner, method, result (= verification matrix)
    ├── budgets.md               4. CPU, storage, data rate, battery time, with margin
    ├── risks.md                 5. Risk register 5×5
    ├── icd.md                   Pin map, addresses, CSV columns and units (PDR output)
    ├── lessons_learned.md       6.
    └── procedures/              Operator runbooks: bench, integration, flight day
```

(The 3. Deletion log is `DELETE_LOG.md` at the root.)

---

## 3. Diagrams

### 3.1 Layers: who calls whom

Tests and the flight program are the same kind of application on top of the same
drivers, so the bench tests exercise the code that flies ("test like you fly").

```mermaid
flowchart TB
    subgraph APP["Applications"]
        CT["tests/components/c01–c09"]
        BT["tests/bench/t1–t7, t3b"]
        IT["tests/integration/i01, i02"]
        FL["microflow/flight.py"]
    end
    subgraph SVC["Services"]
        SH["sensor_hub"]; VID["video"]; PCt["pump_control"]; HP["heater_pid"]
    end
    subgraph CORE["Core"]
        CFG["config"]; RUN["run (files + time)"]; SAF["safety"]
    end
    subgraph DRV["drivers/ (real, or sim.py)"]
        D1["flow_slf3s"]; D2["dp_ams5915"]; D3["imu_bno055"]; D4["accel_adxl355"]
        D5["baro_bmp388"]; D6["pump_tb6612"]; D7["camera (+LED)"]; D8["heater"]
    end
    APP --> SVC --> DRV
    APP --> CORE
    SVC --> CORE
    RUNF[("run folder")]
    CORE --> RUNF
    RUNF --> AN["analysis/ (laptop)"] --> XL["bench matrix .xlsx"]
    RUNF --> ML["matlab/"]
```

### 3.2 Hardware ↔ driver map (system A shown; B identical)

```mermaid
flowchart LR
    BAT["7.4 V LiPo"] --> KS["Kill switch"]
    KS --> BUCK["Buck 5 V"] --> PI["Raspberry Pi 4"]
    KS --> TB["TB6612"] --> PUMP["Peristaltic pump"]
    PI -- "GPIO PWM/DIR · pump_tb6612.py" --> TB
    PI -- "I²C · flow_slf3s.py" --> FLOW["SLF3S flow"]
    PI -- "I²C · dp_ams5915.py" --> DP["AMS5915 ΔP"]
    PI -- "I²C · imu_bno055.py" --> IMU["BNO055"]
    PI -- "I²C · baro_bmp388.py" --> BARO["BMP388"]
    PI -- "SPI · accel_adxl355.py" --> ADXL["ADXL355"]
    PI -- "USB + GPIO · camera.py" --> CAM["Microscope + LED"]
    PI -. "GPIO PWM · heater.py (bench)" .-> HTR["ITO heater"]
```

### 3.3 Data flow for any run

```mermaid
flowchart LR
    SEN["Sensors"] --> SH["sensor_hub"] --> RF
    CAM["Camera"] --> V["video (own process)"] --> RF
    SH --> SAF["safety"] -->|fault → SAFE| RF
    SH -->|flow feedback| PC["pump_control"] --> PUMP["Pump"]
    PC --> RF
    OP["Operator prompts / sync tap"] --> RF
    RF[("data/YYYYMMDD_T#_setpoint_rN/<br/>flow · dp · imu · adxl · baro · pump .csv<br/>events.csv · frames.csv · video · metadata.json")]
    RF --> R["analysis/reduce.py"] --> XL["matrix yellow cells → workbook computes the rest"]
    RF --> MG["analysis/microgravity.py"]
    RF --> MAT["matlab tracker / PSD"]
```

Every run folder has the same files and columns (`docs/icd.md`), whether a
component test, a bench test, I01 or the flight wrote it. This is why one
`reduce.py` replaces seven per-test analysis scripts.

### 3.4 Flight state machine (`microflow/flight.py`)

```mermaid
stateDiagram-v2
    [*] --> BOOT: kill switch on
    BOOT --> SELF_TEST: config loaded (system A/B, blood/mucus)
    SELF_TEST --> SAFE: a part fails its self_test()
    SELF_TEST --> PRIME: all parts OK
    PRIME --> RUN: flow steady ±5 % and air-in-line clear (or prime timeout → RUN with flag)
    RUN --> RUN: record continuously (sensors + video segments)
    RUN --> SAFE: fault / disk low / stop
    SAFE --> [*]: pump off, files closed, fsync
```

The flight program does not react to gravity phase. µg windows are found
afterwards (SW-08).

### 3.5 Verification ladder and Lean SE gates

```mermaid
flowchart BT
    U["Unit tests (laptop, sim)"] --> C["Component tests C01–C09"]
    C --> B["Bench tests T1–T7, T3b"]
    B --> I1["I01 pump + camera + sensors"]
    I1 --> I2["I02 flight rehearsal"]
    I2 --> F["Flight"]
    G1{{"Gate 1 SRR: this document + requirements.md"}} -.-> U
    G3{{"Gate 3 TRR: before bench tests"}} -.-> B
    G4{{"Gate 4 FRR: I02 passed, verification matrix complete"}} -.-> F
```

---

## 4. Component tests (`tests/components/`)

Each script finds the part, runs it, compares against a limit from config,
prints PASS/FAIL and saves a run folder.
Usage: `python -m tests.components.c02_flow --system A`.

| ID | Script | Part | Checks | Pass | Req |
|----|--------|------|--------|------|-----|
| C01 | `c01_bus_scan.py` | I²C + SPI | Every expected address/ID answers | All found | SW-01 |
| C02 | `c02_flow.py` | SLF3S | ID; 60 s still fluid: offset, noise, air flag; achieved rate | Flag clear | SW-01, SW-03 |
| C03 | `c03_dp.py` | AMS5915 × 2 (`chip1`, `chip2`), read together | 120 s zero mean/SD; status bits; rows with both read | SD ≤ 1.7 Pa | SW-10 |
| C04 | `c04_imu.py` | BNO055 | ID; 60 s rest: \|a\| ≈ 1 g; gyro bias | \|a\| = 1 ± 0.05 g | SW-01 |
| C05 | `c05_adxl355.py` | ADXL355 | ID, ±2 g; 60 s rest per-axis mean/SD; achieved rate | SD ≤ 1 mg | SW-09 |
| C06 | `c06_baro.py` | BMP388 | ID; 60 s plausible P, T | In room range | SW-01 |
| C07 | `c07_pump.py` | TB6612 + pump | Duty steps 0→100 %, flow at each → `pump_curve_X.csv`; stall duty | Monotonic; stall recorded | SW-03, SW-05 |
| C08 | `c08_camera.py` | Microscope + LED | 60 s at 10 fps (1080p and 720p): dropped frames, timestamp jitter, MB/min; LED on/off changes brightness | ≤ 1 % drops | SW-02 |
| C09 *(stretch)* | `c09_heater.py` | Heater + thermocouples via ADC | Short low-duty pulse; temperature rises; cutoff trips at a test limit | Cutoff works | SW-11 |

---

## 5. Bench tests (`tests/bench/`)

One acquire script per test runs on the Pi. It drives the hardware, shows the
operator prompts (manometer heads, orientations, weighing) and writes events that
mark each window. `analysis/reduce.py` then takes mean/SD/min/max over those
windows and prints the yellow cells for that test's matrix sheet. **The workbook
already computes every white cell**, so those calculations are not written again.

| Test | Script | Acquire | Yellow cells produced by reduce.py |
|------|--------|---------|------------------------------------|
| T1 ΔP sensor | `t1_dp.py` | 120 s zero; prompts 5/10/20/50/90 mm up then down, 30 s each | Zero mean/SD; up/down mean/SD per head |
| T2 Geometry | — **(deleted)** | Microscope measurements typed straight into the T2 sheet | — |
| **T3 Flow sweep — benchmark #1** | `t3_sweep.py` | 10 s fast burst; 150→1700→150 µL/min; settle 60 s, log 120 s, closed loop to ±5 %; 60 s pump-off at both ends; gravimetric start/stop marks Q mean/SD, ΔP mean/SD, ΔP zero, fluid T, ripple f and A (`ripple.py`), air flag; sensor mean during each collection. **Gravimetric runs are required in rev C, not optional:** they are the only flow reference for the 1300F. 3 repeats at every setpoint; produces `flow_correction_X.csv`. |
| ~~T3b Pulsatile~~ *(deferred, rev C)* | `t3b_pulse.py` | 250 µL/min + 1 Hz and 2 Hz sine, 120 s each | Commanded vs measured f and A in flow and ΔP |
| T4 Baseline | `t4_baseline.py` | 5 starts × {150, 250}: 30 s off, start, 5 min | Time to ±5 %, 5 min mean/SD, first/last 30 s, stall Y/N |
| T5 Heater *(stretch)* | `t5_heater.py` | Flow 150; PID to 37 °C; 15 min hold; 45 °C cutoff; 1 Hz | Time to 37 ± 0.5 °C, hold min/max, outlet T, mean duty |
| T6 Inertial/env | `t6_inertial.py` | System B; 10 min rest; 6 orientation prompts × 1 min; 10 min BMP388 beside a reference | Per-axis mean (g)/SD (mg) for ADXL355 and BNO055; up/down means; BMP388 means |
| T7 Tracers | `t7_video.py` | 60 s video at 150 and 500 µL/min, with frame timestamps | Measured Q and T; video file name → MATLAB tracker gives tracks, speed, SD |

---

## 6. Integration tests (`tests/integration/`)

| ID | Script | What | Pass | Req |
|----|--------|------|------|-----|
| **I01** | `i01_pump_camera_sensors.py` | 20 min, one system, everything on: pump in flight waveform, camera at flight settings with LED, all sensors at flight rates, using the real `sensor_hub` + `video` + `pump_control`. A mid-run tap checks sync. | Missed deadlines < 1 %; dropped frames ≤ 1 %; tap in ADXL355 and video agree within 1 frame (100 ms); flow ±5 %; CPU < 70 %; SoC < 75 °C; zero I²C errors; data rate within `budgets.md` | SW-01–03 |
| **I02** | `i02_flight_rehearsal.py` | Starts `flight.py` through systemd, exactly as at power-on, on battery for 75 min. Parabolas are done by hand, or an ADXL355 sim profile (1 g / 1.8 g / 0 g) is fed in. | Reaches RUN; SAFE on stop and on an injected fault; files readable; `microgravity.py` finds the µg windows; battery ≥ 20 % left | SW-06–08 |

```mermaid
sequenceDiagram
    participant Op as Operator
    participant T as i01 script
    participant SH as sensor_hub
    participant V as video
    participant P as pump_control
    Op->>T: start --system A --mode blood
    T->>SH: start (flight rates)
    T->>V: start (own process)
    T->>P: flight waveform
    Op->>T: tap payload (sync)
    loop 20 min
        SH-->>T: samples, missed deadlines
        V-->>T: frame timestamps, drops
        P-->>T: flow error
    end
    T->>P: stop
    T->>V: stop
    T->>Op: PASS/FAIL per criterion + run folder
```

---

## 7. Budgets (margins tracked, P6) — filled in by C08, C11-equivalent checks in I01

| Budget | Need | Have | Margin | Measured by |
|--------|------|------|--------|-------------|
| Run time on battery | 75 min | TBD | ≥ 20 % | I02 |
| Storage per system | video + CSV × 75 min | SD card size | ≥ 2× | C08 (MB/min) × 75 |
| CPU (Pi 4) | camera + sensors | 4 cores | < 70 % | I01 |
| Sensor rates | ADXL355 ≥ 100 Hz; flow/ΔP ≥ 10 × ripple f | TBD | — | C02, C05, T3 burst |

---

## 8. Steps 4–5: speed and automation (deliberately later)

* **Step 4, accelerate (Phase 3):** `drivers/sim.py` lets the whole stack run on a laptop, so most bugs are found without the hardware. Track the time from code change to bench data.
* **Step 5, automate (Phase 4 only, once stable):** CI running the unit tests on push; `export_to_matrix.py` writing yellow cells straight into the workbook; scripted pre-flight GO/NO-GO. These are listed so they aren't forgotten, and **not built now.**

---

## 9. Step 2 — Deletion review (rev A → rev B)

Also recorded in `DELETE_LOG.md`. 16 of 58 rev A items were deleted or merged
(28 %). Items marked ↩ are expected to come back. Re-check after Gate 3: P3 asks
that about 10 % come back, and if none do, the deletion wasn't deep enough.

| Item (rev A) | Function | What breaks if deleted? | Decision | Added back? |
|--------------|----------|-------------------------|----------|-------------|
| `core/clock.py` | Time base | Nothing; timestamps written by the run writer | Merge → `run.py` | |
| `core/scheduler.py` | Fixed-rate loop | Nothing; only `sensor_hub` uses it | Merge → `sensor_hub.py` | |
| `core/events.py` | Event log | Nothing; it is one more CSV | Merge → `run.py` | |
| `drivers/led_backlight.py` | LED on/off | Nothing; LED only exists for the camera | Merge → `camera.py` | |
| `drivers/sim/` (10 files) | Simulation | Nothing; one file is enough | Merge → `sim.py` | |
| `drivers/thermocouple.py` | T5 temperatures | Only T5; D6 uses an external logger | Delete | ↩ if amplifier fitted |
| `flight/phase_detector.py` (live) | Live µg labels | Nothing; flight never acts on it (SW-08) | Delete | |
| `analysis/fluid_props.py` | ρ(T), μ(T) | Nothing for bench; workbook computes it | Delete | ↩ likely, post-flight shear |
| `analysis/geometry.py` | τw, v̄ | Same as above | Delete | ↩ likely, CFD comparison |
| `analysis/stats.py` | Mean/SD | Nothing | Merge → `reduce.py` | |
| `t1…t7_analyze.py` (7 files) | Per-test numbers | Nothing; one window-based `reduce.py` covers all | Merge → `reduce.py` | |
| `t2_enter.py`, `t2_analyze.py` | Geometry entry | Nothing; no sensors, typed in the sheet | Delete | |
| `t3_gravimetric.py` | Weighing | Nothing; manual, typed in the sheet; acquire script only marks times | Delete | |
| `c08_led.py`, `c11_storage_clock.py` | LED, disk | Covered by C08 camera and I01 | Merge | |
| `tools/preflight_check.py`, `tools/pull_data.sh`, `tools/export_to_matrix.py` | Ops helpers | Preflight = flight SELF_TEST state; rsync is one README line; export is Step 5 automation | Delete / defer | ↩ export in Phase 4 |
| `CHANGELOG.md`, `deploy/boot_config.txt`, `matlab/io/`, separate per-test YAMLs | Docs/config | Git log + tags; merged into `setup_pi.sh`, `bench.yaml` | Delete / merge | |

---

### Rev C deletion review

| Item | Decision | Added back? |
|------|----------|-------------|
| `flight_blood.yaml`, `flight_mucus.yaml` | Replaced by `flight_saline.yaml` | ↩ expected later |
| SW-04, SW-05, T3b | Deferred | ↩ expected later |
| C09, T5, heater/ADC drivers | Moved to stretch | ↩ if time allows |

## 10. Priorities to 2026-12-07 (fastest path to the flow benchmark, P5)

| # | Deliverable | Gives |
|---|-------------|-------|
| 1 | `config.py`, `run.py`, `drivers/base.py`, `sim.py`, unit tests | Everything runs on a laptop |
| 2 | `flow_slf3s.py` (1300F) + **C02**; `pump_tb6612.py` + **C07** pump curve | Flow can be read and set |
| 3 | `dp_ams5915.py` + **C03**, `reduce.py`, `ripple.py` | ΔP and analysis |
| 4 | **T3 flow sweep + gravimetric** → **benchmark #1** | Flow characterization at room temperature |
| 5 | **T1** ΔP check, **T4** baseline, **T2** (typed in the sheet) | Rest of priority 1–2 |
| 6 | ADXL355/BNO055/BMP388 drivers + C04–C06 → **T6** (system B, can run in parallel) | Inertial benchmarks |
| 7 | `camera.py` + C08 → **T7**, then `sensor_hub`, `video` → **I01** | Pump + camera + sensors together |
| 8 | `flight.py` (saline) + systemd → **I02** → Gate 4 | Flight program |
| Stretch | ADC driver + C09 → **T5** heater | |

## 11. Risks (top items; full register in `docs/risks.md`)

| ID | Risk | L × C | Mitigation |
|----|------|-------|------------|
| R1 | The SLF3S-1300F is a high-range part, so 150–1700 µL/min sits at the bottom of its range, where its zero offset can be a large share of the reading | 4 × 4 | C02 measures the zero offset with flow stopped; T3 gravimetric gives a correction curve; check the datasheet's low-flow accuracy before T3 |
| R2 | The pump stalls near 150 µL/min | 3 × 3 | C07 finds the stall duty; T4 measures repeatability |
| R3 | Saline density/viscosity are approximate | 2 × 2 | Gravimetric runs give density from mass of a timed volume |
| R4 | AMS5915-0100-D takes pressure on port 1, which is rated for dry gas only (datasheet spec notes 7–8). Both sensors were wetted with saline on 2026-12-06. The loop protects the sensors with an air column, which can move or break up under cabin pressure changes (about 20 % of column length per 800→1013 hPa) and in microgravity. | 4 × 4 | Bench: short, equal air lines, sensor above the tap, port 1 pointing down, horizontal air/saline interface (`docs/procedures/C03b_AMS_check.md` §7); C03b sweep after each wetting. Flight: replace with **AMS 5915-0100-D-I** (pressure on liquid-tolerant port 2), so no air column is needed. |
| R5 | g-loading in flight (0–1.8 g) changes the head of any vertical liquid-filled run between a tap and its sensor: ρ·a·Δz ≈ 0–177 Pa per cm. It also shifts the sensor zero if the sensor is orientation sensitive (not given in the datasheet). | 3 × 4 | Keep tap-to-sensor liquid runs horizontal in the aircraft frame; log accelerometer with dP; C03b orientation zero test to measure sensor g-sensitivity. |
