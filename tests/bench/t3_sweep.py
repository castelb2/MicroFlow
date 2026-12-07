"""T3 (rev 2): pump duty sweep that repeats the gravimetric test points.

Loop: pump -> SLF3S-1300F -> PDMS chip 1 -> pump. AMS "chip1" sits across chip 1
(port 1 inlet, port 2 outlet) and reads its dP directly. AMS "chip2" (both ports open until
chip 2 is plumbed) is logged in the same sample rows to prove one Pi reads both channels.
Logs flow, fluid temperature, air flag, every dP channel, and read time per row.
Run tests.bench.t3_pretest first.

Each run, descending (pump never restarts from rest near stall):
  pump off (zero) -> 38, 34, 30 % -> 27.0 ... 15.0 % in 0.5 % steps
  -> 14.0 ... 5.5 % in 0.5 % steps (low region and stall) -> pump off (zero drift)
  (plan rev 3 in config/bench.yaml: 2.96 V down to 0.43 V at 7.8 V; about 25 min per run)
Steps are effective voltages: the duties are at reference_v_supply (7.8 V, the gravimetric
test). With --vsupply V the duty becomes ref_duty x 7.8 / V, so V_eff (and flow) stay the same.
At each point: settle (logged, phase=settle) then log (phase=log, used for statistics).

Usage (on the Pi, from the repo root):
  python -m tests.bench.t3_sweep --system A --repeats 3
  python -m tests.bench.t3_sweep --quick           # short rehearsal
  python -m tests.bench.t3_sweep --sim --quick     # laptop, simulated hardware
  python -m tests.bench.t3_sweep --resume-at 12    # restart a crashed run at step 12
Then: python -m analysis.t3_fit data/<run folders>
"""
import argparse
import math
import sys
from dataclasses import dataclass

from microflow import config
from microflow.hardware import close_all, dp_names, open_hardware
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import RunningStats, SensorHub, sample_header

OPEN_SHIFT_WARN_PA = 5        # an open (unplumbed) sensor moving more than this from its zero


def step_header(names) -> list:
    cols = ["step", "segment", "duty_pct", "v_eff", "t_start_s", "t_log_start_s", "t_end_s",
            "n_log", "flow_mean", "flow_sd", "dp_chip_mean", "dp_chip_sd"]
    for n in names:
        cols += [f"{n}_mean", f"{n}_sd", f"{n}_valid", f"{n}_floor"]
    return cols + ["air_samples", "read_ms_mean", "read_ms_max"]


@dataclass
class Step:
    index: int
    segment: str      # zero_start | coarse | fine | near_stall | zero_end
    duty_pct: float   # duty actually set at this supply voltage
    settle_s: float
    log_s: float
    v_eff: float = 0.0       # target effective voltage = ref_duty/100 x reference_v_supply
    ref_duty_pct: float = 0.0


def duty_for(ref_duty_pct: float, v_ref: float, v_supply: float) -> float:
    """Duty giving the same V_eff as ref_duty_pct did at v_ref; capped at 100 %."""
    return min(100.0, ref_duty_pct * v_ref / v_supply)


def build_steps(t3: dict, quick: bool = False, v_supply: float = None, max_v_eff: float = None) -> list:
    """Step plan. Steps whose V_eff is above max_v_eff (pump rating) are left out."""
    timing = dict(t3["quick"]) if quick else {k: t3[k] for k in ("settle_s", "log_s", "zero_s")}
    settle, log, zero = timing["settle_s"], timing["log_s"], timing["zero_s"]
    f = t3["fine"]
    n_fine = int(round((f["start"] - f["stop"]) / f["step"])) + 1
    fine = [round(f["start"] - i * f["step"], 3) for i in range(n_fine)]
    plan = [("zero_start", 0.0, 0.0, zero)]
    plan += [("coarse", d, settle, log) for d in t3["coarse_pct"]]
    plan += [("fine", d, settle, log) for d in fine]
    plan += [("near_stall", d, settle, log) for d in t3["near_stall_pct"]]
    plan += [("zero_end", 0.0, 0.0, zero)]
    v_ref = t3["reference_v_supply"]
    v_supply = v_ref if v_supply is None else v_supply
    if max_v_eff:
        plan = [p for p in plan if p[1] / 100 * v_ref <= max_v_eff + 1e-9]
    return [Step(i, seg, round(duty_for(d, v_ref, v_supply), 4), s, l, d / 100 * v_ref, d)
            for i, (seg, d, s, l) in enumerate(plan)]


