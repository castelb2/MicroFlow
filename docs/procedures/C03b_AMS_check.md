# C03b: AMS5915 zero and liquid-column check

| | |
|---|---|
| Script | `python -m tests.components.c03b_ams_check` (`--zero`, `--sweep`, `--column CM`, `--only`, `--density`, `--depth-unc`) |
| Sensors | 2 × AMS5915-0100-D (0–100 mbar, one-directional): `chip1` bus 3 (was `dp_in`), `chip2` bus 1 (was `dp_out`), address 0x28 |
| Purpose | Confirm each sensor answers, has a stable zero, and reads a known pressure correctly, before use in T3 (and after the 2026-12-06 saline exposure) |
| Type | In-house functional check (single point), not a full calibration |
| Owner | Bryan |

## 1. Principle

A tube full of air is pushed onto the sensor's IN (+) port, with the other port open to the room. The open end is pushed down into a container of 0.9 % saline. The trapped air carries the hydrostatic pressure at the liquid level inside the tube to the sensor, so the sensor stays dry:

  p = ρ · g · h

| Symbol | Value | Source |
|---|---|---|
| ρ | 1005 kg/m³ (0.9 % NaCl, 20–23 °C) | CRC Handbook of Chemistry and Physics, table "Concentrative properties of aqueous solutions" (NaCl): 1.0018 g/cm³ at 0.5 % and 1.0053 g/cm³ at 1.0 % by mass, 20 °C; interpolated to 0.9 % ≈ 1.0046. Check the table in the edition you cite. |
| g | 9.81 m/s² | standard value (local g differs by < 0.3 %) |
| h | 10 cm (default) | chosen: about 10 % of full scale, easy to set by hand |
| p expected | 1005 × 9.81 × 0.10 = **986 Pa** | calculated |

Hydrostatics reference: any fluid mechanics text, fluid statics/manometry chapter (e.g. Munson, Young & Okiishi, *Fundamentals of Fluid Mechanics*; F. M. White, *Fluid Mechanics*).
Sensor transfer function (counts 1638–14745 = 0–100 mbar, eq. 1; T = counts·200/2048 − 50, eq. 2): AMS 5915 datasheet Rev. 4.1 (Analog Microelectronics, 2023), p. 11.

## 1b. Ports (datasheet p. 7, Fig. 5)

On the -D type, positive gauge pressure goes on **port 1** and **port 2 stays open** to the room. With pins 1–4 at the bottom, port 1 is the lower-right tube (near pin 4) and port 2 the upper-left (near pin 8). Port 1 takes dry gas only, so the dip tube must stay full of air up to the sensor.

## 2. Equipment

- Container of 0.9 % saline. Used: 15 mL conical centrifuge tube. The 1.5 → 15 mL marks span 87 mm, so 13.5 mL / 8.7 cm = 1.55 cm² (bore about 14.1 mm) and **1 mL = 6.44 mm** of height in the straight part. Below the 1.5 mL mark is an unmarked 23 mm cone.
- Dip tube and sensor lines: 2.5 mm bore, 4.5 mm outside diameter. It stretches over the 3.175 mm sensor ports, giving a tight fit.
- A T joining both sensors' port 1 to one dip tube, so both see the same pressure. Ruler.
- Pi with both sensors wired; pump off.
- Pi with both sensors wired; pump off

## 3. Procedure

1. Mark the tube 10 cm from one end. Push the other end firmly onto the sensor's IN port (dry tube, full of air). Keep the sensor **above** the container at all times.
2. `python -m tests.components.c03b_ams_check --column 10`
3. Zero: tube on, **not** dipped; second port open. Press ENTER (10 s average).
4. When asked for `chip1`: push the open end straight down until the saline level **inside** the tube is at the 10 cm mark. Hold still, press ENTER, hold for the 10 s measurement.
5. Repeat for `chip2` when asked.
6. Optional multi-point: see the sweep (3b).

## 3b. Depth sweep (preferred)

