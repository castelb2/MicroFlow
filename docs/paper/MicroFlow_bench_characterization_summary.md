# MicroFlow payload: ground characterization of the pump, flow and differential-pressure chain

Source material for the AIAA SciTech paper. Bench campaign of 2026-12-07 (all times UTC), system A,
0.9 % saline at room temperature. Everything below comes from the logged data, so every number can
be traced to a run folder (see §9). Items marked **[CONFIRM]** need checking against your own notes
before they go into the paper.

Companion files in this folder:
- `MicroFlow_project_history.md`: how the design and the tests got here, the decisions made, and
  why;
- `MicroFlow_github_and_glossary.md`: how to find, update and push code and data on GitHub, and
  what every term, file and column means.

---

## 1. Summary (abstract material)

The MicroFlow payload is built for parabolic flight. A Raspberry Pi 4 drives a 3-roller peristaltic
pump through a TB6612 H-bridge and pushes 0.9 % saline around a closed loop through a PDMS
microfluidic chip. It logs a Sensirion SLF3S-1300F liquid flow sensor and two Amphenol AMS5915-0100-D
differential pressure sensors at 200 Hz. Before flight, the chain was characterized on the ground with
a set of component tests and a system test. Effective voltage (V_eff = PWM duty × supply voltage)
replaced raw duty cycle as the control variable, because it makes the results independent of the
battery state.

- **Pump curve (gravimetric, 2.96–1.1 V):** Q = 611.9·V_eff − 254.6 µL/min (R² = 0.998).
- **Low flow and stall:** the pump runs down to 0.50 V (about 95–110 µL/min) and stalls at 0.45 V,
  identically in three repeated stall searches. It restarts from rest at 0.50 V.
- **Flow sensor accuracy:** the SLF3S matched the beaker within ±3 % from 400 to 1550 µL/min, even
  though its instantaneous signal pulsates with an SD larger than the mean.
- **Chip pressure drop:** across chip 1 it rose roughly linearly with flow, to 1.28 kPa at 1.5 mL/min.
  The hydraulic resistance was 4.35 × 10¹⁰ Pa·s/m³, 1.38× the design model.
- **Two channels at once:** both pressure channels were read in every 200 Hz sample row, 100 % valid,
  with zero I²C errors while pumping. This shows one Pi can log two chips at the same time.

The closed-loop T3 sweeps were run in the short rehearsal mode (3 s of logging per step). Their
point-to-point scatter is therefore dominated by pump pulsation, and the full-length sweep remains to
be done (§6, §8).

---

## 2. System under test

| Item | Part / setting |
|---|---|
| Controller | Raspberry Pi (host PARABOLICPI; design decision D1 is a Pi 4 Model B, but the lab unit reported platform bcm2835, which Raspberry Pi OS also prints on a Pi 4 **[CONFIRM model]**), Python 3; data logger, test scripts and analysis in one repository |
| Pump | Peristaltic, 3 rollers, 1.5 mm tube, DC motor rated 3 V / 9500 rpm (unlabelled; no model number) |
| Pump driver | TB6612, PWM 100 Hz on GPIO18, AIN1/AIN2 GPIO23/24, STBY GPIO22; supply VM 7.8 V measured (battery) |
| Software limit | V_eff capped at 3.0 V (pump rating). Direction flag `reverse: true` (see §6) |
| Flow sensor | Sensirion SLF3S-1300F, I²C bus 1, 0x08; product 0x07030202, serial 0x0000000097C0E0A8; 3.3 V supply |
| dP sensors | 2 × AMS5915-0100-D (0–100 mbar differential, 14-bit, ±1 %FSO = ±100 Pa total error). Both have fixed address 0x28, so `chip1` is on a second, bit-banged I²C bus (i2c-gpio, bus 3, GPIO4/5) and `chip2` is on bus 1 |
| dP plumbing | `chip1` across chip 1: port 1 (+) on the inlet, port 2 (−) on the outlet, so it reads chip ΔP directly. `chip2`: both ports open, standing in for chip 2 of the flight payload |
| Loop | cup/reservoir → pump → SLF3S → chip 1 → pump (closed). The tubing is wider at the SLF3S fittings and narrower at the chip nozzles |
| Fluid | 0.9 % NaCl saline, density 1.005 g/mL, 25–27.5 °C (SLF3S temperature) |
| Sampling | 200 Hz combined polling: one row = flow + temperature + both dP. Row read time 1.29 ms mean, 4.5 ms max |
| Balance | Mettler Toledo, ±0.2 mg (gravimetric reference) **[CONFIRM model]** |
| Chip | PDMS chip 1; design hydraulic resistance 3.16 × 10¹⁰ Pa·s/m³ (workbook model) **[CONFIRM geometry for the paper]** |

