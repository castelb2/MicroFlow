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

Flow loop: **pump → SLF3S-1300F → AMS (dp_in) → PDMS chip → AMS (dp_out) → pump**.
Each AMS5915 has its + port on the fluid tap and its − port open to the room; chip ΔP = dp_in − dp_out.

Wiring (system A):

| Part | Power | I²C | Bus |
|------|-------|-----|-----|
| SLF3S-1300F | **3.3 V** | SDA GPIO2, SCL GPIO3 | 1 (0x08) |
| AMS5915 dp_in (chip inlet) | its rated supply | **SDA GPIO4, SCL GPIO5** | **3 (0x28)** |
| AMS5915 dp_out (chip outlet) | its rated supply | SDA GPIO2, SCL GPIO3 | 1 (0x28) |
| TB6612 | VM 7.4 V, VCC 3.3 V | PWMA GPIO18, AIN1 GPIO23, AIN2 GPIO24, STBY GPIO22 | — |

Both AMS5915 parts answer at 0x28, so dp_in sits on its own bus (`i2c-gpio` overlay above; the hardware `i2c3` overlay exists only on a Pi 4).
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
2. **Pretest** (about 2 min): checks every device, zeros, tap level, flow direction, flow vs
   gravimetric, pressure falling across the chip, outlet clipping, and the flow stopping with the
   pump off. Prints PASS/WARN/FAIL per check and GO/NO-GO:
   ```bash
   python -m tests.bench.t3_pretest
   ```
3. Rehearsal (about 3 min):
   ```bash
   python -m tests.bench.t3_sweep --quick
   ```
4. The test: 3 runs back to back, about 20 min each:
   ```bash
   python -m tests.bench.t3_sweep --repeats 3 --operator "name"
   ```
   Ctrl-C stops the pump safely. To restart a crashed run at step N: `--resume-at N`.
5. Results (model, flow sensor vs gravimetric, workbook rows):
   ```bash
   python -m analysis.t3_fit data/<run1> data/<run2> data/<run3> --save
   ```
   The last line of step 4 prints this command with the folder names filled in.

Every script also runs on a laptop with `--sim`. Unit tests: `python -m pytest`.

Raw data goes to `data/` (not in git); copy it to the shared folder.
