"""T3 results: pump flow model vs drive voltage, flow sensor vs gravimetric, workbook rows.

Everything is matched on effective voltage V_eff = duty/100 x V_supply, so runs at different
supply voltages compare. "Ref duty" = V_eff / reference_v_supply (the gravimetric test voltage),
which is what fit ranges, stall and grouping use; at 7.4 V it equals the duty set.

Usage:
  python -m analysis.t3_fit data/<run1> data/<run2> data/<run3> [--save] [--system A]

Writes data/T3_results_<timestamp>/ with report.md, points.csv, fits.csv,
gravimetric_compare.csv, matrix_rows.csv (+ plots if matplotlib is installed).
--save also writes config/calibration/pump_curve_<system>.json for the pump controller.
"""
import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from analysis.reduce import summarize
from microflow import REPO_ROOT, config
from microflow.run import DATA_ROOT


def linfit(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    a, b = np.polyfit(x, y, 1)
    yh = a * x + b
    ss_res = float(np.sum((y - yh) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    resid = y - yh
    return {"slope": float(a), "intercept": float(b),
            "r2": 1 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
            "resid_sd": float(np.std(resid, ddof=2)) if len(x) > 2 else float("nan"),
            "max_abs_resid_pct": float(np.max(np.abs(resid / yh)) * 100), "n": int(len(x))}


def load_gravimetric(path: Path, density_g_ml: float) -> dict:
    """{duty_pct: [Q uL/min, ...]} from the gravimetric sheet; 120 s rows only."""
    out = defaultdict(list)
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    for r in rows[1:]:
        if len(r) < 3 or not r[0].strip():
            continue
        duty = float(r[0].strip().rstrip("%"))
        mass_g, secs = float(r[1]), float(r[2])
        if secs != 120:
            continue
        out[round(duty, 3)].append(mass_g / density_g_ml / secs * 60 * 1000)
    return dict(out)


def analyse(folders, system="A", save=False, out_root=DATA_ROOT) -> dict:
    cfg = config.load(system)
    t3 = cfg["bench"]["t3"]
    v_ref = t3["reference_v_supply"]
    runs = []
    for folder in folders:
        folder = Path(folder)
        meta = json.loads((folder / "metadata.json").read_text())
        rows = summarize(folder)
        zeros = [r["flow_mean"] for r in rows if r["duty_pct"] == 0]
        dp_zeros = [r["dp_chip_mean"] for r in rows if r["duty_pct"] == 0]
        names = [k[:-6] for k in rows[0] if k.endswith("_valid")] if rows else []
        runs.append({"name": folder.name, "meta": meta, "rows": rows, "channels": _channels(rows, meta, names),
                     "primary": meta.get("primary_dp", names[0] if names else "dp_chip"),
                     "flow_zero": float(np.mean(zeros)) if zeros else 0.0,
                     "dp_zero": float(dp_zeros[0]) if dp_zeros else float("nan"),
                     "dp_zero_drift": float(dp_zeros[-1] - dp_zeros[0]) if len(dp_zeros) > 1 else float("nan")})

    # Points (zero-corrected flow), excluding pump-off and stalled steps.
    stall = t3["stall_threshold_ul_min"]
    points = []
    for run in runs:
        for r in run["rows"]:
            if r["duty_pct"] == 0:
                continue
            q = r["flow_mean"] - run["flow_zero"]
            points.append({"run": run["name"], "duty_ref": round(r["duty_pct"] * float(run["meta"].get("v_supply", v_ref)) / v_ref, 2),
                           "duty_pct": r["duty_pct"], "v_eff": r["v_eff"],
                           "flow": q, "flow_raw": r["flow_mean"], "flow_sd": r["flow_sd"],
                           "dp": r["dp_chip_mean"] - run["dp_zero"], "dp_sd": r["dp_chip_sd"],
                           "dp_floor": r.get(f"{run['primary']}_floor", ""),
                           "temp": r["fluid_temp_c"], "ripple_hz": r["ripple_hz"],
                           "ripple_a": r["ripple_a_fft"], "ripple_a_minmax": r["ripple_a_minmax"],
                           "air": r["air_samples"], "stalled": q < stall})

    running = [p for p in points if not p["stalled"]]
    stall_duty = max((p["duty_ref"] for p in points if p["stalled"]), default=None)
    min_running = min((p["duty_ref"] for p in running), default=None)

    # Fits: Q = a * V_eff + b, per run and pooled, for each range.
    fits = []
    for lo, hi in t3["fit_ranges_pct"]:
        for label in [r["name"] for r in runs] + ["pooled"]:
            sel = [p for p in running if lo <= p["duty_ref"] <= hi
                   and (label == "pooled" or p["run"] == label)]
            if len(sel) < 3:
                continue
            f = linfit([p["v_eff"] for p in sel], [p["flow"] for p in sel])
            f.update(range_pct=f"{lo}-{hi}", run=label)
            fits.append(f)
    pooled = {f["range_pct"]: f for f in fits if f["run"] == "pooled"}
    per_run = defaultdict(list)
    for f in fits:
        if f["run"] != "pooled":
            per_run[f["range_pct"]].append(f)

    # Flow sensor vs gravimetric at the same V_eff (gravimetric V_eff = duty x reference_v_supply).
    # Each run's sensor flow is read at that V_eff (exact step, or linear between its two nearest
    # steps); then averaged over runs.
    grav = load_gravimetric(REPO_ROOT / t3["gravimetric_csv"], t3["gravimetric_density_g_ml"])
    by_duty = defaultdict(list)
    for p in points:
        by_duty[p["duty_ref"]].append(p)
    compare = []
    for duty in sorted(grav, reverse=True):
        v_g = duty / 100 * v_ref
        q_runs = [q for q in (_flow_at(points, run["name"], v_g) for run in runs) if q is not None]
        if not q_runs:
            continue
        q_s = float(np.mean(q_runs))
        q_g = float(np.mean(grav[duty]))
        compare.append({"duty_ref_pct": duty, "v_eff": v_g, "q_gravimetric": q_g,
                        "q_gravimetric_sd": float(np.std(grav[duty], ddof=1)) if len(grav[duty]) > 1 else float("nan"),
                        "q_sensor": q_s,
                        "q_sensor_sd_between_runs": float(np.std(q_runs, ddof=1)) if len(q_runs) > 1 else float("nan"),
                        "error_pct": (q_s - q_g) / q_g * 100 if q_g > 0 else float("nan")}) 
    cmp_ok = [c for c in compare if c["q_gravimetric"] > 0]
    sensor_vs_grav = linfit([c["q_gravimetric"] for c in cmp_ok], [c["q_sensor"] for c in cmp_ok]) if len(cmp_ok) >= 3 else None
    tol = cfg["bench"]["limits"]["flow_tolerance"] * 100

    # Workbook T3 rows: duty point (mean over runs) closest to each target flow.
    duty_means = []
    for duty, ps in by_duty.items():
        if all(p["stalled"] for p in ps):
            continue
        avg = lambda k: float(np.nanmean([p[k] for p in ps]))
        duty_means.append({"duty_ref_pct": duty, "v_eff": duty / 100 * v_ref, **{k: avg(k) for k in
                           ("flow", "flow_sd", "dp", "dp_sd", "temp", "ripple_hz", "ripple_a", "ripple_a_minmax")},
                           "air": int(sum(p["air"] for p in ps)), "n_runs": len(ps)})
    matrix = []
    for target in t3["matrix_targets_ul_min"]:
        if not duty_means:
            break
        best = min(duty_means, key=lambda d: abs(d["flow"] - target))
        matrix.append({"target_ul_min": target, **best,
                       "within_5pct": abs(best["flow"] - target) / target <= 0.05})

    # Write outputs.
    out = Path(out_root) / f"T3_results_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True)
    _write_csv(out / "points.csv", points)
    _write_csv(out / "fits.csv", fits)
    _write_csv(out / "gravimetric_compare.csv", compare)
    _write_csv(out / "matrix_rows.csv", matrix)

    v_supply = runs[0]["meta"].get("v_supply")
    model = None
    main_range = "{}-{}".format(*t3["fit_ranges_pct"][0])
    if main_range in pooled:
        f = pooled[main_range]
        model = {"system": system, "created": datetime.now().isoformat(timespec="seconds"),
                 "runs": [r["name"] for r in runs], "fluid": "0.9% saline",
                 "model": "Q_ul_min = slope_ul_min_per_v * V_eff + intercept_ul_min; V_eff = duty/100 * V_supply",
                 "slope_ul_min_per_v": f["slope"], "intercept_ul_min": f["intercept"],
                 "valid_v_eff_v": [d / 100 * v_ref for d in t3["fit_ranges_pct"][0]],
                 "valid_duty_pct_at_reference_v": t3["fit_ranges_pct"][0], "reference_v_supply": v_ref,
                 "v_supply_during_fit": sorted({r["meta"].get("v_supply") for r in runs}),
                 "r2": f["r2"], "resid_sd_ul_min": f["resid_sd"],
                 "stall_v_eff_v": stall_duty / 100 * v_ref if stall_duty is not None else None,
                 "min_running_v_eff_v": min_running / 100 * v_ref if min_running is not None else None}
        (out / "pump_curve.json").write_text(json.dumps(model, indent=2))
        if save:
            dest = REPO_ROOT / "config" / "calibration" / f"pump_curve_{system}.json"
            dest.write_text(json.dumps(model, indent=2))
            print(f"Saved pump model to {dest}")

    report = _report(runs, pooled, per_run, compare, sensor_vs_grav, matrix, stall_duty,
                     min_running, v_supply, tol, cfg)
    (out / "report.md").write_text(report)
    _plots(out, points, pooled, compare)
    print(report)
    print(f"\nResults in {out}")
    return {"out": out, "pooled": pooled, "compare": compare, "matrix": matrix, "model": model,
            "stall_duty": stall_duty, "sensor_vs_grav": sensor_vs_grav}


def _flow_at(points, run, v):
    """Zero-corrected sensor flow of one run at effective voltage v: the step at v, or linear
    between the nearest steps either side (no extrapolation; not across a stalled step)."""
    ps = sorted((p for p in points if p["run"] == run), key=lambda p: p["v_eff"])
    for p in ps:
        if abs(p["v_eff"] - v) < 1e-3:                # same step (CSV rounding)
            return p["flow"]
    lo = [p for p in ps if p["v_eff"] < v]
    hi = [p for p in ps if p["v_eff"] > v]
    if not lo or not hi or lo[-1]["stalled"] or hi[0]["stalled"]:
        return None
    a, b = lo[-1], hi[0]
    return a["flow"] + (b["flow"] - a["flow"]) * (v - a["v_eff"]) / (b["v_eff"] - a["v_eff"])


def _channels(rows, meta, names) -> list:
    """Per dP channel: role, worst valid fraction, zero (first pump-off step), max shift
    from that zero while pumping (for open-port sensors this should stay near 0)."""
    out = []
    roles = {n: c.get("role", "chip") for n, c in meta.get("dp_sensors", {}).items()}
    for n in names:
        zero_rows = [r for r in rows if r["duty_pct"] == 0]
        zero = zero_rows[0][f"{n}_mean"] if zero_rows else float("nan")
        on = [r[f"{n}_mean"] - zero for r in rows if r["duty_pct"] > 0]
        valid = [r.get(f"{n}_valid", float("nan")) for r in rows]
        out.append({"name": n, "role": roles.get(n, "?"), "zero": zero,
                    "max_shift": max(on, key=abs) if on else float("nan"),
                    "valid_min": min(valid) if valid else float("nan")})
    return out


def _write_csv(path, rows):
    if not rows:
        path.write_text("")
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})


def _report(runs, pooled, per_run, compare, svg, matrix, stall_duty, min_running, v_supply, tol, cfg):
    L = ["# T3 results: pump duty sweep (0.9 % saline, room temperature)", "",
         f"Runs: {', '.join(r['name'] for r in runs)}  |  V_supply = "
         + ", ".join(f"{r['meta'].get('v_supply')} V" for r in runs)
         + f"  |  V_eff = duty/100 × V_supply  |  Ref duty = V_eff / {cfg['bench']['t3']['reference_v_supply']} V "
         "(gravimetric supply)", ""]
    L += ["## Simultaneous dP channels (all read in every sample row)", "",
          "| Run | Channel | Role | Worst valid share | Zero (Pa) | Max shift with pump (Pa) | Sample rate (Hz) | Row read (ms, mean / max) |",
          "|---|---|---|---|---|---|---|---|"]
    for r in runs:
        hz = float(np.nanmean([x["sample_hz"] for x in r["rows"]])) if r["rows"] else float("nan")
        rm = [x.get("read_ms_mean", float("nan")) for x in r["rows"]]
        rx = [x.get("read_ms_max", float("nan")) for x in r["rows"]]
        rm_s = f"{np.nanmean(rm):.2f} / {np.nanmax(rx):.2f}" if np.isfinite(rm).any() else "–"
        for c in r["channels"]:
            L.append(f"| {r['name']} | {c['name']} | {c['role']} | {c['valid_min']:.1%} | {c['zero']:.1f} | "
                     f"{c['max_shift']:+.1f} | {hz:.0f} | {rm_s} |")
    L += ["", "An open-port sensor should stay at its zero (shift within a few Pa); a chip sensor's shift "
          "is its chip ΔP.", ""]
    L += ["## Zeros (pump off; ΔP = chip ΔP from the sensor across the chip)", "", "| Run | Flow zero (µL/min) | ΔP zero (Pa) | ΔP zero drift (Pa) |",
          "|---|---|---|---|"]
    L += [f"| {r['name']} | {r['flow_zero']:.2f} | {r['dp_zero']:.2f} | {r['dp_zero_drift']:.2f} |" for r in runs]
    L += ["", "## Pump model: Q = a·V_eff + b (pooled over runs)", "",
          "| Duty range | a (µL/min per V) | b (µL/min) | R² | Residual SD (µL/min) | Max |resid| | n | Run-to-run SD of a |",
          "|---|---|---|---|---|---|---|---|"]
    for rng, f in pooled.items():
        slopes = [p["slope"] for p in per_run.get(rng, [])]
        sd_a = f"{np.std(slopes, ddof=1):.2f}" if len(slopes) > 1 else "–"
        L.append(f"| {rng} % ref ({_v(rng, cfg)} V) | {f['slope']:.2f} | {f['intercept']:.1f} | {f['r2']:.5f} | "
                 f"{f['resid_sd']:.2f} | {f['max_abs_resid_pct']:.1f} % | {f['n']} | {sd_a} |")
    vr = cfg["bench"]["t3"]["reference_v_supply"]
    st_v = f"{stall_duty / 100 * vr:.3f} V" if stall_duty is not None else "–"
    mr_v = f"{min_running / 100 * vr:.3f} V" if min_running is not None else "–"
    L += ["", f"Stall: highest V_eff with no flow = {st_v} (ref duty {stall_duty} %); "
          f"lowest running V_eff = {mr_v} (ref duty {min_running} %).", ""]
    L += ["## Flow sensor vs gravimetric (same effective voltage)", "",
          "| V_eff (V) | Ref duty | Gravimetric (µL/min) | Sensor (µL/min) | Error | Within ±{:.0f} %? |".format(tol),
          "|---|---|---|---|---|---|"]
    for c in compare:
        ok = "–" if c["q_gravimetric"] == 0 else ("yes" if abs(c["error_pct"]) <= tol else "**NO**")
        err = "–" if c["q_gravimetric"] == 0 else f"{c['error_pct']:+.1f} %"
        L.append(f"| {c['v_eff']:.3f} | {c['duty_ref_pct']} % | {c['q_gravimetric']:.1f} | {c['q_sensor']:.1f} | {err} | {ok} |")
    if svg:
        L += ["", f"Sensor = {svg['slope']:.4f} × gravimetric + {svg['intercept']:.2f} µL/min "
              f"(R² {svg['r2']:.5f}). Gain ≠ 1 or offset ≠ 0 shows sensor error or a loop difference "
              f"(gravimetric was open outlet)."]
    L += ["", "## Workbook T3 rows (closest duty point to each target; ΔP = chip ΔP, zero-corrected)", "",
          "| Target | V_eff (V) | Ref duty | Q mean | Q SD | Within ±5 %? | ΔP − zero | ΔP SD | Fluid T | Ripple f (Hz) | Ripple A (FFT) | A (max−min) | Air samples |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in matrix:
        L.append(f"| {m['target_ul_min']} | {m['v_eff']:.3f} | {m['duty_ref_pct']} % | {m['flow']:.1f} | {m['flow_sd']:.2f} | "
                 f"{'yes' if m['within_5pct'] else 'no'} | {m['dp']:.1f} | {m['dp_sd']:.2f} | {m['temp']:.2f} | "
                 f"{m['ripple_hz']:.2f} | {m['ripple_a']:.3f} | {m['ripple_a_minmax']:.3f} | {m['air']} |")
    L += ["", "Notes: the AMS5915-0100-D clips below zero; if a sensor's zero is negative its "
          "<name>_floor count in step_summary.csv is high and its zero SD reads low. "
          "Ripple f is only valid if the sample rate is ≥ 10× f (see step_summary.csv sample_hz)."]
    return "\n".join(L)


def _v(rng, cfg):
    vr = cfg["bench"]["t3"]["reference_v_supply"]
    lo, hi = (float(x) for x in rng.split("-"))
    return f"{lo / 100 * vr:.2f}-{hi / 100 * vr:.2f}"


def _plots(out, points, pooled, compare):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for run in sorted({p["run"] for p in points}):
        ps = [p for p in points if p["run"] == run]
        ax[0].plot([p["v_eff"] for p in ps], [p["flow"] for p in ps], ".", label=run)
    for rng, f in pooled.items():
        lo, hi = (float(x) for x in rng.split("-"))
        v = [p["v_eff"] for p in points if lo <= p["duty_ref"] <= hi]
        if v:
            xs = np.linspace(min(v), max(v), 2)
            ax[0].plot(xs, f["slope"] * xs + f["intercept"], "-", label=f"fit {rng} %")
    ax[0].set_xlabel("V_eff (V)"); ax[0].set_ylabel("Q (µL/min)"); ax[0].legend(fontsize=7)
    ax[0].set_title("Pump flow vs drive voltage")
    c = [x for x in compare if x["q_gravimetric"] > 0]
    ax[1].plot([x["q_gravimetric"] for x in c], [x["q_sensor"] for x in c], "o")
    if c:
        m = max(x["q_gravimetric"] for x in c)
        ax[1].plot([0, m], [0, m], "k--", lw=0.8)
    ax[1].set_xlabel("Gravimetric Q (µL/min)"); ax[1].set_ylabel("SLF3S Q (µL/min)")
    ax[1].set_title("Flow sensor vs gravimetric")
    fig.tight_layout()
    fig.savefig(out / "t3_plots.png", dpi=150)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("runs", nargs="+")
    p.add_argument("--system", default="A")
    p.add_argument("--save", action="store_true", help="write config/calibration/pump_curve_<system>.json")
    a = p.parse_args(argv)
    analyse(a.runs, a.system, a.save)


if __name__ == "__main__":
    main()
