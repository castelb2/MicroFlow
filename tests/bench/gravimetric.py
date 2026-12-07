"""Gravimetric pump reference: beaker mass vs effective voltage, with the flow sensor logged.

Replaces reference/gravimetric_pump_2026.csv (supply voltage not recorded; ~3x lower flow than
the same pump gives now). Each point: tare the beaker, the pump runs for exactly --seconds at
one effective voltage while the SLF3S (and dP sensors) are logged, then you type the mass.

Setup (open outlet): saline cup -> pump -> SLF3S -> chip -> outlet tube over a beaker on the
balance. Cup and beaker at the same height (within ~2 cm). Line full and dripping before the first
tare; outlet tip fixed just above the beaker, not touching the liquid.

Usage (on the Pi):
  python -m tests.bench.gravimetric --vsupply 7.8            # measured VM, pump running
  python -m tests.bench.gravimetric --vsupply 7.8 --apply    # also point config at the new file
At each prompt: type the mass in mg (e.g. 2600.5), "redo" to repeat the point, "skip", or "quit".

Writes:
  data/<date>_GRAV_reference_rN/  samples.csv (every sensor row), points.csv, events, metadata
  reference/gravimetric_pump_<YYYYMMDD_HHMM>.csv  same columns as the 2026 file (+ VM, V_eff,
                                                  sensor mean), duty = duty at this VM
--apply sets bench.yaml t3.gravimetric_csv to the new file and t3.reference_v_supply to VM.
"""
import argparse
import csv
import math
import re
import sys
from datetime import datetime

from microflow import REPO_ROOT, config
from microflow.hardware import close_all, dp_names, open_hardware
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import RunningStats, SensorHub, sample_header

DEFAULT_V_EFF = [2.96, 2.5, 2.0, 1.5, 1.25, 1.1]     # descending, stall region last
REF_HEADER = ["Pump Rate", "Mass (of saline) in g", "Seconds", "Gravimetric Flow Rate (Qg) mL/min",
              "Volumetric Flow Rate (Q) mL/min", "Tubing ID (in mm)", "Uncertainty (mg)",
              "Supply VM (V)", "V_eff (V)", "SLF3S mean (uL/min)", "SLF3S SD (uL/min)", "Air samples"]
POINT_HEADER = ["point", "duty_pct", "v_supply", "v_eff", "seconds", "kick_v", "kick_s", "kick_excess_ul",
                "mass_mg", "q_grav_ul_min",
                "q_sensor_ul_min", "q_sensor_sd", "sensor_vs_grav_pct", "air_samples", "fluid_temp_c",
                "i2c_errors", "n", "status"]


def parse_mass(text: str):
    """Return mass in mg (float), or a command string ("redo", "skip", "quit"), or None if invalid."""
    t = text.strip().lower()
    if t in ("redo", "skip", "quit"):
        return t
    try:
        m = float(t)
    except ValueError:
        return None
    return m if 0 <= m < 100000 else None


def apply_to_config(ref_rel: str, v_supply: float) -> None:
    p = REPO_ROOT / "config" / "bench.yaml"
    s = p.read_text()
    s = re.sub(r"(?m)^(  gravimetric_csv: ).*$", rf"\g<1>{ref_rel}", s, count=1)
    s = re.sub(r"(?m)^(  reference_v_supply: )\S+(.*)$",
               rf"\g<1>{v_supply}    # measured VM during {ref_rel}", s, count=1)
    p.write_text(s)