1. Fill the centrifuge tube to about **11 mL**. Pushing the 4.5 mm dip tube in raises the level by about 0.11 cm per cm pushed in, so a full tube overflows. Usable h is about 0 to 8 cm.
2. Both sensors' port 1 → T → one dry dip tube; both port 2 open. Sensors above the container.
3. `python -m tests.components.c03b_ams_check --sweep`, then zero with the tube not dipped.
4. At each step, read **h = saline surface (outside the dip tube) − saline level inside the dip tube**. With the marks: h (cm) = 0.644 × (surface mL − inside mL), valid only while both levels are above the 1.5 mL mark. Otherwise use a ruler. Type h and press ENTER. The script logs 10 s on both sensors.
5. Steps: 0, 1, 2 … 8 cm, then back down 7 … 0 cm. Type `done`.
6. Output per sensor: gain (ideal 1.000), offset, R², largest fit residual, worst raw error compared with the limit, and hysteresis (up vs down at the same h). PASS = every point within the limit.

## 4. Pass criteria

| Check | Limit | Basis |
|---|---|---|
| Sensor answers, no I²C errors | 0 errors | — |
| Zero offset | \|mean\| ≤ 100 Pa | datasheet Table 4: total accuracy ±1.0 %FSO at 25 °C for low ranges (10 < p ≤ 100 mbar); FSO = 100 mbar = 10 000 Pa |
| Zero noise | SD ≤ 10 Pa | engineering judgement |
| Column reading (raw, not zero-corrected) | \|reading − ρgh\| ≤ 100 Pa + ρg·δh = 120 Pa (δh = 0.2 cm) | datasheet total accuracy (offset, span, nonlinearity, hysteresis, repeatability; spec note 5) + depth-setting uncertainty |

The script also prints the zero-corrected error for information. Total error over −25…85 °C (TEB) is ±1.5 %FSO; long-term stability < 0.5 %FSO per year (Table 4).

## 5. Uncertainty

- Depth setting: ±2 mm at 10 cm = ±2 %.
- Air compression: at about 1 kPa the trapped air shrinks about 1 %, so the liquid rises a few mm into the tube. Measure h to the liquid level inside the tube.
- ρ: ±1 kg/m³ over 18–25 °C (< 0.1 %).
- Sensor resolution: 10 000 Pa / 13 107 counts = 0.76 Pa per count.
- Surface tension in the dip tube (2.5 mm bore): the meniscus pressure is 2γcosθ/r = 115·cosθ Pa (γ = 0.072 N/m, r = 1.25 mm). That is −20 to +40 Pa for contact angles of 110° to 70°. It is constant with depth, so the sweep shows it as an offset, not a gain error.
- Reading h from the mL marks: ±0.25 mL ≈ ±1.6 mm per level, which fits within δh = 0.2 cm.

## 5b. Datasheet notes relevant to the saline exposure

- **Media compatibility (spec notes 7, 8; notes on Figs. 5/6):** port 1 takes only clean, dry gases ("alkaline or acidic liquids can destroy the sensor"). Port 2 reaches the back of the silicon element and takes non-corrosive liquids and gases (silicon, Pyrex, RTV silicone; nickel-plated steel tube and epoxy must also be considered).
- **Pressure direction (p. 7):** on the -D type, positive gauge pressure goes on **port 1** with port 2 open. Our fluid taps therefore load the gas-only port.
- **Option -I (inverted, p. 2 note 2, p. 7, p. 14):** AMS 5915-0100-D-**I** takes positive gauge pressure on port 2, the liquid-tolerant side. This is the datasheet's route for "enhanced media compatibility" and the candidate replacement part.
- Recommended tubing (p. 7): silicone, inner diameter 2 mm, outer diameter 6 mm, on the 3.175 mm outer-diameter metal ports.

## 5c. Data files (each run, same timestamp)

| File | Content |
|---|---|
| `data/ams_check_<ts>.csv` | One row per point: averages, SD, sample count, I²C errors, expected pressure, errors; fit summary and sensor agreement |
| `data/ams_check_<ts>_raw.csv` | **Every sample** as read: run time (s), UTC time, point number, test, depth, phase, sensor, raw 14-bit counts, Pa, °C, floor flag, I²C error text; operator events (start, undo, rejected entries, abort, end). Nothing is deleted: undone points stay, with an event row. |
| `data/ams_check_<ts>_meta.json` | Arguments, sensor config, constants (ρ, g, accuracy and its source, δh), git commit, host, start/end time, result |

The averages can be recomputed from the raw file: filter by `point` and `sensor`, then convert counts with datasheet eq. 1 (p. 11).

## 6. Results

