"""C03b: AMS5915 check/calibration only (no pump, no flow sensor).

  python -m tests.components.c03b_ams_check            live readout (Ctrl+C to stop)
  python -m tests.components.c03b_ams_check --zero     10 s zero, both ports open to room air
  python -m tests.components.c03b_ams_check --sweep
        zero, then type each measured depth h (cm) going up and back down; fits
        reading vs rho*g*h per sensor (gain, offset, linearity, hysteresis).
  python -m tests.components.c03b_ams_check --column 10
        zero, then each sensor on an AIR-filled tube dipped into 0.9 % saline so the liquid
        level inside the tube is 10 cm below the surface -> expect rho*g*h = 986 Pa.
        Keeps the sensor dry. Procedure and sources: docs/procedures/C03b_AMS_check.md

Options: --only <name> (chip1 or chip2, names from config dp_sensors), --seconds N, --density KG_M3, --sim.
Results (same timestamp): data/ams_check_<ts>.csv      one row per point (averages, fits)
                          data/ams_check_<ts>_raw.csv  every sample read (counts, Pa, deg C, errors, events)
                          data/ams_check_<ts>_meta.json settings, constants, git commit, host, times
"""
import argparse
import csv
import json
import platform
import math
import os
import sys
from datetime import datetime, timezone

from microflow import config
from microflow.hardware import build_hardware, close_all, open_all
from microflow.run import DATA_ROOT, _git_commit

SALINE_RHO = 1005.0            # 0.9 % NaCl, kg/m3 at ~20-23 C (CRC Handbook NaCl(aq) table)
G = 9.81                       # m/s2
# AMS 5915 datasheet Rev. 4.1, Table 4: total accuracy at 25 C, low pressure ranges
# (10 mbar < p <= 100 mbar) = +-1.0 %FSO, including offset, span, nonlinearity, pressure
# hysteresis and repeatability (Specification note 5). For the -0100-D: 1 % x 10 000 Pa = 100 Pa.
ACCURACY_FSO = 0.010
DEPTH_UNC_CM = 0.2             # how well h is set/read by hand (ruler, meniscus)
ZERO_SD_MAX_PA = 10            # engineering judgement: noisier than this at rest = suspect


class RawLog:
    """Every sample and operator event, unprocessed, flushed after each point."""
    HEADER = ["t_s", "utc", "point", "test", "depth_cm", "phase", "sensor",
              "counts", "dp_pa", "temp_c", "at_floor", "error", "event"]

    def __init__(self, path, clock):
        self.clock, self.f = clock, open(path, "w", newline="")
        self.w = csv.writer(self.f)
        self.w.writerow(self.HEADER)
        self.point = 0

    def _row(self, ctx, sensor="", r=None, error="", event=""):
        self.w.writerow([f"{self.clock.now():.4f}", datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                         self.point, ctx.get("test", ""), ctx.get("depth_cm", ""), ctx.get("phase", ""), sensor,
                         r.counts if r else "", f"{r.dp_pa:.3f}" if r else "", f"{r.temp_c:.3f}" if r else "",
                         int(r.at_floor) if r else "", error, event])

    def sample(self, ctx, sensor, r=None, error=""):
        self._row(ctx, sensor, r, error)

    def event(self, text, ctx=None):
        self._row(ctx or {}, event=text)
        self.flush()

    def flush(self):
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self):
        self.f.close()


def average(clock, dev, seconds, hz=50, raw=None, ctx=None, name=""):
    vals, temps, floor, errs = [], [], 0, 0
    if raw:
        raw.point += 1
    t_end = clock.now() + seconds
    while clock.now() < t_end:
        try:
            r = dev.read()
            vals.append(r.dp_pa)
            temps.append(r.temp_c)
            floor += r.at_floor
            if raw:
                raw.sample(ctx or {}, name, r)
        except OSError as e:
            errs += 1
            if raw:
                raw.sample(ctx or {}, name, error=str(e))
        clock.sleep(1 / hz)
    if raw:
        raw.flush()
    n = len(vals)
    m = sum(vals) / n if n else math.nan
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1)) if n > 1 else math.nan
    return {"n": n, "mean_pa": m, "sd_pa": sd, "temp_c": sum(temps) / n if n else math.nan,
            "floor_frac": floor / n if n else math.nan, "i2c_errors": errs}


