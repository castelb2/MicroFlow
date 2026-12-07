# MicroFlow software and bench campaign: project history

A summary of the work done with Claude Code on the MicroFlow payload code, from the first architecture
(2026-12-03) to the paper material (2026-12-07). It records what was decided, what went wrong, how it
was fixed, and what is still open. Use it as context next to
`MicroFlow_bench_characterization_summary.md` (results) and `MicroFlow_github_and_glossary.md`
(how to use the repository).

Times are local unless marked UTC; the run log and run folders use UTC (local = UTC − 5).

---

## 1. Project context

- **Payload:** MicroFlow (µ-Flow), a parabolic-flight experiment. A microfluidic PDMS chip is fed by a
  peristaltic pump; flow, chip pressure drop, fluid temperature, acceleration and video are logged on
  a Raspberry Pi. There are two flight systems (A and B) on one codebase; this campaign used system A.
- **Test fluid:** 0.9 % saline (blood and mucus modes deferred).
- **Benchmark #1 (requirement SW-13):** measure flow with the SLF3S-1300F against a gravimetric
  reference at room temperature, 150–1700 µL/min, with the error stated per setpoint (target ≤ 5 %).
- **Source of truth for bench numbers:** the bench-matrix workbook. The Python code fills its input
  cells (means, SDs, times), and the workbook computes the derived values.
- **Method:** the Lean Systems Engineering Framework (`docs/Lean_Systems_Engineering_Framework.md`):
  - question every requirement;
  - delete before you optimize, and log every deletion in `DELETE_LOG.md`;
  - simplify;
  - only then speed up and automate;
  - test at every step.
- **How the work was split:** Claude wrote and tested the code in a cloud copy of the repository and
  pushed it to GitHub. You pulled it on the Pi over SSH, ran the hardware tests, and pasted the output
  back.

---

## 2. Timeline

