# MicroFlow
Code for the Microflow (µ-Flow) parabolic-flight payload: Raspberry Pi 4 controlled microfluidic chip with
flow and differential-pressure sensors, IMU, peristaltic pump and microscope camera.

Design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · Tonight's plan: [`docs/plans/T3_tonight.md`](docs/plans/T3_tonight.md) ·
Deletions: [`DELETE_LOG.md`](DELETE_LOG.md)

## Set up the Pi (once)

```bash
sudo raspi-config nonint do_i2c 0
echo "dtparam=i2c_arm_baudrate=400000" | sudo tee -a /boot/firmware/config.txt
echo "dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5" | sudo tee -a /boot/firmware/config.txt
sudo apt install -y git i2c-tools python3-venv python3-numpy python3-yaml
sudo reboot
```

```bash
git clone https://github.com/castelb2/MicroFlow.git
cd MicroFlow
git checkout claude/charming-knuth-9tac9o
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e ".[pi,dev]"
```

Flow loop: **pump → SLF3S-1300F → PDMS chip 1 → pump**.
Each AMS5915 sits **across one chip**: port 1 (+, lower-right tube near pin 4) on the chip **inlet**, port 2 (−) on the chip **outlet**, so it reads chip ΔP directly.
The flight payload will have two chips on one Pi. For now only chip 1 exists: `chip1` is across it, and `chip2` has **both ports open**. Both are read in every sample row to prove one Pi can log two chips at once.
Use short, level air lines between each tap and the sensor (`docs/procedures/C03b_AMS_check.md` §7).

Wiring (system A):

| Part | Power | I²C | Bus |
|------|-------|-----|-----|
| SLF3S-1300F | **3.3 V** | SDA GPIO2, SCL GPIO3 | 1 (0x08) |
| AMS5915 `chip1` (across chip 1; zero +3 Pa, was "dp_in") | its rated supply | **SDA GPIO4, SCL GPIO5** | **3 (0x28)** |
| AMS5915 `chip2` (ports open, chip 2 later; zero −33 Pa, was "dp_out") | its rated supply | SDA GPIO2, SCL GPIO3 | 1 (0x28) |
| TB6612 | VM 7.4 V, VCC 3.3 V | PWMA GPIO18, AIN1 GPIO23, AIN2 GPIO24, STBY GPIO22 | — |

Both AMS5915 parts answer at 0x28, so `chip1` sits on its own bus (`i2c-gpio` overlay above; the hardware `i2c3` overlay exists only on a Pi 4).
GPIO4/5 have no built-in pull-ups: add 4.7 kΩ from SDA and SCL to 3.3 V unless the sensor board has them.
All numbers are in `config/system_A.yaml` and `config/bench.yaml`.

## Run T3 (pump duty sweep, flow sensor + pump + dP sensor)

Run everything from the repo folder with the venv active (`source .venv/bin/activate`).

0. If the AMS5915 dP sensors are out of the loop, add `--no-dp` to `t3_sweep` (flow sensor + pump only; dP columns stay empty).

1. Hardware checks:
   ```bash
   i2cdetect -y 1
   ```
   ```bash
   python -m tests.components.c01_bus_scan
   ```
   ```bash
   python -m tests.components.c02_flow
   ```
   ```bash
   python -m tests.components.c03_dp
   ```
   ```bash
   python -m tests.components.c07_pump --duty 30
   ```
**Pump supply voltage.** The pump is driven by its effective voltage, V_eff = duty × V_supply.
The gravimetric reference was taken at 7.4 V (`reference_v_supply` in `config/bench.yaml`). Measure
the supply at the TB6612 VM with the pump running and pass it as `--vsupply` to the pretest and
the sweep: each step's duty is scaled so it keeps the same V_eff (e.g. 30 % at 7.4 V → 28.5 % at
7.8 V), and the analysis compares flow with the gravimetric data at the same V_eff. Below about
7.4 V the top steps are capped at 100 % and print a warning; a battery that sags during a run
still shifts the flow, so use a bench supply or a charged pack and note VM at the start and end.

**Gravimetric reference** (about 20 min, open outlet into a beaker on the balance). The 2026 file
did not match the pump on 2026-12-07 (about 3× lower flow, supply voltage not recorded), so redo it
at a measured VM before T3:
```bash
python -m tests.bench.gravimetric --vsupply 7.8 --apply
```
It steps the effective voltage from 2.96 V down to 1.1 V, 120 s per point, logging the SLF3S;
you tare before and type the mass (mg) after each point. `--apply` points `config/bench.yaml` at
the new `reference/gravimetric_pump_<date>.csv` and sets `reference_v_supply` to the VM used.

**Low-range gravimetric** (1.0 → 0.5 V in 0.1 V steps, 120 s each, about 15 min). Same setup; each
point starts with a 0.3 s kick at 1.2 V because the pump only restarts from rest at about 0.50 V.
It writes `reference/gravimetric_pump_low_<date>.csv` and leaves the T3 reference alone:
```bash
python -m tests.bench.gravimetric_low --vsupply 7.8
```
Plot it with the main reference and the stall searches (kept out of the straight-line fit):
```bash
python -m analysis.pump_plot --low reference/gravimetric_pump_low_<date>.csv --stall data/<C07b runs>
```

2. **Pretest** (about 2 min): checks every device, zeros (chip1 vs datasheet ±1 %FSO), flow
   direction, flow vs gravimetric, chip ΔP > 0 (port 1 on the inlet), the flow stopping with the
   pump off, both dP channels valid in every row (P21) and chip2 unaffected by the pump (P22). Prints PASS/WARN/FAIL per check and GO/NO-GO:
   ```bash
   python -m tests.bench.t3_pretest --vsupply 7.8      # your measured VM
   ```
3. Rehearsal (about 3 min):
   ```bash
   python -m tests.bench.t3_sweep --quick --vsupply 7.8
   ```
4. The test: 3 runs back to back, about 20 min each:
   ```bash
   python -m tests.bench.t3_sweep --repeats 3 --vsupply 7.8 --operator "name"
   ```
   Ctrl-C stops the pump safely. To restart a crashed run at step N: `--resume-at N`.
5. Results (model, flow sensor vs gravimetric, workbook rows):
   ```bash
   python -m analysis.t3_fit data/<run1> data/<run2> data/<run3> --save
   ```
   The last line of step 4 prints this command with the folder names filled in.

Every script also runs on a laptop with `--sim`. Unit tests: `python -m pytest`.

Raw data goes to `data/` (ignored on the code branch). To keep it on GitHub, push the run folders
to the separate `bench-data` branch (big CSVs gzipped; the analysis reads them as they are):
```bash
python -m tools.push_data --dry-run
```
```bash
python -m tools.push_data
```
To process later: `git fetch origin bench-data`, `git worktree add ../MicroFlow-data bench-data`,
then point the analysis at `../MicroFlow-data/data/<run>`. Also copy the data to the shared folder.
