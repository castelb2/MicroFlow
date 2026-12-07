# MicroFlow on GitHub: how to work with it, and what everything means

Repository: `https://github.com/castelb2/MicroFlow`.

## 1. Branches

| Branch | What is on it | Who writes it |
|---|---|---|
| `claude/charming-knuth-9tac9o` | **All current code**, configs, references, docs and the paper material. This is the branch the Pi runs | Claude (cloud) and you (from the Pi) |
| `bench-data` | **Raw run data only** (no code): `data/<run>/` folders, `data/run_log.csv`, a README | `python -m tools.push_data` on the Pi |
| `main` | The architecture as of 2026-12-03 (pull request #1). **Out of date** | Only through a pull request |
| other `claude/...` | Branches from other sessions, not used here | – |

The code and the data are on separate branches so that `git pull` on the Pi stays fast, and so the
data, about 30 MB per T3 run before compression, doesn't grow every checkout.

## 2. Everyday commands (on the Pi, in `~/MicroFlow`)

Start every session the same way:
```bash
cd ~/MicroFlow
```
```bash
source .venv/bin/activate
```
```bash
git pull
```

**Run the tests and the analysis:** see the README (section "Run T3") and §5 below.

**Push the data you collected** (every new run folder in `data/`):
```bash
python -m tools.push_data --dry-run
```
```bash
python -m tools.push_data
```
- **What it does:** it copies run folders into `~/MicroFlow-data` (a second checkout of
  `bench-data`), gzips CSVs over 1 MB, commits and pushes.
- **What stays the same:** your `data/` is not changed.
- **Running it again** only adds what is new.
- **To send only some runs:** `python -m tools.push_data data/20261207_T3*`.

**Push code-branch files you changed on the Pi** (e.g. a new gravimetric reference or a config
edit):
```bash
git status
```
```bash
git add reference/ config/
```
```bash
git commit -m "What changed and why"
```
```bash
git push
```
Only `git add` what you mean to share. Never add tokens, `.venv/`, or `data/`: `data/` is ignored on
purpose and goes through `push_data`.

**If `git push` is rejected** (someone pushed first):
```bash
git pull --no-rebase
```
```bash
git push
```

**If `git pull` complains about local changes:** commit them as above, or put them aside with
`git stash`, run `git pull`, then `git stash pop`.

## 3. Working on another computer (e.g. writing the paper)

Clone and switch to the code branch:
```bash
git clone https://github.com/castelb2/MicroFlow.git
```
```bash
cd MicroFlow
```
```bash
git checkout claude/charming-knuth-9tac9o
```

Get the data next to it, as a second folder (`../MicroFlow-data`):
```bash
git fetch origin bench-data
```
```bash
git worktree add ../MicroFlow-data bench-data
```

Install and run the analysis on the pushed runs. The gzipped samples are read directly:
```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]" matplotlib
```
```bash
python -m analysis.t3_fit ../MicroFlow-data/data/20261207_T3_sweep_r1 ../MicroFlow-data/data/20261207_T3_sweep_r2 ../MicroFlow-data/data/20261207_T3_sweep_r3
```

To look at a run by hand, open its `samples.csv.gz` in Python (`pandas.read_csv` reads `.gz`
directly), or unzip it with `gunzip -k`.

## 4. Access and tokens

- **Pushing needs a token with write access.** From the Pi, git asks for a username and password: the
  password is a GitHub personal access token, not your GitHub password. A "403 Write access to
  repository not granted" error means the token lacks write access to `castelb2/MicroFlow`.
- **Creating one:** GitHub → Settings → Developer settings → Personal access tokens. Fine-grained:
  repository `castelb2/MicroFlow`, Contents read and write. Set an expiry date.
- **Never paste a token** into a chat, a commit, or a file in the repo. Two were pasted during this
  project: revoke them.
- **To avoid typing it every time on the Pi:** `git config --global credential.helper store`. This
  saves it in plain text in `~/.git-credentials`, so only do it on a Pi you control.

## 5. Repository map

| Path | What it is |
|---|---|
| `README.md` | Pi setup, wiring, and how to run T3 step by step |
| `DELETE_LOG.md` | Everything removed from the design or code, why, and whether it came back (Lean SE) |
| `config/system_A.yaml` | Hardware of system A: sensors, buses, addresses, pump pins, `reverse`, `max_v_eff`, sample rate, which dP sensor is the chip (`primary_dp`) |
| `config/bench.yaml` | Bench test settings: T3 plan (steps in reference duty %), timings, pass limits, gravimetric file and its supply voltage, targets |
| `config/calibration/` | Saved pump model (`t3_fit --save`) for a future flow controller |
| `microflow/` | The library: `drivers/` (SLF3S, AMS5915, TB6612 pump, simulator), `hardware.py` (opens devices from config), `sensor_hub.py` (200 Hz polling into one CSV row), `run.py` (run folders, metadata, run log) |
| `tests/components/` | Component tests C01–C07b (one device or function each) |
| `tests/bench/` | Bench tests: `t3_pretest`, `t3_sweep`, `gravimetric`, `gravimetric_low` |
| `tests/unit/` | 35 automatic tests on simulated hardware (`python -m pytest`) |
| `tests/conftest.py` | Pins the simulator to the old pump curve so unit tests don't change with the bench reference |
| `analysis/` | `reduce.py` (per-step statistics), `t3_fit.py` (T3 report, pump model, workbook rows), `pump_plot.py` (pump-curve figure) |
| `tools/` | `push_data.py` (data to GitHub); `mf_hw.py`, `check.py`, `sweep.py`, `typed/` (offline hand-typeable tools from 2026-12-06) |
| `reference/` | Gravimetric reference CSVs and `DATA_NOTES.md` (what is valid in each) |
| `docs/ARCHITECTURE.md` | Design, requirements (SW-xx), tests, risks (R-x), decisions (D-x) |
| `docs/Lean_Systems_Engineering_Framework.md` | The engineering method used |
| `docs/procedures/C03b_AMS_check.md` | AMS5915 zero/column check procedure and results |
| `docs/plans/T3_tonight.md` | The original step-by-step plan to the first T3 results |
| `docs/paper/` | Paper material: results summary, project history, this guide, `figures/`, `data/` |
| `data/` (Pi only) | Run folders; ignored by git on the code branch; pushed to `bench-data` |
| `pyproject.toml` | Package definition: `pip install -e ".[pi,dev]"` |

## 6. The tests

| ID | Script | What it checks |
|---|---|---|
| C01 | `tests.components.c01_bus_scan` | Every I²C device answers on its bus and address |
| C02 | `tests.components.c02_flow` | SLF3S reads, flow zero, temperature, air flag |
| C03 | `tests.components.c03_dp` | AMS5915 zero and noise with the pump off (limit SD ≤ 1.7 Pa) |
| C03b | `tests.components.c03b_ams_check` | AMS5915 live zero, hydrostatic column sweep (gain/offset), orientation |
| C07 | `tests.components.c07_pump` | Pump at one duty for a set time, SLF3S logged (direction, quick beaker check) |
| C07b | `tests.components.c07b_stall` | Stall search: V_eff down until the pump stops, then up from rest until it restarts |
| GRAV | `tests.bench.gravimetric` | Beaker reference: tare, pump exactly N s at each V_eff, type the mass |
| GRAV low | `tests.bench.gravimetric_low` | Same, 1.0 → 0.5 V with a kick-start |
| T3pre | `tests.bench.t3_pretest` | 22 automatic checks, GO/NO-GO, before T3 |
| T3 | `tests.bench.t3_sweep` | Closed-loop V_eff sweep: flow, chip ΔP and the open channel at every step; `--repeats 3` |

Every script also runs without hardware with `--sim`.

## 7. Run folders and files

The folder name is `YYYYMMDD_<test>_<label>_r<N>`, e.g. `20261207_T3_sweep_r2` = the 2nd T3 sweep
run of 7 Dec 2026. `data/run_log.csv` has one line per run: date and time (UTC), test, run, label,
system, folder, status (ok / aborted), notes (e.g. pretest verdict).

| File | Contents |
|---|---|
| `metadata.json` | Everything needed to reproduce the run: start time (UTC), host, git commit, sensor IDs and config, pump settings, supply voltage, the step plan, whether `quick` or `sim` were used |
| `samples.csv` / `samples.csv.gz` | Every sample row at 200 Hz (columns below) |
| `steps.csv` | One row per step (T3, C07b): set point and statistics |
| `step_summary.csv` | T3 per-step statistics after reduction (means, SDs, valid share, ripple) |
| `points.csv` | Gravimetric: one row per point (mass, beaker flow, sensor mean, error) |
| `checks.csv` | Pretest: id, check, result (PASS/WARN/FAIL/INFO), value, limit, note |
| `events.csv` | Time-stamped events: run start, point start, pump off, what the operator typed |
| `T3_results_*` | `t3_fit` output: `report.md`, `points.csv`, `fits.csv`, `gravimetric_compare.csv`, `matrix_rows.csv`, `pump_curve.json`, `t3_plots.png` |
| `pump_curve_*` | `pump_plot` output: `pump_curve.png`, `points.csv`, `summary.md` |

### Columns in `samples.csv`

| Column | Meaning |
|---|---|
| `t_s` | Time since run start (s) |
| `step` | Step or point number (0 = zero/rest) |
| `duty_pct` | PWM duty sent to the pump (%) |
| `phase` | What was happening: `zero`, `settle`, `log`, `kick`, `rest` |
| `flow_ul_min` | SLF3S flow (µL/min); positive = along the sensor arrow. Empty if the read failed |
| `flow_temp_c` | Fluid temperature from the SLF3S (°C) |
| `air_in_line` | 1 = SLF3S detects air; flow is not valid then |
| `high_flow` | 1 = SLF3S above its range |
| `chip1_pa`, `chip2_pa` | Each AMS5915 reading (Pa), not zero-corrected |
| `chip1_floor`, `chip2_floor` | 1 = reading at or below the sensor's nominal zero |
| `dp_chip_pa` | The chip ΔP channel (`primary_dp`, chip1), not zero-corrected |
| `read_ms` | Time to read the whole row (all sensors), ms |
| `i2c_error` | Which device failed to read, if any |

## 8. Glossary

| Term | Meaning |
|---|---|
| V_supply, VM | Pump supply voltage at the TB6612 VM pin, measured with the pump running; passed as `--vsupply` |
| Duty | PWM duty cycle (%) sent to the pump driver |
| V_eff | Effective voltage = duty/100 × V_supply. The pump set point in all tests |
| Reference duty | The duty that gives the same V_eff at `reference_v_supply` (7.8 V). The plan in `bench.yaml` is written in reference duty |
| `reference_v_supply` | VM during the gravimetric reference (7.8 V) |
| `max_v_eff` | Software cap (3.0 V, the motor rating) |
| `reverse` | Swaps the pump direction in software |
| Gravimetric | Flow from mass: Q = m / ρ / t (ρ = 1.005 g/mL saline). The flow ground truth |
| Kick | Short burst at a higher V_eff (0.3 s at 1.2 V) to start the pump from rest near stall |
| Stall / restart | V_eff where the turning pump stops (0.45 V) / where it starts from rest (0.50 V) |
| Stall threshold | Flow below which a step counts as stalled (20 µL/min) |
| Quick mode | `--quick`: rehearsal timings (2 s settle, 3 s log). Not for results |
| Settle / log | Per-step time allowed to settle (not in statistics) / time used for statistics |
| Zero | Pump-off reading subtracted from flow and ΔP |
| chip1 / chip2 | The two AMS5915 sensors: chip1 across chip 1 (was `dp_in`); chip2 with open ports, the placeholder for chip 2 (was `dp_out`) |
| `primary_dp` | The chip channel the T3 analysis uses (chip1) |
| ΔP, dP | Differential pressure (Pa). Chip ΔP = inlet − outlet |
| R_hyd | Hydraulic resistance = ΔP / Q (Pa·s/m³); 1 Pa per µL/min = 6 × 10¹⁰ Pa·s/m³ |
| %FSO | Percent of full-scale output; AMS5915-0100-D: 100 mbar = 10 000 Pa, so 1 %FSO = 100 Pa |
| Floor | AMS reading at or below its nominal zero; a sensor with a slightly negative zero has many floor samples |
| Ripple f / A | Pump pulsation frequency (FFT peak, Hz) and amplitude |
| Air samples | Rows with the SLF3S air flag set |
| CV | Coefficient of variation = SD / mean |
| GO / NO-GO | Pretest verdict: GO = no FAIL checks |
| PASS / WARN / FAIL / INFO | Pretest check results: WARN does not block GO; INFO is for information |
| P1 … P22 | Pretest check IDs (in `checks.csv`; descriptions in `tests/bench/t3_pretest.py`) |
| C01 … C07b, T3 | Component and bench test IDs (§6) |
| SW-xx, R-x, D-x | Software requirements, risks, design decisions in `docs/ARCHITECTURE.md` |
| Lean SE | Lean Systems Engineering (the method): question requirements, delete, simplify, speed up, automate |
| DELETE_LOG | Record of every deletion and whether it came back |
| `sim` | Simulated hardware: runs everything on a laptop with no sensors |
| SLF3S-1300F | Sensirion liquid flow sensor (I²C 0x08) |
| AMS5915-0100-D | Amphenol differential pressure sensor, 0–100 mbar (I²C 0x28) |
| TB6612 | Dual H-bridge motor driver for the pump |
| i2c-gpio, bus 3 | Software I²C bus on GPIO4/5, needed because both AMS5915 have address 0x28 |
| Branch / commit / push / pull | Line of history / saved snapshot / send commits to GitHub / get commits from GitHub |
| Worktree | A second folder checked out from the same repository on another branch (`../MicroFlow-data`) |
| Pull request (PR) | A request on GitHub to merge one branch into another (e.g. into `main`) |
| Token (PAT) | Personal access token: the password git uses for GitHub |