### 2026-12-03: architecture and first T3 design
- **Architecture:** rev B, with the Lean SE deletion review (16 design items deleted), then rev C
  (saline only; flow at room temperature is benchmark #1). Merged to `main` through pull request #1.
- **T3 rev 1:** closed-loop target search, with gravimetric collection during the test. Replaced by
  rev 2, an open-loop duty sweep that repeats the existing gravimetric points. Fine steps went from
  0.1 % to 0.5 %, and each step became 10 s settle + 20 s log, to shorten the test.
- **First T3 code:** SLF3S-1300F + TB6612 pump + AMS5915 dP sensor, plus gravimetric analysis.

### 2026-12-04: pretest and two dP sensors
- **T3 pretest:** an automated device and plumbing check with a GO/NO-GO verdict.
- **Two AMS5915 sensors:** at first two gauge taps, chip inlet (`dp_in`) and outlet (`dp_out`).

### 2026-12-06: lab bring-up
- **Offline tools:** hand-typeable scripts (`tools/typed/`, `tools/mf_hw.py`, `check.py`,
  `sweep.py`) for a Pi without internet.
- **I²C buses:** the dP sensor buses were swapped to match the wiring. Both AMS5915 parts have the
  fixed address 0x28, so one went on a second bus. The hardware `i2c3` overlay was not available
  (platform bcm2835), so a software `i2c-gpio` bus 3 on GPIO4/5 was used.
- **Flow-only option:** `--no-dp` let T3 run with the flow sensor and pump only, while the AMS sensors
  dried after being wetted with saline.
- **C03b AMS check:** a live zero readout and a hydrostatic column sweep, with pass limits from the
  datasheet (±1 %FSO = ±100 Pa). Both sensors passed after drying (gains 0.994 / 0.997). chip2 (then
  `dp_out`) kept a steady −33 Pa zero.
- **Risks logged:** R4 (port 1 is dry-gas only; the air column between liquid and sensor) and R5
  (g-loading on liquid-filled tap lines).

### 2026-12-07: from T3 rev 3 to the paper

**dP sensors**
1. **T3 rev 3:** you redesigned the plumbing.
   - **chip1:** one AMS5915 across chip 1 (port 1 on the inlet, port 2 on the outlet), so it reads the
     chip ΔP directly.
   - **chip2:** both ports open, standing in for chip 2 of the flight payload.
   - **Logging:** both are logged in every sample row, to prove one Pi can log two chips.
   - The two-tap scheme was deleted (DELETE_LOG).
2. **C03 failed** on chip1 noise (2.14 Pa SD against a 1.7 Pa limit). After it was set up again the
   rerun passed (1.09 Pa).

**Battery and effective voltage**

3. **Battery questions:** a dying battery gave only 4.8 V. 7.4 V and 7.8 V differ by 5 % in pump
   voltage.
4. **Decision:** everything is based on effective voltage, V_eff = duty × V_supply. The supply is
   measured and passed with `--vsupply`. Steps and comparisons are matched by V_eff, not by duty.

**First pretests**

5. **Pretest r1: NO-GO.** The flow sensor failed to open (I²C Errno 5). Fix: split the product-ID
   command into two writes, make the ID read optional, and retry the start sequence.
6. **Pretest: negative flow and negative chip ΔP.** You confirmed the plumbing was right and the
   liquid ran against the SLF3S arrow. Fix: `pump.reverse: true` in `config/system_A.yaml`.

**Gravimetric reference**

7. **Pretest r2 was GO,** but its flow-vs-gravimetric check (P11) was +172 %. You pointed out the old
   gravimetric data was measured with a 7.4 V battery.
8. **Quick beaker check** (C07, 30 % duty, 120 s):
   - 2505.1 mg → 1246 µL/min vs SLF3S 1196.9 µL/min (−3.9 %). An earlier attempt had air in the
     line and was discarded.
   - Conclusion: the sensor is right and the old 2026 reference reads about 3× low.
9. **Pump details from you:** 3 rollers, 1.5 mm tube, motor rated 3 V / 9500 rpm.
   - The code had been driving it up to 7.4 V effective.
   - Fix: a `max_v_eff: 3.0` cap in the driver, and steps above the rating are skipped.
10. **Guided gravimetric script:**
    - 120 s per point, cup and beaker within ±2 cm in height.
    - You ran it at 7.8 V (2.96 → 1.1 V) and committed `reference/gravimetric_pump_20261207_0240.csv`.
    - Result: linear, Q = 611.9·V_eff − 254.6 µL/min, sensor within ±3 %.

**Stall search and plan rev 3**

11. **Stall search (C07b):** you ran it 3 times. Stall at 0.45 V and restart from rest at 0.50 V in
    all three.
12. **Pump-curve plot:** the gravimetric reference and the stall searches combined into one plot.
13. **T3 plan rev 3**, applied at your request:
    - coarse 2.96 / 2.65 / 2.34 V;
    - fine 2.11 → 1.17 V;
    - near stall 1.09 → 0.43 V;
    - targets 165 / 250 / 500 / 1000 / 1500 µL/min (1700 dropped: above the pump rating).
14. **Pretest r3: GO** (2 warnings). P11 was missing because the new reference has no 30 % point. Fix:
    interpolate the reference at the check V_eff (−2.6 %, PASS).

**T3 runs and the data branch**

15. **T3 sweep:** 3 runs. They were started in rehearsal (quick) mode: 2 s settle + 3 s log, 4 min per
    run. This was only noticed afterwards, from the run metadata.
16. **Data on GitHub:** `tools/push_data` pushes the run folders to a separate `bench-data` branch,
    gzipping large CSVs.

**Low-range gravimetric**

17. **Low-range gravimetric (1.0 → 0.5 V):**
    - Each point starts with a 0.3 s kick at 1.2 V, and the kick volume is subtracted.
    - You used a Mettler Toledo balance (±0.2 mg).
    - Air reached the SLF3S 92.6 s into the first point, so the sensor read about 0 after that. The
      beaker data is still valid. Documented in `reference/DATA_NOTES.md`.

**Paper material**

18. **All data pushed** from the Pi: 25 run folders on `bench-data`, and the low-range reference on
    the code branch.
19. **Paper material:**
    - the pooled 3-run T3 analysis, reproduced from `bench-data`;
    - three figures;
    - `MicroFlow_bench_characterization_summary.md`, this file, and the GitHub/glossary guide.

---

## 3. Decisions and their reasons

| Decision | Why | Where it lives |
|---|---|---|
| Saline only; flow at room temperature is benchmark #1 | Focus on the one result needed first | `docs/ARCHITECTURE.md` rev C, DELETE_LOG |
| Open-loop V_eff sweep instead of closed-loop target search | Simpler, repeatable, directly comparable to gravimetric points | T3 rev 2/3, DELETE_LOG |
| Effective voltage as the control variable | Battery voltage varied from 4.8 to 7.8 V; duty alone is ambiguous | `tests/bench/t3_sweep.py` (`duty_for`), `analysis/t3_fit.py` |
| One AMS across the chip; the second with open ports | Direct chip ΔP, and proof of two-channel logging with the hardware at hand | `config/system_A.yaml`, DELETE_LOG |
| `i2c-gpio` software bus 3 for chip1 | Both AMS5915 have the fixed address 0x28; no hardware i2c3 | README (Pi setup) |
| `pump.reverse: true` | Liquid ran against the SLF3S arrow with `false` | `config/system_A.yaml` |
| 3 V cap on V_eff | Motor rated 3 V | `microflow/drivers/pump_tb6612.py` (`cap_duty`) |
| New gravimetric reference at a measured VM | The old file reads about 3× low; its supply voltage was unknown | `reference/gravimetric_pump_20261207_0240.csv`, `config/bench.yaml` |
| Old reference kept only for the simulator | Unit tests need a stable pump curve | `tests/conftest.py` |
| Plan rev 3 down to 0.43 V | From the stall searches | `config/bench.yaml` `t3` |
| Top target 1500 µL/min (was 1700) | 1700 needs 3.19 V > rating | DELETE_LOG |
| 0.3 s kick for the low-range points | Restart from rest is at 0.50 V | `tests/bench/gravimetric_low.py` |
| Raw data on a separate `bench-data` branch, gzipped | Keeps the code branch small; samples are about 30 MB per run | `tools/push_data.py` |

---

## 4. Problems found and fixes (quick reference)

| Symptom | Cause | Fix |
|---|---|---|
| `git pull` 403 "Write access to repository not granted" on the Pi | Token without write access | A new token with repo write access |
| C03 FAIL, chip1 SD 2.14 Pa | Setup and noise; slightly negative zero | Rerun after setup: 1.09 Pa PASS |
| Pretest P1: flow sensor Errno 5 on open | SLF3S NACK during the product-ID read | Split command, optional ID read, retries |
| Negative flow and negative chip ΔP | Pump turning backwards | `reverse: true` |
| P11 +172 % | Old gravimetric reference about 3× low | New reference at 7.8 V |
| Pump driven far above 3 V | Plan written for a "6 V" pump | `max_v_eff: 3.0` cap |
| P11 missing in pretest r3 | Exact-duty lookup, no 30 % point in the new reference | Interpolation; INFO when out of range |
| Unit tests broke after the bench reference changed | Tests used the live config | `tests/conftest.py` pins the simulator reference |
| SLF3S about 0 in the low-range run | Air in the sensor (flag set from 92.6 s) | Beaker data kept; sensor column marked invalid |
| T3 scatter, non-monotonic steps | Runs started with `--quick` | Rerun without `--quick` (open) |
| Pasted config lines gave `command not found` | Script output pasted into the shell | Harmless; do not paste printed config into bash |
| Commits/pushes from the cloud session sometimes delayed | The session's permission classifier gave no verdict | Retried; pushes confirmed afterwards |

---

## 5. Current state (end of 2026-12-07)

- **Code:** branch `claude/charming-knuth-9tac9o`, 35 unit tests passing on simulated hardware. Not
  merged to `main` since pull request #1 (2026-12-03).
- **Data:** branch `bench-data`, 25 run folders, 10.8 MB.
- **Paper material:** `docs/paper/`:
  - this file;
  - the results summary;
  - the GitHub/glossary guide;
  - `figures/`;
  - `data/` (the pooled T3 analysis).
- **Calibration:** `config/bench.yaml` points at the 7.8 V reference. The pooled pump model from the
  quick-mode T3 runs is kept in `docs/paper/data/`, not in `config/calibration/`, because it should
  be replaced by full-length runs.

## 6. Open items

1. **Full-length T3**, 3 runs (without `--quick`), with VM measured at the start and end. Then run
   `t3_fit ... --save`.
2. **Repeat the low-range gravimetric run** air-free: prime the line, check `c02_flow` first;
   optionally 300 s per point.
3. **Confirm** the items marked **[CONFIRM]** in the results summary:
   - the Pi model;
   - the balance model;
   - the chip geometry;
   - the gearbox;
   - the expected flight effect size.
4. **Main gravimetric reference uncertainty:** set it to ±0.2 mg if it was weighed on the Mettler
   Toledo.
5. **Merge to `main`:** decide whether to merge `claude/charming-knuth-9tac9o` into `main` (pull
   request).
6. **Security:** two GitHub tokens were pasted into the chat during the session. Revoke both at
   GitHub → Settings → Developer settings → Personal access tokens, and create a new one if needed. A
   copy was saved in the cloud working copy as `github_token.txt` (never committed: excluded through
   `.git/info/exclude`). Delete that file too if the cloud session is reused.
7. **Optional:** reword the P8/C03 "SD is clipped" message (the sensor reads slightly below its
   nominal zero; it is not hard-clipped).