**Control variable.** All pump set points are given as effective voltage:

V_eff = (duty / 100) × V_supply

V_supply is the TB6612 VM, measured with the pump running and passed to each test (`--vsupply`). At
another supply voltage, the duty is rescaled so V_eff stays the same.

---

## 3. Development approach (Lean Systems Engineering)

The test campaign followed a lean, test-driven flow. Each step had one pass/fail decision, and the
logs were kept so any result can be re-derived.

1. **Component tests (C-series):**
   - C01: I²C bus scan;
   - C02: flow sensor;
   - C03: dP zero and noise;
   - C07: pump at one set point;
   - C07b: stall search.
2. **Automated pretest (22 checks, GO/NO-GO)** before any system run (§4.4).
3. **Gravimetric references:** the ground truth for flow.
4. **System test T3:** the closed-loop V_eff sweep, logging flow, chip ΔP and the open dP channel at
   the same time.
5. **Analysis:** a script fits the pump model, compares the flow sensor with the gravimetric
   reference, and builds the workbook rows.

Each run writes a self-describing folder: the samples, step summaries, an event log, and metadata
(git commit, sensor IDs, configuration, supply voltage). Every script also runs on simulated
hardware, with 35 unit tests. A delete log records every removed method and why (e.g. the
duty-based reference was replaced by V_eff).

---

## 4. Procedures

### 4.1 C03: AMS5915 zero and noise (pump off, loop full and still)
- **Procedure:** 30 s at 200 Hz (6000 samples) per run. The pass limit for chip1 noise is SD ≤ 1.7 Pa.
- **Air lines:** the lines from each tap to its sensor are kept short and level. Air columns of
  different height on the two ports show up as a zero offset.

### 4.2 Pump checks (C07, C07b)
- **C07:** the pump runs at one duty for a fixed time while the SLF3S is logged. It was used to
  confirm flow direction and for a first beaker check.
- **C07b stall search:**
  - 10 s pump-off zero.
  - Going down: V_eff from 1.2 V in 0.05 V steps (5 s settle + 10 s log per step), until two steps in
    a row are stalled (below 20 µL/min).
  - Going up from rest: the pump is stopped for 3 s before each step, then V_eff rises in 0.05 V steps
    until it runs again.
  - Repeated 3 times.

### 4.3 Gravimetric reference (open outlet)
- **Setup:** saline cup → pump → SLF3S → chip → outlet tube over a beaker on the balance. Cup and
  beaker at the same height within ±2 cm. The outlet tip is fixed just above the beaker, not touching
  the liquid. The line is full and dripping before the first tare.
- **Each point:**
  1. Tare the balance.
  2. The software runs the pump for exactly 120 s at the set V_eff while logging all sensors at 200 Hz.
  3. Wait for the last drop, then type the mass.
- **Flow:** Q = m / ρ / t, with ρ = 1.005 g/mL.
- **Main range:** V_eff = 2.96, 2.5, 2.0, 1.5, 1.25, 1.1 V at VM 7.8 V.
- **Low range:** V_eff = 1.0 to 0.5 V in 0.1 V steps.
  - Each point starts with a 0.3 s kick at 1.2 V, because the pump does not reliably start from rest
    near 0.5 V.
  - The extra volume pumped during the kick, measured by the SLF3S, is subtracted from the beaker mass.

### 4.4 T3 pretest (automated GO/NO-GO, about 2 min)
Device open and identity; sample rate ≥ 100 Hz; I²C errors at rest and while pumping; fluid temperature;
flow zero; air-in-line; chip1 zero vs datasheet; flow direction; flow vs gravimetric (interpolated at
the check V_eff); chip ΔP > 0 and decreasing with flow; R_hyd consistency (CV ≤ 20 %); flow stops
within 10 s with the pump off; both dP channels valid in ≥ 99 % of rows; open channel shift ≤ 5 Pa
while pumping.

### 4.5 T3 closed-loop sweep (plan rev 3)
- **Steps:** 46 per run, descending V_eff:
  - coarse: 2.96, 2.65, 2.34 V;
  - fine: 2.11 → 1.17 V in 0.039 V steps;
  - near stall: 1.09 → 0.43 V.
- **Zeros:** pump-off zero at the start and end of each run.
- **Repeats:** 3 runs back to back at VM 7.8 V.
- **Per step, logged:**
  - flow mean and SD;
  - chip ΔP (zero-corrected), mean and SD;
  - open-channel ΔP;
  - fluid temperature;
  - ripple frequency and amplitude (FFT);
  - air samples.
