# C03b: AMS5915 zero and liquid-column check

| | |
|---|---|
| Script | `python -m tests.components.c03b_ams_check` (`--zero`, `--column CM`, `--only`, `--density`) |
| Sensors | 2 × AMS5915-0100-D (0–100 mbar, one-directional): `dp_in` bus 3, `dp_out` bus 1, address 0x28 |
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
Sensor transfer function (counts 1638–14745 = 0–100 mbar; T = counts·200/2048 − 50): AMS 5915 datasheet, Analog Microelectronics.

## 2. Equipment

- Tall container of 0.9 % saline (deeper than 12 cm)
- About 30 cm of clear tubing that fits tightly on the AMS port; ruler; marker
- Pi with both sensors wired; pump off

## 3. Procedure

1. Mark the tube 10 cm from one end. Push the other end firmly onto the sensor's IN port (dry tube, full of air). Keep the sensor **above** the container at all times.
2. `python -m tests.components.c03b_ams_check --column 10`
3. Zero: tube on, **not** dipped; second port open. Press ENTER (10 s average).
4. When asked for `dp_in`: push the open end straight down until the saline level **inside** the tube is at the 10 cm mark. Hold still, press ENTER, hold for the 10 s measurement.
5. Repeat for `dp_out` when asked.
6. Optional multi-point: repeat with `--column 5`, `20`, `40` and fit p vs h.

## 4. Pass criteria

| Check | Limit | Basis |
|---|---|---|
| Sensor answers, no I²C errors | 0 errors | — |
| Zero offset | \|mean\| ≤ 50 Pa | engineering judgement |
| Zero noise | SD ≤ 10 Pa | engineering judgement |
| Column reading (zero-corrected) | within ±10 % or ±30 Pa of ρgh | **PROVISIONAL**: replace with the datasheet total error band plus depth-setting uncertainty |

## 5. Uncertainty

- Depth setting: ±2 mm at 10 cm = ±2 %.
- Air compression: at about 1 kPa the trapped air shrinks about 1 %, so the liquid rises a few mm into the tube. Measure h to the liquid level inside the tube.
- ρ: ±1 kg/m³ over 18–25 °C (< 0.1 %).
- Sensor resolution: 10 000 Pa / 13 107 counts = 0.76 Pa per count.

## 6. Results

| Date | Sensor | Zero (Pa) | Zero SD (Pa) | h (cm) | Expected (Pa) | Measured, zero-corrected (Pa) | Error | Pass? | Data file |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-06 | dp_in | +3.1 | 0.91 | — | — | — | — | zero PASS | ams_check_20261206_192103.csv |
| 2026-12-06 | dp_out | −32.8 | 0.99 | — | — | — | — | zero PASS (negative offset, see note) | ams_check_20261206_192103.csv |
| | dp_in | | | 10 | 986 | | | | |
| | dp_out | | | 10 | 986 | | | | |

Note: both sensors had saline in the IN port on 2026-12-06. They were rinsed with distilled water and dried before these checks. dp_out has a steady −33 Pa zero offset after drying; the analysis subtracts each sensor's zero.
