# Reference data notes

Raw run folders are on the `bench-data` branch (`data/<run>/`); see the README on how to check it out.

## gravimetric_pump_low_20261207_0427.csv (run 20261207_GRAV_low_r2)

- Mettler Toledo balance, uncertainty ±0.2 mg (the file first said ±0.5 mg, a fixed value in the
  script; corrected 2026-12-07).
- Beaker masses are valid for all six points (1.0 → 0.5 V, 120 s, 0.3 s kick at 1.2 V).
- SLF3S column is **not valid from 92.6 s into point 1 onward**: air reached the sensor and the
  air-in-line flag stayed set for every remaining sample (points 2–6: 24 000 of 24 000 rows), with
  the flow reading about 0 µL/min. Before the air, point 1 read 348 µL/min (0–90 s mean) against
  342 µL/min in the beaker (+1.7 %). The tabled 270 µL/min for point 1 averages in the air period.
- Run 20261207_GRAV_low_r1 was stopped after 10 s (Ctrl-C) and has no points.