- **Planned timing:** 10 s settle + 20 s log per step, 60 s zeros.
  **As run: rehearsal ("quick") mode**, 2 s settle + 3 s log per step, 5 s zeros, 240 s per run.

---

## 5. Results

### 5.1 dP sensor zero and noise (C03, pump off)

| Run | chip1 zero ± SD (Pa) | chip1 samples at/below 0 | chip2 (open) zero ± SD (Pa) | Verdict |
|---|---|---|---|---|
| C03 r1 | 1.96 ± 2.14 | 1095 / 6000 | −32.23 ± 1.06 | chip1 noise FAIL (> 1.7 Pa) |
| C03 r2 | 5.05 ± 1.09 | 12 / 6000 | −31.82 ± 1.09 | PASS |
| Pretest r3 | 0.5 ± 0.97 | 26 % | −32.4 ± 1.00 | PASS (warning: below-zero share) |
| T3 r1 / r2 / r3 | 4.3 / 4.7 / 4.4 | – | −32.4 / −32.3 / −31.8 | zero drift over a run: 5.0 / 1.6 / 17.0 Pa |

- **Both zeros are well inside the datasheet error** (±100 Pa): +0.5 to +5 Pa for chip1, −32 Pa for
  chip2.
- **Noise** is about 1 Pa SD, close to one count (0.76 Pa).
- **Effect on the SD:** the "-D" part is specified from 0 to 100 mbar. When a sensor's zero sits
  slightly negative, part of its samples fall at or below its nominal zero, which lowers the computed
  SD.

### 5.1b AMS5915 hydrostatic column sweep (C03b, 2026-12-06, before T3)
After both sensors were accidentally wetted with saline on port 1, they were rinsed with distilled
water, dried, and checked against a saline column. The dip tube was lowered 0 → 9 cm and raised
10 → 0 cm in 1 cm steps, with both sensors on one T (21 points per sensor).

| Sensor (old name) | Gain | Offset | R² | RMS residual | Worst raw error | Limit | Result |
|---|---|---|---|---|---|---|---|
| chip1 (dp_in) | 0.994 | +44 Pa | 0.990 | 30 Pa | 104 Pa | ±120 Pa | PASS |
| chip2 (dp_out) | 0.997 | +7 Pa | 0.990 | 30 Pa | 70 Pa | ±120 Pa | PASS |
| difference | 0.997 | +35.9 ± 4.0 Pa | – | – | – | – | sensors agree |

- **Gains** are within 0.6 % of 1.
- **Residuals** are common to both sensors, so they come from setting the depth by hand, not from the
  sensors.
- **The common +41 Pa offset** fits meniscus pressure in the 2.5 mm dip tube plus reading the depth at
  the meniscus.
- **Conclusion:** both sensors survived the saline exposure. Procedure and sources:
  `docs/procedures/C03b_AMS_check.md`.

### 5.2 Effective voltage and supply
Battery supplies measured during development ranged from 7.8 V (charged) down to 4.8 V (depleted). At
a fixed duty, V_eff and the flow scale with V_supply: 7.4 V vs 7.8 V is a 5 % change. All later tests
therefore set V_eff using the VM measured with the pump running.

### 5.3 Gravimetric reference, main range (run GRAV_reference_r2, VM 7.8 V, 120 s per point)

| V_eff (V) | Duty (%) | Mass (mg) | Q beaker (µL/min) | Q SLF3S mean (µL/min) | SLF3S − beaker | SLF3S SD (µL/min) | T (°C) |
|---|---|---|---|---|---|---|---|
| 2.96 | 37.95 | 3107.5 | 1546.0 | 1512.1 | −2.2 % | 2409 | 26.1 |
| 2.50 | 32.05 | 2621.3 | 1304.1 | 1302.6 | −0.1 % | 1835 | 26.7 |
| 2.00 | 25.64 | 1902.3 | 946.4 | 920.4 | −2.7 % | 1377 | 27.1 |
| 1.50 | 19.23 | 1315.3 | 654.4 | 656.5 | +0.3 % | 747 | 27.2 |
| 1.25 | 16.03 | 1075.1 | 534.9 | 545.2 | +1.9 % | 533 | 27.3 |
| 1.10 | 14.10 | 819.4 | 407.7 | 415.4 | +1.9 % | 388 | 27.4 |

- **Pump model** (beaker): Q = 611.9·V_eff − 254.6 µL/min. R² = 0.9978, residual SD 23.8 µL/min. The
  line reaches zero at 0.42 V.
- **Flow sensor accuracy:** the SLF3S is within −2.7 % … +1.9 % of the beaker at every point, with no
  air flagged and no I²C errors (24 000 samples per point).

### 5.4 Gravimetric reference, low range (run GRAV_low_r2, VM 7.8 V, 120 s, 0.3 s kick at 1.2 V)