def run_once(cfg, steps, args, repeat_no, resume_at=0, data_root=DATA_ROOT) -> str:
    sys_cfg = cfg["system"]
    v_supply = args.vsupply if args.vsupply is not None else sys_cfg["pump"]["supply_v"]
    need = ("pump", "flow") if args.no_dp else None
    clock, dev = open_hardware(cfg, sim=args.sim, need=need)
    dev["pump"].supply_v = v_supply                    # duty cap (and the sim pump) use it
    names = dp_names(dev)
    roles = {n: sys_cfg["dp_sensors"][n].get("role", "chip") for n in names}
    meta = {"fluid": "0.9% saline", "operator": args.operator, "notes": args.notes,
            "sim": args.sim, "quick": args.quick, "repeat": repeat_no, "resume_at": resume_at,
            "v_supply": v_supply, "reference_v_supply": cfg["bench"]["t3"]["reference_v_supply"],
            "pwm_hz": sys_cfg["pump"]["pwm_hz"],
            "flow_sensor": {**sys_cfg["flow_sensor"], **getattr(dev["flow"], "info", {})},
            "dp_sensors": {n: sys_cfg["dp_sensors"][n] for n in names}, "primary_dp": sys_cfg.get("primary_dp"),
            "no_dp": args.no_dp, "pump": sys_cfg["pump"],
            "target_hz": sys_cfg["sampling"]["target_hz"],
            "steps": [s.__dict__ for s in steps]}
    run = Run("T3", "sweep", sys_cfg["system"], clock, meta=meta, data_root=data_root)
    samples = run.csv("samples.csv", sample_header(names))
    step_csv = run.csv("steps.csv", step_header(names))
    hub = SensorHub(clock, dev, samples, sys_cfg["sampling"]["target_hz"], sys_cfg.get("primary_dp"))
    open_zero = {}
    status = "ok"
    print(f"\n=== {run.name}  (repeat {repeat_no}, {len(steps)} steps, V_supply {v_supply} V) ===")
    try:
        for st in steps:
            if st.index < resume_at:
                continue
            dev["pump"].set_duty(st.duty_pct)
            run.event(f"step {st.index} {st.segment} duty {st.duty_pct}")
            t_start = clock.now()
            hub.run_for(st.settle_s, st.index, "settle")
            t_log = clock.now()
            stats = RunningStats()
            hub.run_for(st.log_s, st.index, "log", stats)
            t_end = clock.now()
            fm, fsd = stats.mean_sd("flow")
            dm, dsd = stats.mean_sd("dp_chip")
            row = [st.index, st.segment, f"{st.duty_pct:.4f}", f"{st.duty_pct / 100 * v_supply:.4f}",
                   f"{t_start:.3f}", f"{t_log:.3f}", f"{t_end:.3f}", stats.n, f"{fm:.3f}", f"{fsd:.3f}",
                   f"{dm:.3f}", f"{dsd:.3f}"]
            warn, chans = [], []
            for n in names:
                m, sd = stats.mean_sd(n)
                v = stats.valid_fraction(n)
                row += [f"{m:.3f}", f"{sd:.3f}", f"{v:.4f}", stats.floor.get(n, 0)]
                chans.append(f"{n} {m:7.1f}")
                if v < 0.99:
                    warn.append(f"{n} MISSING {1 - v:.0%}")
                if roles[n] == "open":
                    if n not in open_zero:            # first logged step = pump-off zero
                        open_zero[n] = m
                    elif abs(m - open_zero[n]) > OPEN_SHIFT_WARN_PA:
                        warn.append(f"{n}(open) SHIFT {m - open_zero[n]:+.1f}")
                elif st.duty_pct > 0 and stats.floor.get(n, 0) > 0.05 * stats.n:
                    warn.append(f"{n} AT FLOOR (ports swapped?)")
            rm, _ = stats.mean_sd("read_ms")
            step_csv.write(row + [stats.air, f"{rm:.2f}", f"{stats.max.get('read_ms', math.nan):.2f}"])
            if stats.air:
                warn.append(f"AIR-IN-LINE x{stats.air}")
            if st.duty_pct > 0 and not math.isnan(fm) and fm < cfg["bench"]["t3"]["stall_threshold_ul_min"]:
                warn.append("STALLED")
            print(f"[{st.index:3d}/{len(steps) - 1}] {st.segment:10s} duty {st.duty_pct:6.2f}% "
                  f"V_eff {st.duty_pct / 100 * v_supply:5.3f} V  "
                  f"Q {fm:8.1f} ± {fsd:5.1f} uL/min  " + "  ".join(chans) + f" Pa  n={stats.n}"
                  + ("  " + " ".join(warn) if warn else ""))
            if stats.air:
                run.event(f"air-in-line flagged in {stats.air} samples at step {st.index}")
    except KeyboardInterrupt:
        status = "aborted (Ctrl-C)"
        print("\nStopped by operator. Pump off.")
    except Exception as e:
        status = f"error: {e}"
        print(f"\nERROR: {e}. Pump off.")
    finally:
        close_all(dev)
        run.event(f"overruns {hub.overruns}, i2c errors {hub.errors}")
        run.close(status, notes=args.notes)
    print(f"Saved {run.folder}  status: {status}  overruns {hub.overruns}  i2c errors {hub.errors}")
    if status != "ok":
        raise SystemExit(1)
    return str(run.folder)