| Date | Sensor | Zero (Pa) | Zero SD (Pa) | h (cm) | Expected (Pa) | Measured, zero-corrected (Pa) | Error | Pass? | Data file |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-06 | dp_in | +3.1 | 0.91 | — | — | — | — | zero PASS | ams_check_20261206_192103.csv |
| 2026-12-06 | dp_out | −32.8 | 0.99 | — | — | — | — | zero PASS (negative offset, see note) | ams_check_20261206_192103.csv |
| 2026-12-06 | dp_in, dp_out | — | — | 10 | 986 | no change (+0.3, −0.8) | — | not valid: no dip tube fitted | ams_check_20261206_192415.csv |

### Sweep 2026-12-06 (ams_check_20261206_213305.csv)

0 → 9 cm up, 10 → 0 cm down, 1 cm steps, both sensors on one T. Excluded: the 10 cm up point and three points typed as "910" (dip tube pressed on the container bottom; operator note). 21 points per sensor.

| Sensor | Gain (fit) | Offset (fit) | R² | RMS residual | Worst raw error | Limit | Result |
|---|---|---|---|---|---|---|---|
| dp_in | 0.994 | +44 Pa | 0.990 | 30 Pa | 104 Pa | ±120 Pa | PASS |
| dp_out | 0.997 | +7 Pa | 0.990 | 30 Pa | 70 Pa | ±120 Pa | PASS |
| dp_in − dp_out | gain 0.997 | +35.9 Pa (SD 4.0) | — | — | — | — | sensors agree |

Interpretation: both gains are within 0.6 % of 1. The residuals (about ±30 Pa RMS, up to ±100 Pa at one point) are nearly identical on both sensors at every point, so they come from setting h by hand, not from the sensors. The difference dp_in − dp_out stays at 35.9 ± 4.0 Pa across the whole sweep, matching the difference of the two zeros (+3, −33 Pa). After each sensor's zero is subtracted, chip ΔP is good to a few Pa. Common +41 Pa offset after zero correction: consistent with meniscus/surface tension in the 2.5 mm dip tube plus reading h to the meniscus (about 4 mm). Conclusion: both sensors survived the saline exposure and are fit for T3 bench use.

Note: both sensors had saline in the IN port on 2026-12-06. They were rinsed with distilled water and dried before these checks. dp_out has a steady −33 Pa zero offset after drying; the analysis subtracts each sensor's zero.

## 7. Installing the sensors in the pump loop (rules from this check)

Results above use the old names: `dp_in` = `chip1`, `dp_out` = `chip2` (renamed 2026-12-07, same sensors and buses).

The sensor reads the pressure where the air column meets the saline, not at the chip tap.

1. **Short, equal air lines.** As loop pressure p rises, the trapped air compresses and the air/saline interface moves toward the sensor. If that run is vertical, the extra liquid head reduces the reading by about ρ·g·L_air/p_atm ≈ **1 % of reading per 10 cm** of vertical air column (30 cm reads about 3 % low; 5 cm about 0.5 %). Use about 5 cm on each port, the same on port 1 and port 2.
0. **Across the chip (T3 rev 3):** port 1 → chip inlet tap, port 2 → chip outlet tap. Both ports then see liquid behind an air column, so rules 1–4 apply to **both** lines. Keep the two interfaces at the same height: any height difference becomes a zero offset (≈ 99 Pa/cm), removed by the pump-off zero. The open sensor (`chip2`) needs no tubing.
2. **Horizontal interface.** Route the section where the air meets the saline horizontally, so the interface moves sideways, not up.
3. **Sensor above the tap, port 1 pointing down,** so any droplet drains away from the sensor.
4. **Interface height:** each 1 cm between the interface and the chip tap adds about 99 Pa of offset. The pump-off zero removes it, so don't touch or re-route the lines between the zero and the run.
5. **Response:** long, narrow air lines low-pass the pump pulsation. Keep them short if ripple matters.
6. **Flight:** see risks R4 and R5 in `docs/ARCHITECTURE.md`. Replace with AMS 5915-0100-D-I so no air column is needed.

## 8. Orientation check (optional, 5 min)

The datasheet gives no orientation sensitivity. To measure it: with both ports open, run the live readout (`python -m tests.components.c03b_ams_check`) and hold each sensor ports-up, ports-down, and on each of its four edges for about 10 s each. Note the zero in each position. A shift of a few Pa is negligible for the bench. Larger shifts matter for flight (0–1.8 g) and should be logged in R5.