| V_eff (V) | Mass, kick-corrected (mg) | Q beaker (µL/min) | Closed-loop SLF3S, C07b mean of 3 runs (µL/min) | Closed-loop vs beaker |
|---|---|---|---|---|
| 1.0 | 687.2 | 341.9 | 398.1 (384.5 median) | +16 % (+12 % median) |
| 0.9 | 623.5 | 310.2 | 334.3 | +8 % |
| 0.8 | 508.0 | 252.7 | 274.9 | +9 % |
| 0.7 | 315.2 | 156.8 | 186.7 | +19 % |
| 0.6 | 279.1 | 138.9 | 164.3 | +18 % |
| 0.5 | 191.0 | 95.0 | 110.3 | +16 % |

- **The SLF3S in this run is valid only for the first 92.6 s** of the 1.0 V point.
  - Over 0–90 s it read 348 µL/min against 342 µL/min in the beaker (+1.7 %).
  - Air then reached the sensor and the air-in-line flag stayed set for the rest of the run (all
    24 000 rows of points 2–6), with the flow reading about 0.
  - The beaker masses are valid for all six points.
- **What the comparison column is:** the closed-loop SLF3S flow from the stall searches (§5.5) at the
  same V_eff. It reads 8–19 % above the open-outlet beaker in this range (see §7.2).
- **Low-range targets** (interpolated on the beaker data): 165 µL/min ≈ 0.71 V; 250 µL/min ≈ 0.80 V.
- **Higher targets** (from the main-range fit): 500 µL/min ≈ 1.23 V; 1000 µL/min ≈ 2.05 V;
  1500 µL/min ≈ 2.87 V.

### 5.5 Stall and restart (C07b, 3 runs, closed loop)

| Run | Lowest running V_eff (Q) | First stalled V_eff (Q) | Restart from rest |
|---|---|---|---|
| r1 | 0.50 V (114.5 µL/min) | 0.45 V (3.5) | 0.50 V (106.9) |
| r2 | 0.50 V (108.7) | 0.45 V (−0.6) | 0.50 V (110.9) |
| r3 | 0.50 V (107.6) | 0.45 V (12.6) | 0.50 V (94.2) |

- **Repeatability:** stall at 0.45 V and restart at 0.50 V in all three runs, so the hysteresis is at
  most one 0.05 V step (the resolution of the search).
- **Lowest steady flow:** about 95 µL/min (beaker) to 110 µL/min (SLF3S) at 0.50 V.
- **Outlier:** run 2 has a high point at 1.0 V (453 µL/min against 357 and 385 in runs 1 and 3).

### 5.6 T3 pretest (final run r3: GO, 0 fail, 2 warnings)

| Check | Result |
|---|---|
| Sample rate / I²C errors | 200 Hz; 0 of 4000 at rest, 0 of 6000 pumping |
| Flow zero / air | 1.74 ± 0.70 µL/min; 0 air samples |
| Flow direction and monotonicity | 1516.7 > 1159.1 > 699.8 µL/min at 2.96 / 2.34 / 1.56 V |
| Flow vs gravimetric at 2.34 V | 1159.1 vs 1189.6 µL/min (−2.6 %, interpolated reference) |
| Chip ΔP | 1193.7 / 852.8 / 464.4 Pa at the same three points; 0 % at floor while pumping |
| R_hyd consistency | 4.37 × 10¹⁰ Pa·s/m³, CV 8 %, 1.38× model |
| Flow stops with pump off | below 10 µL/min within 1.0 s |
| Both dP channels in every row | 100 % / 100 % valid; row read 1.28 ms mean, 2.43 ms max |
| Open channel (chip2) shift while pumping | +0.2 / −0.3 / −0.5 Pa (limit ±5 Pa) |
| Warnings | P8 chip1: 26 % of samples at/below zero (zero 0.5 Pa). P8 chip2: zero −32.4 Pa |

The first pretest (r1) was NO-GO for two reasons, both fixed before r2:
- the flow sensor failed to open (I²C Errno 5);
- the pump direction was reversed, giving negative flow and negative ΔP.

### 5.7 T3 closed-loop sweep (3 runs, quick mode, pooled)

**Pump model, closed loop:** Q = a·V_eff + b, pooled over the three runs.

| Range (V_eff) | a (µL/min/V) | b (µL/min) | R² | Residual SD (µL/min) | n | Run-to-run SD of a |
|---|---|---|---|---|---|---|
| 1.17–2.96 V | 589.6 | −218.7 | 0.952 | 56.1 | 84 | 21.0 |
| 1.17–2.11 V | 593.5 | −225.1 | 0.893 | 58.6 | 75 | 28.0 |
| 0.51–1.09 V | 522.4 | −142.4 | 0.806 | 47.1 | 48 | 49.3 |

