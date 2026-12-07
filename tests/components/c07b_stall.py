"""C07b: pump stall search. Finds the effective voltage where the pump stops (going down) and
where it starts again from rest (going up). No beaker: run it in the closed loop.

  1. Pump off zero (flow offset).
  2. Down: start well above stall, step V_eff down until the flow stays below the stall threshold
     for --stalled-steps steps in a row (motor not left stalled longer than needed).
  3. Up: from the last stalled voltage, step V_eff up from rest until the pump runs again
     (start-up needs more voltage than keeping it turning).

Usage (on the Pi, loop primed):
  python -m tests.components.c07b_stall --vsupply 7.8
  python -m tests.components.c07b_stall --vsupply 7.8 --start 1.1 --stop 0.4 --step 0.05
Writes data/<date>_C07b_stall_rN/ with samples.csv, steps.csv, metadata.
"""
import argparse
import math
import sys

from microflow import config
from microflow.hardware import close_all, open_hardware
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import RunningStats, SensorHub, sample_header

STEP_HEADER = ["step", "direction", "v_eff", "duty_pct", "flow_mean", "flow_sd", "n", "air", "running"]


def main(argv=None, data_root=DATA_ROOT) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--system", default="A")
    p.add_argument("--vsupply", type=float, required=True, help="measured pump supply VM (V)")
    p.add_argument("--start", type=float, default=1.2, help="first V_eff going down (V)")
    p.add_argument("--stop", type=float, default=0.3, help="lowest V_eff (V)")
    p.add_argument("--step", type=float, default=0.05, help="V_eff step (V)")
    p.add_argument("--settle", type=float, default=5)
    p.add_argument("--log", type=float, default=10)
    p.add_argument("--stalled-steps", type=int, default=2, help="stop going down after this many")
    p.add_argument("--sim", action="store_true")
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    thr = cfg["bench"]["t3"]["stall_threshold_ul_min"]
    clock, dev = open_hardware(cfg, sim=a.sim, need=("pump", "flow"))
    pump = dev["pump"]
    pump.supply_v = a.vsupply
    run = Run("C07b", "stall", cfg["system"]["system"], clock, data_root=data_root,
              meta={"sim": a.sim, "v_supply": a.vsupply, "start": a.start, "stop": a.stop, "step": a.step,
                    "settle_s": a.settle, "log_s": a.log, "stall_threshold_ul_min": thr})
    hub = SensorHub(clock, dev, run.csv("samples.csv", sample_header([])), cfg["system"]["sampling"]["target_hz"])
    steps = run.csv("steps.csv", STEP_HEADER)
    res = {"stall_v": None, "last_running_v": None, "restart_v": None}
    status, k = "ok", 0

    def point(v, direction, settle):
        nonlocal k
        k += 1
        duty = 100 * v / a.vsupply
        pump.set_duty(duty)
        hub.run_for(settle, k, "settle")
        st = RunningStats()
        hub.run_for(a.log, k, "log", st)
        q, sd = st.mean_sd("flow")
        q -= zero
        running = q >= thr
        steps.write([k, direction, f"{v:.3f}", f"{duty:.3f}", f"{q:.1f}", f"{sd:.1f}", st.n, st.air, int(running)])
        print(f"  {direction:4s} V_eff {v:5.3f} V  duty {duty:5.2f} %  Q {q:7.1f} ± {sd:6.1f} µL/min"
              f"{'' if running else '   STALLED'}{f'  AIR {st.air}' if st.air else ''}")
        return running

    try:
        pump.stop()
        zs = RunningStats()
        print("pump off 10 s (zero)...")
        hub.run_for(10, 0, "zero", zs)
        zero = zs.mean_sd("flow")[0]
        print(f"  flow zero {zero:.2f} µL/min")

        print("Going down (pump kept turning from the step above):")
        n_steps = int(round((a.start - a.stop) / a.step)) + 1
        stalled = 0
        v = a.start
        for i in range(n_steps):
            v = round(a.start - i * a.step, 4)
            if point(v, "down", a.settle):
                res["last_running_v"], stalled = v, 0
            else:
                stalled += 1
                if res["stall_v"] is None:
                    res["stall_v"] = v
                if stalled >= a.stalled_steps:
                    break
        pump.stop()
        hub.run_for(3, 0, "rest")

        if res["stall_v"] is not None:
            print("Going up from rest (pump stopped 3 s before each step):")
            v = res["stall_v"]
            while v <= a.start + 1e-9:
                if point(v, "up", a.settle):
                    res["restart_v"] = v
                    break
                pump.stop()
                hub.run_for(3, 0, "rest")
                v = round(v + a.step, 4)
    except KeyboardInterrupt:
        status = "aborted (Ctrl-C)"
        print("\nStopped. Pump off.")
    finally:
        close_all(dev)
        run.close(status)

    def fmt(x):
        return "not found" if x is None else f"{x:.3f} V (duty {100 * x / a.vsupply:.2f} % at {a.vsupply} V)"
    print(f"\nLowest running V_eff (going down): {fmt(res['last_running_v'])}")
    print(f"Stall V_eff (first stalled step):   {fmt(res['stall_v'])}")
    print(f"Restart V_eff from rest (going up): {fmt(res['restart_v'])}")
    if res["stall_v"] is None:
        print(f"No stall down to {a.stop} V: lower --stop.")
    print(f"Saved {run.folder}")
    res["folder"] = str(run.folder)
    return res


if __name__ == "__main__":
    out = main()
    sys.exit(0 if out.get("stall_v") is not None else 1)
