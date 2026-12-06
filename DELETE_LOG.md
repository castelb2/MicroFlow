# Delete Log

Every file, folder, requirement or significant block of code removed from this repository, or from an approved design, is recorded here (Lean SE Step 2). The "Added back?" column tracks P3: about 10 % of deletions should come back. If none do, the deletion wasn't deep enough.

| Date | What was deleted | Why | Added back? | Commit |
|------|------------------|-----|-------------|--------|
| 2026-12-03 | 16 design items from architecture rev A (nothing coded yet) | Lean SE deletion review; full table in `docs/ARCHITECTURE.md` §9 | 3 expected (thermocouple driver, fluid_props, geometry); matrix export deferred to Phase 4 | (this commit) |
| 2026-12-03 | Rev C: blood/mucus flight configs, SW-04, SW-05, T3b deferred; heater (T5, C09, ADC driver) moved to stretch | Bryan: saline only for now; flow at room temperature is benchmark #1 | All expected back later | (rev C commit) |
| 2026-12-03 | T3 rev 1 design: closed-loop target search (150…1700 µL/min up/down) and per-setpoint gravimetric collection during T3 | Replaced by an open-loop duty sweep that repeats the existing gravimetric points (Bryan). Down-only, so the matrix's up − down hysteresis column stays empty. | ↩ ascending pass possible via a flag if hysteresis is needed | (T3 rev 2 commit) |
| 2026-12-03 | T3 fine sweep resolution 0.1 % → 0.5 % (101 → 21 points); dwell 10 + 30 s → 10 + 20 s | Bryan: shorter test (3 runs ≈ 1 h instead of ≈ 4 h) | ↩ 0.1 % is a config change (`config/bench.yaml`) if needed | (T3 code commit) |
| 2026-12-04 | Single `dp_sensor` config and the `dp_pa`, `dp_temp_c`, `dp_at_floor` sample columns | Loop now has two AMS5915 sensors (chip inlet and outlet): replaced by `dp_sensors.dp_in/dp_out` and `dp_in_pa`, `dp_out_pa`, `dp_chip_pa` + floor flags. AMS temperature dropped (fluid temperature comes from the SLF3S). | ↩ AMS temperature if needed | (pretest commit) |
| 2026-12-06 | `tools/mf.py` (single-file offline script, never released) | Split into `tools/mf_hw.py`, `check.py`, `sweep.py` so each step is typed separately on the offline Pi | — | (offline tools commit) |
| 2026-12-06 | Hardware `dtoverlay=i2c3,pins_4_5` for the second AMS5915 bus | Pi in the lab reports platform bcm2835 (not a Pi 4); i2c3 exists only on BCM2711. Replaced by software `i2c-gpio` on the same pins as bus 3 | ↩ if the payload moves to a Pi 4 | (i2c-gpio commit) |