**Flow sensor (closed loop) vs gravimetric (open outlet), same V_eff:**

| V_eff (V) | Gravimetric | T3 SLF3S (3-run mean) | Difference |
|---|---|---|---|
| 2.96 | 1546.0 | 1509.7 | −2.3 % |
| 2.50 | 1304.1 | 1262.9 | −3.2 % |
| 2.00 | 946.4 | 1025.5 | +8.4 % |
| 1.50 | 654.4 | 644.2 | −1.6 % |
| 1.25 | 534.9 | 549.7 | +2.8 % |
| 1.10 | 407.7 | 453.1 | +11.1 % |

Overall: SLF3S = 0.940 × gravimetric + 63.0 µL/min (R² = 0.992).

**Workbook target rows** (closest step to each target, 3-run pool):

| Target (µL/min) | V_eff (V) | Q mean | Q SD (pulsation) | ΔP − zero (Pa) | ΔP SD (Pa) | Ripple f (Hz) | T (°C) |
|---|---|---|---|---|---|---|---|
| 165 | 0.546 | 166.4 | 112.7 | 89.6 | 51.4 | 0.89 | 26.7 |
| 250 | 0.819 | 265.3 | 204.5 | 158.0 | 73.4 | 0.67 | 26.4 |
| 500 | 1.170 | 495.1 | 524.5 | 326.0 | 154.1 | 1.44 | 26.1 |
| 1000 | 2.106 | 1026.4 | 1460.4 | 759.0 | 334.5 | 3.00 | 25.6 |
| 1500 | 2.964 | 1511.7 | 2589.2 | 1281.9 | 444.4 | 4.33 | 25.4 |

**Hydraulic resistance of chip 1** (137 running steps, 3 runs):
- **Fit through the origin:** ΔP = 0.725 Pa per µL/min, i.e. R_hyd = 4.35 × 10¹⁰ Pa·s/m³.
- **Free linear fit:** ΔP = 0.799·Q − 58.5 Pa, R² = 0.977 (R_hyd = 4.79 × 10¹⁰ Pa·s/m³).
- **Quadratic fit:** a small positive quadratic term (1.9 × 10⁻⁴ Pa per (µL/min)²), so ΔP rises
  slightly faster than linearly.
- **Against the design model** (3.16 × 10¹⁰ Pa·s/m³): measured/model = 1.38 (origin fit) to 1.52
  (free fit).

**Run-to-run repeatability** (CV over 3 runs per step):
- Typically 1–8 % for flow and 1–7 % for ΔP above 0.75 V.
- 10–58 % near stall (0.43–0.70 V).
- A few mid-range steps reach 12–15 % (1.99, 1.95 and 1.76 V) and one 50 % (0.70 V, run 2). This is
  consistent with the 3 s logging window (§6).

**Simultaneous channels:** in every T3 run both dP channels were valid in 100 % of rows at 200 Hz.
Mean row read time was 1.29–1.30 ms (max 4.5 ms). The open channel (chip2) moved at most +0.9 Pa
while chip1 rose to +1356 Pa.

### 5.8 Pump pulsation
- **Size:** the instantaneous SLF3S flow has an SD larger than its mean at high flow (2589 µL/min SD
  at 1512 µL/min). The flow briefly reverses at each roller pass.
- **Frequency:** the ripple frequency scales with flow, from 4.33 Hz at 2.96 V to 0.33 Hz near stall.
- **Volume per roller pass:** Q/(60·f) ≈ 5.8–6.4 µL across the range.
- **Pump-head speed:** 4.33 Hz / 3 rollers ≈ 1.44 rev/s ≈ 87 rpm at 2.96 V. That implies a gear ratio
  of about 100:1 against the motor's 9500 rpm rating **[CONFIRM: gearbox not documented]**.
- **Caveat:** with 3 s windows the FFT resolution is 0.33 Hz, so the frequencies are approximate.

### 5.9 Temperature
The fluid temperature (SLF3S) drifted from 25.1 °C to 27.4 °C over the session:
- gravimetric: 26.1 → 27.4 °C across the six points;
- T3: 25.1 → 27.0 °C within each run, warming as V_eff fell.

Saline viscosity drops about 2–2.5 % per °C, so a 2 °C drift changes R_hyd by about 5 %.

---

## 6. Drawbacks, problems found, and limitations