def live(clock, devs):
    print("Live readout (Pa, deg C). Ctrl+C to stop.")
    print("  ".join(f"{k:>18s}" for k in devs))
    try:
        while True:
            cells = []
            for d in devs.values():
                try:
                    r = d.read()
                    cells.append(f"{r.dp_pa:9.1f} Pa {r.temp_c:5.1f}C" + ("*" if r.at_floor else " "))
                except OSError as e:
                    cells.append(f"{'ERR ' + str(e)[:14]:>18s}")
            print("  ".join(cells))
            clock.sleep(0.5)
    except KeyboardInterrupt:
        print("\n(* = at sensor floor: pressure at or below zero)")


def sweep(clock, devs, acc, a, ask, rows, raw=None):
    """Operator types each measured depth; both sensors logged at every point."""
    import numpy as np
    print("\nSWEEP: both IN ports on one air line (T). At each step set the depth, measure h =")
    print("saline surface minus saline level INSIDE the dip tube, type h in cm, ENTER.")
    print("Go up (e.g. 0,1,2,...) then back down. 'undo' drops the last point, 'done' finishes.")
    pts, h_max = [], -1.0
    while True:
        txt = ask("h (cm) or 'done': ").strip().lower()
        if txt == "":
            continue                              # a stray ENTER must not end the sweep
        if txt in ("done", "q"):
            break
        if txt == "undo":
            if pts:
                last = pts[-1]["depth_cm"]
                del pts[-len(devs):]              # one row per sensor per point
                if raw:
                    raw.event(f"undo: operator dropped point at h={last:g} cm (samples kept above)")
                print(f"  dropped h = {last:g} cm")
            continue
        try:
            h = float(txt)
        except ValueError:
            print("  type a number like 3.5, 'undo' or 'done'")
            continue
        if not 0 <= h <= 30:
            if ask(f"  h = {h:g} cm is outside 0-30 cm. Type it again to confirm: ").strip() != txt:
                print("  ignored")
                if raw:
                    raw.event(f"rejected entry '{txt}' (outside 0-30 cm, not confirmed)")
                continue
        phase = "up" if h >= h_max - 0.05 else "down"
        h_max = max(h_max, h)
        expect = a.density * G * h / 100
        line = f"  h {h:5.2f} cm  expected {expect:7.1f} Pa  {phase:4s}"
        for name, d in devs.items():
            m = average(clock, d, a.seconds, raw=raw, name=name,
                        ctx={"test": "sweep", "depth_cm": h, "phase": phase})
            pts.append({"sensor": name, "test": "sweep", "depth_cm": h, "phase": phase,
                        "density": a.density, "expected_pa": expect, **m,
                        "error_raw_pa": m["mean_pa"] - expect})
            line += f"   {name} {m['mean_pa']:7.1f} ({m['mean_pa'] - expect:+6.1f})"
        print(line)
    rows += pts
    ok = True
    print()
    for name in devs:
        P = [p for p in pts if p["sensor"] == name]
        if len(P) < 3:
            print(f"{name}: fewer than 3 points, no fit")
            ok = False
            continue
        x = np.array([p["expected_pa"] for p in P])
        y = np.array([p["mean_pa"] for p in P])
        gain, off = np.polyfit(x, y, 1)
        res = y - (gain * x + off)
        r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum() if y.std() > 0 else float("nan")
        limit = acc[name] + a.density * G * a.depth_unc / 100
        worst = max(abs(p["error_raw_pa"]) for p in P)
        hyst = []
        for u in [p for p in P if p["phase"] == "up"]:
            dn = [p for p in P if p["phase"] == "down" and abs(p["depth_cm"] - u["depth_cm"]) <= 0.3]
            if dn:
                hyst.append(abs(dn[0]["mean_pa"] - u["mean_pa"]))
        good = worst <= limit
        ok &= good
        print(f"{'PASS' if good else 'FAIL'}  {name}: gain {gain:.4f}  offset {off:+6.1f} Pa  R2 {r2:.5f}  "
              f"max |fit resid| {abs(res).max():5.1f} Pa  worst |error| {worst:5.1f} Pa (limit +-{limit:.0f})"
              + (f"  hysteresis max {max(hyst):4.1f} Pa" if hyst else ""))
        rows.append({"sensor": name, "test": "sweep_fit", "gain": gain, "offset_pa": off, "r2": r2,
                     "max_resid_pa": float(abs(res).max()), "worst_error_pa": worst, "limit_pa": limit,
                     "hysteresis_max_pa": max(hyst) if hyst else float("nan"), "n": len(P), "pass": good})
    if len(devs) == 2:
        names = list(devs)
        P0 = [p for p in pts if p["sensor"] == names[0]]
        P1 = [p for p in pts if p["sensor"] == names[1]]
        if len(P0) == len(P1) and len(P0) >= 3:
            d = np.array([u["mean_pa"] - v["mean_pa"] for u, v in zip(P0, P1)])
            g01, o01 = np.polyfit([v["mean_pa"] for v in P1], [u["mean_pa"] for u in P0], 1)
            print(f"\n{names[0]} - {names[1]} (same pressure, independent of depth error): "
                  f"mean {d.mean():+.1f} Pa, SD {d.std(ddof=1):.1f} Pa; gain {names[0]}/{names[1]} {g01:.4f}")
            rows.append({"sensor": f"{names[0]}-{names[1]}", "test": "sweep_agreement", "offset_pa": float(d.mean()),
                         "max_resid_pa": float(d.std(ddof=1)), "gain": g01, "n": len(d)})
    return ok