def run(argv=None, ask=input, data_root=DATA_ROOT, ref_dir=None, ref_prefix="gravimetric_pump",
        run_name="reference") -> str:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--system", default="A")
    p.add_argument("--vsupply", type=float, required=True, help="measured pump supply VM (V), pump running")
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--v-eff", type=float, nargs="+", default=DEFAULT_V_EFF, help="effective voltages (V)")
    p.add_argument("--density", type=float, default=None, help="g/mL (default: bench.yaml, saline 1.005)")
    p.add_argument("--tubing-id-mm", default="", help="pump-head tube ID, for the record")
    p.add_argument("--uncertainty-mg", type=float, default=0.2,
                   help="balance uncertainty (mg), for the record (Mettler Toledo: 0.2)")
    p.add_argument("--kick-v", type=float, default=None,
                   help="start each point with a short kick at this V_eff (pump may not start from rest)")
    p.add_argument("--kick-s", type=float, default=0.3, help="kick length (s), part of --seconds")
    p.add_argument("--apply", action="store_true", help="point bench.yaml at the new reference file")
    p.add_argument("--sim", action="store_true")
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    sys_cfg, t3 = cfg["system"], cfg["bench"]["t3"]
    rho = a.density or t3["gravimetric_density_g_ml"]
    vmax = sys_cfg["pump"].get("max_v_eff") or math.inf
    points = [v for v in a.v_eff if v <= vmax + 1e-9]
    for v in a.v_eff:
        if v > vmax + 1e-9:
            print(f"skip V_eff {v} V: above the pump rating ({vmax} V)")

    clock, dev = open_hardware(cfg, sim=a.sim)
    dev["pump"].supply_v = a.vsupply
    names = dp_names(dev)
    stamp = datetime.now()
    run_ = Run("GRAV", run_name, sys_cfg["system"], clock, data_root=data_root,
               meta={"sim": a.sim, "v_supply": a.vsupply, "seconds": a.seconds, "density_g_ml": rho,
                     "v_eff_points": points, "balance_uncertainty_mg": a.uncertainty_mg, "kick_v": a.kick_v,
                     "kick_s": a.kick_s if a.kick_v else 0, "tubing_id_mm": a.tubing_id_mm,
                     "flow_sensor": {**sys_cfg["flow_sensor"], **getattr(dev["flow"], "info", {})},
                     "pump": sys_cfg["pump"], "method": "open outlet, beaker tared before each point, "
                     "pump on for exactly `seconds`; Q = mass / density / seconds"})
    hub = SensorHub(clock, dev, run_.csv("samples.csv", sample_header(names)),
                    sys_cfg["sampling"]["target_hz"], primary=sys_cfg.get("primary_dp"))
    pts = run_.csv("points.csv", POINT_HEADER)
    ref_rows, status = [], "ok"
    print(f"\nGravimetric reference at VM {a.vsupply} V, {a.seconds:g} s per point, "
          f"V_eff {', '.join(f'{v:g}' for v in points)} V"
          + (f", each started with a {a.kick_s:g} s kick at {a.kick_v:g} V" if a.kick_v else ""))
    thr = t3["stall_threshold_ul_min"]
    try:
        i = 0
        while i < len(points):
            v = points[i]
            duty = round(100 * v / a.vsupply, 3)
            ask(f"\nPoint {i + 1}/{len(points)}: V_eff {v} V (duty {duty} %). Empty beaker in place, "
                "TARE the balance, then ENTER to start... ")
            run_.event(f"point {i + 1} start: V_eff {v} duty {duty}")
            st = RunningStats()
            kick_s, kick_q = 0.0, 0.0
            if a.kick_v:
                ks = RunningStats()
                dev["pump"].set_duty(100 * a.kick_v / a.vsupply)
                hub.run_for(a.kick_s, i + 1, "kick", ks)
                kick_s, kick_q = a.kick_s, ks.mean_sd("flow")[0]
            dev["pump"].set_duty(duty)
            hub.run_for(a.seconds - kick_s, i + 1, "log", st)
            dev["pump"].stop()
            run_.event(f"point {i + 1} pump off")
            q, qsd = st.mean_sd("flow")
            temp, _ = st.mean_sd("temp")
            print(f"  pump off. SLF3S {q:.1f} ± {qsd:.1f} µL/min, air {st.air}, i2c errors {st.errors}")
            if q < thr:
                print(f"  WARNING: flow {q:.0f} µL/min is below the stall threshold ({thr} µL/min): "
                      "the pump stalled (type redo" + ("" if a.kick_v else ", or rerun with --kick-v 1.2") + ")")
            if st.air:
                print("  WARNING: air in line during this point: the sensor value is not valid (type redo)")
            while True:
                ans = parse_mass(ask("  Wait for the last drop. Mass in mg (or redo / skip / quit): "))
                if ans is not None:
                    break
                print("  not a number: type the mass in mg, e.g. 2600.5")
            run_.event(f"point {i + 1} entry: {ans}")
            if ans == "quit":
                status = "stopped by operator"
                break
            if ans == "redo":
                continue
            if ans == "skip":
                i += 1
                continue
            # kick: the extra volume pumped above the target flow during the kick is taken off
            excess = max(0.0, (kick_q - q) * kick_s / 60) if math.isfinite(kick_q) else 0.0   # µL
            qg = (ans / rho - excess) / a.seconds * 60                # µL/min (mg / (g/mL) = µL)
            err = (q - qg) / qg * 100 if qg > 0 else math.nan
            print(f"  beaker {qg:.1f} µL/min, sensor {q:.1f} µL/min ({err:+.1f} %)")
            pts.write([i + 1, duty, a.vsupply, v, a.seconds, a.kick_v or "", kick_s, f"{excess:.2f}", ans,
                       f"{qg:.2f}", f"{q:.2f}", f"{qsd:.2f}",
                       f"{err:.2f}", st.air, f"{temp:.2f}", st.errors, st.n, "ok"])
            ref_rows.append([f"{duty:g}%", f"{(ans - excess * rho) / 1000:.4f}",
                             f"{a.seconds:g}", f"{qg / 1000:.4f}", "",
                             a.tubing_id_mm, f"+/- {a.uncertainty_mg:g}", a.vsupply, v, f"{q:.1f}", f"{qsd:.1f}", st.air])
            i += 1
    except KeyboardInterrupt:
        status = "aborted (Ctrl-C)"
        print("\nStopped. Pump off.")
    finally:
        close_all(dev)
        run_.close(status)
    if not ref_rows:
        print("No points recorded.")
        return ""
    ref_dir = ref_dir or (REPO_ROOT / "reference")
    ref = ref_dir / f"{ref_prefix}_{stamp:%Y%m%d_%H%M}.csv"
    with open(ref, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(REF_HEADER)
        w.writerows(ref_rows)
    rel = ref.relative_to(REPO_ROOT) if ref.is_relative_to(REPO_ROOT) else ref
    print(f"\nSaved {run_.folder} and {rel}")
    if a.apply and ref.is_relative_to(REPO_ROOT):
        apply_to_config(str(rel), a.vsupply)
        print(f"config/bench.yaml: gravimetric_csv -> {rel}, reference_v_supply -> {a.vsupply}")
    else:
        print(f"To use it for T3: rerun with --apply, or set in config/bench.yaml\n"
              f"  gravimetric_csv: {rel}\n  reference_v_supply: {a.vsupply}")
    return str(ref)


def main(argv=None) -> bool:
    return bool(run(argv))


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