1. **T3 sweeps were run in rehearsal mode.**
   - All three runs used 2 s settle + 3 s log per step (240 s per run) instead of the planned
     10 s + 20 s.
   - At 0.3–4.3 Hz pulsation, each 3 s window holds only 1–13 roller cycles. That explains the
     non-monotonic steps (e.g. 2.106 V: 1026 µL/min; 2.067 V: 924; 1.989 V: 1050) and the higher CV
     near stall.
   - The flow-vs-gravimetric errors of +8.4 % at 2.0 V and +11.1 % at 1.1 V are within this scatter.
   - The pump model's slope still agrees with the beaker (589.6 vs 611.9 µL/min/V, −3.6 %).
2. **The original gravimetric reference was invalid.**
   - The 2026 file (water, supply voltage not recorded) gave about 3× lower flow than the pump
     delivers now.
   - A beaker check at 30 % duty (2505.1 mg in 120 s → 1246 µL/min vs SLF3S 1196.9, −3.9 %) proved
     the sensor right and the old reference wrong.
   - The reference was redone at a measured VM. The old file is kept only for the software simulator.
3. **Unrecorded and varying supply voltage.**
   - The battery sagged from 7.8 to 4.8 V over the development period. VM was measured by hand at the
     start of tests and not logged continuously, so sag within a run is not captured.
4. **Pump over-driving during early development.**
   - The motor is rated 3 V, but early tests ran up to 7.4 V effective (100 % duty).
   - A 3.0 V software cap was added afterwards. Possible wear from those runs is not quantified.
5. **Pump direction.**
   - The first closed-loop pretest showed negative flow and negative chip ΔP. A visual check showed
     liquid moving against the SLF3S arrow.
   - It was fixed in software (`reverse: true`); the plumbing was correct.
6. **Flow sensor start-up.**
   - The SLF3S intermittently failed to open (I²C Errno 5). This was fixed by splitting the
     product-ID read into two commands, making it optional, and retrying the start sequence.
7. **Large pump pulsation.**
   - There is no damper, and the instantaneous flow reverses at each roller pass.
   - Means are accurate (±3 % vs beaker), but the SD is a pulsation measure, not sensor noise.
   - The chip sees an oscillating shear and pressure (ΔP SD 51–444 Pa).
8. **Open-outlet gravimetric vs closed-loop operation.**
   - The reference was taken with an open outlet: no return line, and cup and beaker within ±2 cm.
   - ±2 cm of saline is ±197 Pa, which is comparable to the chip ΔP at low flow (56–160 Pa at
     0.5–0.8 V). Back-pressure differences between the two configurations matter most near stall,
     where the peristaltic occlusion is weakest (§7.2).
9. **Gravimetric resolution at low flow.**
   - At 0.5 V, 120 s collects only 191 mg. One drop left on the outlet tip (about 30–50 mg) is a
     15–25 % error.
   - Each reference point was measured once, without repeats. Evaporation was not corrected.
10. **Air in the low-range run.**
    - Air reached the SLF3S partway through the first point, so the sensor-vs-beaker comparison is
      missing below 1 V.
11. **AMS5915 zero.**
    - C03 r1 failed the noise limit (2.14 Pa SD); r2 passed (1.09 Pa).
    - chip1's zero moved from +0.5 to +5 Pa between runs, and the zero drift within a T3 run was up
      to 17 Pa.
    - With the outlet open (C07), chip1 read 831 Pa against 433 Pa in the closed loop at the same
      setting, which points to air-column/hydrostatic offsets in the tap lines.
    - A slightly negative zero lowers the computed SD (§5.1).
12. **Only one chip.**
    - chip2 had both ports open, so the two-chip capability is shown for data acquisition only, not
      for a second hydraulic load.
13. **Temperature drift** of 2.3 °C over the session; no temperature control (§5.9).
14. **Stall resolution** is limited to the 0.05 V step.
15. **Ground only.**
    - All data is at 1 g on a bench, with no vibration, no g-level changes and no flight power
      system. The IMU and microscope camera were not part of this campaign.

---

## 6b. Requirement status (from `docs/ARCHITECTURE.md` §1)

| ID | Requirement | Status after this campaign |
|---|---|---|
| SW-13 | Flow measured with the SLF3S against gravimetric at room temperature, 150–1700 µL/min, error ≤ 5 % per setpoint | **Partly verified.** 408–1546 µL/min: −2.7 % … +1.9 %. Below 400 µL/min there is beaker data (95–342 µL/min) but no valid sensor comparison (air in the low-range run). 1700 µL/min needs 3.19 V, above the 3 V pump rating, so the top target became 1500 µL/min |
| SW-03 | Pump to a flow setpoint within ±5 % | **Open-loop only.** T3 steps nearest each target were within 5 % at 4 of 5 targets (quick mode). No closed-loop controller yet |
| SW-05 | Mucus mode, 5 µL/min (deferred) | **Confirmed out of reach** with this pump: the lowest steady flow is about 100 µL/min (stall 0.45 V) |
| SW-10 | ΔP zero noise ≤ 1.7 Pa | **PASS** in C03 r2 (1.09 Pa), the pretest (0.97 Pa) and the open channel (about 1.0 Pa); **FAIL** in C03 r1 (2.14 Pa) |
| SW-01 | Flow, ΔP and fluid temperature on one time base | **Verified** for flow + 2 × ΔP + temperature at 200 Hz in one row (IMU, barometer and camera not yet integrated) |
| SW-12 | Runs named `YYYYMMDD_T#_label_rN`, one log line per run | **Verified** (`data/run_log.csv`, 21 runs) |

