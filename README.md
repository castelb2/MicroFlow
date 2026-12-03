# MicroFlow
Code for the Microflow (µ-Flow) parabolic-flight payload: Raspberry Pi 4 controlled microfluidic chip with
flow and differential-pressure sensors, IMU, peristaltic pump and microscope camera.

Design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · Tonight's plan: [`docs/plans/T3_tonight.md`](docs/plans/T3_tonight.md) ·
Deletions: [`DELETE_LOG.md`](DELETE_LOG.md)

## Set up the Pi (once)

```bash
sudo raspi-config nonint do_i2c 0
echo "dtparam=i2c_arm_baudrate=400000" | sudo tee -a /boot/firmware/config.txt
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

Wiring (system A): SLF3S-1300F on **3.3 V** + SDA/SCL/GND; AMS5915 + SDA/SCL/GND;
TB6612 PWMA = GPIO18, AIN1 = GPIO23, AIN2 = GPIO24, STBY = GPIO22, VM = 7.4 V, pump on A01/A02.
All numbers are in `config/system_A.yaml` and `config/bench.yaml`.

## Run T3 (pump duty sweep, flow sensor + pump + dP sensor)

Run everything from the repo folder with the venv active (`source .venv/bin/activate`).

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
2. Rehearsal (about 3 min):
   ```bash
   python -m tests.bench.t3_sweep --quick
   ```
3. The test: 3 runs back to back, about 20 min each:
   ```bash
   python -m tests.bench.t3_sweep --repeats 3 --operator "name"
   ```
   Ctrl-C stops the pump safely. To restart a crashed run at step N: `--resume-at N`.
4. Results (model, flow sensor vs gravimetric, workbook rows):
   ```bash
   python -m analysis.t3_fit data/<run1> data/<run2> data/<run3> --save
   ```
   The last line of step 3 prints this command with the folder names filled in.

Every script also runs on a laptop with `--sim`. Unit tests: `python -m pytest`.

Raw data goes to `data/` (not in git); copy it to the shared folder.
