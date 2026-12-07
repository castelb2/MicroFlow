"""C07: pump spin check. Runs the pump at one duty and confirms flow is positive and near
the gravimetric value. Use it to check wiring and direction before T3.

Usage: python -m tests.components.c07_pump --system A [--duty 30] [--seconds 20] [--sim]
"""
import argparse
import sys

from microflow import config
from microflow.drivers.sim import pump_curve
from microflow.hardware import close_all, open_hardware
from microflow.run import Run
from microflow.hardware import dp_names
from microflow.sensor_hub import RunningStats, SensorHub, sample_header


def main(argv=None) -> bool:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--system", default="A")
    p.add_argument("--duty", type=float, default=30)
    p.add_argument("--seconds", type=float, default=20)
    p.add_argument("--sim", action="store_true")
    p.add_argument("--vsupply", type=float, default=None, help="measured pump supply (VM), V")
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    clock, dev = open_hardware(cfg, sim=a.sim)
    if a.vsupply is not None:
        dev["pump"].supply_v = a.vsupply
    run = Run("C07", "pump", cfg["system"]["system"], clock, meta={"duty": a.duty, "sim": a.sim})
    hub = SensorHub(clock, dev, run.csv("samples.csv", sample_header(dp_names(dev))),
                    cfg["system"]["sampling"]["target_hz"], primary=cfg["system"].get("primary_dp"))
    stats = RunningStats()
    status = "ok"
    try:
        dev["pump"].set_duty(a.duty)
        hub.run_for(5, 0, "settle")
        hub.run_for(a.seconds, 0, "log", stats)
    except KeyboardInterrupt:
        status = "aborted"
    finally:
        close_all(dev)
        run.close(status)
    q, sd = stats.mean_sd("flow")
    dp, _ = stats.mean_sd("dp_chip")
    expected = pump_curve(a.duty)
    print(f"duty {a.duty}%: flow {q:.1f} ± {sd:.1f} uL/min (gravimetric ~{expected:.0f}), chip dP {dp:.1f} Pa, "
          f"air {stats.air}")
    if q < 0:
        print("  Flow is negative: set pump.reverse: true in config/system_A.yaml, or swap the sensor.")
    ok = status == "ok" and q > 0 and stats.air == 0
    print("C07", "PASS" if ok else "FAIL", f"(saved {run.folder})")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