Risks updated by this campaign (`docs/ARCHITECTURE.md` §11):
- **R4 (AMS5915 port 1 wetted; air column):** both sensors were wetted and recovered (C03b). The air
  column stayed stable on the bench. The flight fix is still the AMS 5915-0100-D-I.
- **R5 (g-loading on liquid-filled tap lines):** about 99 Pa per cm of vertical run at 1 g, up to
  about 177 Pa/cm at 1.8 g. That is comparable to the chip ΔP at low flow (56–160 Pa at 0.5–0.8 V),
  so tap lines must be horizontal in the aircraft frame.

---

## 7. Discussion

### 7.1 Effective voltage as the control variable
- **Why:** referencing the pump to V_eff instead of duty removes the dominant systematic error seen
  in development, the battery state.
- **Evidence:** the beaker data are linear in V_eff above 1.1 V (R² = 0.998, residual 24 µL/min). The
  stall (0.45 V) and restart (0.50 V) voltages repeated exactly across three runs.
- **For flight:** the payload supply should either be regulated or logged with every sample, so V_eff
  can be computed after the fact.

### 7.2 Behaviour near stall
- **The line underpredicts at low voltage.** Below about 1 V the measured flow lies above the
  straight-line extrapolation: 95 µL/min at 0.5 V, where the line gives 51 µL/min. The motor-and-gear
  characteristic is not linear close to its starting torque.
- **Open vs closed loop differ by 8–19 %** in this range (closed-loop SLF3S above the open-outlet
  beaker). Possible contributors:
  - different outlet pressure in the two configurations, relative to the small chip ΔP;
  - more back-leakage under the rollers at low speed;
  - the sensor's response to strongly pulsatile flow at low mean flow.
- **What would settle it:** a closed-loop gravimetric check (sensor and beaker in the same
  configuration), or a repeat of the low-range run without air.
- **Lowest usable steady flow:** about 100 µL/min. A 0.3 s kick reliably starts the pump from rest
  near stall.

### 7.3 Flow sensor
- **Accuracy:** the SLF3S-1300F mean agrees with the beaker within ±3 % from 400 to 1550 µL/min,
  despite pulsation larger than the mean.
- **Requirements for valid means:**
  - air-free operation: the air-in-line flag must be monitored, and points with air rejected;
  - averaging windows long compared with the roller period (≥ 20 roller cycles: 5 s at 4 Hz, 60 s
    at 0.33 Hz).

### 7.4 Chip pressure drop and hydraulic resistance
- **Measured:** the chip ΔP rises nearly linearly with flow, R_hyd = 4.35 × 10¹⁰ Pa·s/m³ (pretest:
  4.37 × 10¹⁰, CV 8 %).
- **Why it may be above the design model (1.38×):**
  - the measured ΔP includes the inlet and outlet ports and the short tubing between the taps;
  - PDMS channel dimensions differ from nominal (deformation or fabrication tolerance);
  - the fluid temperature is not the model's.
- **The quadratic term** may come from entrance losses at the ports or bubbles. A run at constant
  temperature with a pulsation damper would separate these.

### 7.5 Data acquisition for two chips
- **Result:** one Pi read the flow sensor and both pressure sensors in every 200 Hz row, 100 %
  valid, with no I²C errors while pumping. The channels in a row are at most 4.5 ms apart.
- **How:** the second AMS5915 has the same fixed address, so it sits on a second, software I²C bus.
- **Isolation:** the open channel stayed within 1 Pa while the pump ran, so pump vibration and motor
  noise did not couple into the pressure channels.

### 7.6 Pulsation
- **Size of the swings:** each roller pass displaces about 6 µL. At the chip, ΔP swings by ±50 to
  ±450 Pa (1 SD) around the mean.
- **Relevance to flight:** these oscillations are comparable to hydrostatic and inertial pressure
  changes expected during parabolic-flight g transitions, so they must be characterized or damped
  before g-dependent effects can be attributed. **[CONFIRM against expected flight effect size]**