def main(argv=None, data_root=DATA_ROOT) -> list:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--system", default="A")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--quick", action="store_true", help="short dwell times (rehearsal)")
    p.add_argument("--sim", action="store_true", help="simulated hardware")
    p.add_argument("--resume-at", type=int, default=0, help="first step index (first repeat only)")
    p.add_argument("--vsupply", type=float, default=None, help="pump supply voltage (V)")
    p.add_argument("--operator", default="")
    p.add_argument("--notes", default="")
    p.add_argument("--no-dp", action="store_true",
                   help="run without the AMS5915 dP sensors (flow sensor + pump only); dP columns stay NaN")
    p.add_argument("--yes", action="store_true", help="skip the start prompt")
    args = p.parse_args(argv)

    cfg = config.load(args.system)
    t3 = cfg["bench"]["t3"]
    v_supply = args.vsupply if args.vsupply is not None else cfg["system"]["pump"]["supply_v"]
    vmax = cfg["system"]["pump"].get("max_v_eff")
    steps = build_steps(t3, args.quick, v_supply, vmax)
    skipped = len(build_steps(t3, args.quick, v_supply)) - len(steps)
    if skipped:
        print(f"Pump rated {vmax} V: {skipped} step(s) above that V_eff left out "
              f"(pump.max_v_eff in config/system_{args.system}.yaml)")
    capped = [s for s in steps if s.duty_pct >= 100 and s.ref_duty_pct * t3["reference_v_supply"] > 100 * v_supply]
    print(f"V_supply {v_supply} V (reference {t3['reference_v_supply']} V): duties scaled by "
          f"{t3['reference_v_supply'] / v_supply:.3f} to keep V_eff")
    if capped:
        print(f"WARNING: supply too low for {len(capped)} step(s): capped at 100 % "
              f"(V_eff {v_supply} V instead of up to {max(s.v_eff for s in capped):.2f} V)")
    total = sum(s.settle_s + s.log_s for s in steps)
    print(f"T3 sweep: {len(steps)} steps, {total / 60:.1f} min per run, {args.repeats} run(s) "
          f"= {total * args.repeats / 60:.0f} min")
    if not (args.yes or args.sim):
        print("Before starting: loop primed (no bubbles, air flag clear), chip level, taps at the same height.")
        input("Press ENTER to start (Ctrl-C to cancel)... ")
    folders = []
    for rep in range(1, args.repeats + 1):
        folders.append(run_once(cfg, steps, args, rep, args.resume_at if rep == 1 else 0, data_root))
    print("\nDone. Analyse with:\n  python -m analysis.t3_fit " + " ".join(folders))
    return folders


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