def main(argv=None, ask=input, data_root=DATA_ROOT) -> bool:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--system", default="A")
    p.add_argument("--zero", action="store_true")
    p.add_argument("--column", type=float, default=None, metavar="CM")
    p.add_argument("--sweep", action="store_true", help="multi-depth sweep (type each h)")
    p.add_argument("--only", metavar="NAME", help="one sensor from config dp_sensors (chip1, chip2)")
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--depth-unc", type=float, default=DEPTH_UNC_CM, help="depth uncertainty, cm")
    p.add_argument("--density", type=float, default=SALINE_RHO, help="column liquid density, kg/m3")
    p.add_argument("--sim", action="store_true")
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    if a.only and a.only not in cfg["system"]["dp_sensors"]:
        p.error(f"--only must be one of {', '.join(cfg['system']['dp_sensors'])}")
    names = [a.only] if a.only else list(cfg["system"]["dp_sensors"])
    clock, devs = build_hardware(cfg, sim=a.sim, need=tuple(names))
    errors = open_all(devs, strict=False)
    for name, e in errors.items():
        c = cfg["system"]["dp_sensors"][name]
        print(f"FAIL  {name} (bus {c['bus']}, 0x{c['address']:02X}) not answering: {e}")
    if not devs:
        return False
    rows, ok = [], not errors
    stamp = datetime.now()
    base = data_root / f"ams_check_{stamp:%Y%m%d_%H%M%S}"
    raw = None
    dps = cfg["system"]["dp_sensors"]
    acc = {n: ACCURACY_FSO * (dps[n]["p_max_mbar"] - dps[n]["p_min_mbar"]) * 100 for n in devs}
    try:
        if not (a.zero or a.sweep) and a.column is None:
            live(clock, devs)
            return ok
        data_root.mkdir(parents=True, exist_ok=True)
        raw = RawLog(f"{base}_raw.csv", clock)
        meta = {"test": "C03b AMS5915 check", "start_utc": datetime.now(timezone.utc).isoformat(),
                "host": platform.node(), "git_commit": _git_commit(), "args": vars(a),
                "sensors": {n: cfg["system"]["dp_sensors"][n] for n in devs}, "open_errors": errors,
                "constants": {"g_m_s2": G, "density_kg_m3": a.density, "accuracy_fso": ACCURACY_FSO,
                              "accuracy_source": "AMS 5915 datasheet Rev. 4.1, Table 4 (low ranges, 25 C)",
                              "depth_unc_cm": a.depth_unc, "zero_sd_max_pa": ZERO_SD_MAX_PA,
                              "sample_hz_target": 50, "seconds_per_point": a.seconds}}
        raw.event("start")
        ask("Both ports of every sensor open to room air, tubes still. ENTER to zero... ")
        zero = {}
        for name, d in devs.items():
            z = average(clock, d, a.seconds, raw=raw, name=name, ctx={"test": "zero", "depth_cm": 0})
            zero[name] = z["mean_pa"]
            good = (z["n"] > 0 and abs(z["mean_pa"]) <= acc[name] and z["sd_pa"] <= ZERO_SD_MAX_PA
                    and z["i2c_errors"] == 0)
            ok &= good
            print(f"{'PASS' if good else 'FAIL'}  {name} zero {z['mean_pa']:7.1f} Pa  SD {z['sd_pa']:5.2f}  "
                  f"(limit +-{acc[name]:.0f})  T {z['temp_c']:5.1f} C  n {z['n']}  i2c err {z['i2c_errors']}")
            if z["floor_frac"] > 0.5:
                print("      zero offset is negative (below the 0 mbar count): fine if steady; the analysis subtracts it")
            rows.append({"sensor": name, "test": "zero", "depth_cm": 0, "expected_pa": 0, **z})
        if a.sweep:
            ok &= sweep(clock, devs, acc, a, ask, rows, raw)
        elif a.column is not None:
            expect = a.density * G * a.column / 100
            for name, d in devs.items():
                ask(f"\n{name}: air-filled tube on its IN (+) port, water level in the tube "
                    f"{a.column:g} cm below the saline surface. ENTER to measure... ")
                m = average(clock, d, a.seconds, raw=raw, name=name,
                            ctx={"test": "column", "depth_cm": a.column})
                got = m["mean_pa"] - zero[name]
                err_raw = m["mean_pa"] - expect          # datasheet accuracy is vs the ideal curve
                limit = acc[name] + a.density * G * a.depth_unc / 100
                good = abs(err_raw) <= limit
                ok &= good
                print(f"{'PASS' if good else 'FAIL'}  {name} read {m['mean_pa']:7.1f} Pa  expected {expect:6.1f}  "
                      f"error {err_raw:+6.1f} Pa (limit +-{limit:.0f})  SD {m['sd_pa']:.2f}")
                print(f"      zero-corrected {got:7.1f} Pa, error {got - expect:+6.1f} Pa ({(got - expect) / expect:+.1%})")
                if abs(got) < 30:
                    print("      no pressure reached the sensor: tube not on, wrong port, leak, or not dipped")
                rows.append({"sensor": name, "test": "column", "depth_cm": a.column, "density": a.density,
                             "expected_pa": expect,
                             **m, "zero_corrected_pa": got, "gain": got / expect,
                             "error_raw_pa": err_raw, "limit_pa": limit, "pass": good})
            if len(devs) == 2:
                g = [r["gain"] for r in rows if r["test"] == "column"]
                if abs(g[1]) > 0.1:
                    n0, n1 = list(devs)
                    print(f"\nGain {n0} / {n1} = {g[0] / g[1]:.3f} (1.00 = matched)")
    except KeyboardInterrupt:
        ok = False
        print("\nStopped by operator.")
        if raw:
            raw.event("aborted by operator (Ctrl-C)")
    finally:
        close_all(devs)
        if raw:
            raw.event("end")
            raw.close()
    if raw is None:
        return ok
    meta.update(end_utc=datetime.now(timezone.utc).isoformat(), result="PASS" if ok else "FAIL")
    with open(f"{base}_meta.json", "w") as f:
        json.dump(meta, f, indent=2, default=str)
    out = f"{base}.csv"
    keys = list(dict.fromkeys(k for r in rows for k in r))   # first-seen column order
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    print(f"\nC03b {'PASS' if ok else 'FAIL'}   saved {out}\n      raw samples {base}_raw.csv\n      settings    {base}_meta.json")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