---

## 8. Future work

1. **Full-length T3 sweeps:** 3 runs with 10 s settle + 20 s log per step and 60 s zeros, at a
   logged supply voltage. Use them to replace the quick-mode pump model and target rows.
2. **Log the supply voltage** with every sample (e.g. INA219 on the pump rail), or use a regulated
   pump supply.
3. **Repeat the low-range gravimetric run** (1.0–0.5 V):
   - prime the line and confirm air-free flow before starting;
   - 300 s per point, 3 repeats;
   - evaporation blank.
4. **Closed-loop gravimetric check,** to separate configuration effects from sensor error at low flow.
5. **Pulsation damper** (compliance chamber or tubing loop) after the pump, and measure its effect on
   the chip ΔP ripple.
6. **Closed-loop flow control:** PI control of V_eff on the SLF3S mean, with the kick-start below
   0.5 V and the stall limit as a lower bound.
7. **Flight dP sensor:** move to the AMS 5915-0100-D-I (liquid-tolerant port 2) to remove the air
   column (risk R4), and run the C03b orientation test for g-sensitivity (risk R5).
8. **Second chip:** plumb chip 2 with its AMS5915, and repeat P21/P22 with two real hydraulic loads.
9. **AMS5915 zero procedure:** re-zero in the flight configuration with level, liquid-free tap lines,
   and track the zero drift over a flight-length session.
10. **Temperature:** log it, and either control it or correct R_hyd to a reference temperature.
11. **Uncertainty budget:**
    - balance ±0.2 mg;
    - timing;
    - density;
    - drop retention;
    - head height;
    - sensor ±% of reading;
    - AMS ±1 %FSO.
12. **Flight readiness:**
    - vibration and g-level tests;
    - IMU time-sync with the flow/ΔP stream;
    - microscope camera integration;
    - power from the flight supply;
    - a pump life test at the 3 V cap.
13. **Pump identification:** document the gearbox ratio and tube material; measure head speed
    directly.

---

## 9. Data availability and traceability

Repository `castelb2/MicroFlow`:

- **Code and references:** branch `claude/charming-knuth-9tac9o`
  - `reference/gravimetric_pump_20261207_0240.csv`: main range, VM 7.8 V
  - `reference/gravimetric_pump_low_20261207_0427.csv`: low range; SLF3S column invalid after 92.6 s
    (see `reference/DATA_NOTES.md`)
  - `reference/gravimetric_pump_2026.csv`: superseded, kept for the simulator
  - `docs/paper/data/`: pooled T3 report, points, fits, gravimetric comparison, pump-curve summary
  - `docs/paper/figures/`: the figures below
- **Raw runs:** branch `bench-data`, `data/<run>/`, 25 folders. Each has `samples.csv(.gz)` (200 Hz),
  `steps.csv` / `step_summary.csv`, `events.csv` and `metadata.json` (git commit, sensor IDs, config).

| Test | Runs |
|---|---|
| C03 dP zero | 20261207_C03_zero_r1, _r2 |
| C07 pump | 20261207_C07_pump_r1 … _r6 |
| C07b stall | 20261207_C07b_stall_r1 … _r3 |
| Gravimetric | 20261207_GRAV_reference_r1 (aborted), _r2; 20261207_GRAV_low_r1 (aborted), _r2 |
| T3 pretest | 20261207_T3pre_check_r1 (NO-GO), _r2 (GO), _r3 (GO) |
| T3 sweep | 20261207_T3_sweep_r1 … _r3 (quick mode, VM 7.8 V, git c2d183d) |
| Analysis | T3_results_* (single-run fits made on the Pi), pump_curve_20261207_044737 |

The pooled analysis was reproduced from `bench-data` with
`python -m analysis.t3_fit <r1> <r2> <r3>` (gzipped samples are read directly).

### Figures (in `docs/paper/figures/`)
- `pump_curve_gravimetric_stall.png`: Q vs V_eff. It shows:
  - beaker points with the linear fit;
  - SLF3S means from the same run;
  - low-range beaker points (not fitted);
  - the three stall searches, going down and restarting from rest;
  - the stall (0.45 V) and restart (0.50 V) lines;
  - the 3 V rating;
  - a lower panel of SLF3S − beaker error against a ±5 % band.

  The low-range SLF3S values are left out (air).
- `t3_pooled.png`: T3 flow vs V_eff for the three runs with the range fits, and SLF3S vs gravimetric.
- `chip_dp_vs_flow.png`: chip 1 ΔP vs flow for the three T3 runs, with the through-origin fit
  (4.35 × 10¹⁰ Pa·s/m³) and the design model (3.16 × 10¹⁰ Pa·s/m³).
