"""Pump curve plot: gravimetric reference (beaker + SLF3S) with the C07b stall search.

Usage:
  python -m analysis.pump_plot                                   # reference from config/bench.yaml
  python -m analysis.pump_plot --stall data/<date>_C07b_stall_r1
  python -m analysis.pump_plot reference/gravimetric_pump_20261207_0240.csv --stall data/<run>
  python -m analysis.pump_plot --low reference/gravimetric_pump_low_<...>.csv --stall data/<C07b runs>
The --low file (tests.bench.gravimetric_low, 1.0 -> 0.5 V) is plotted and tabled with the
reference but kept out of the straight-line fit, which only holds above about 1 V.

Writes data/pump_curve_<timestamp>/: pump_curve.png, points.csv, summary.md
(needs matplotlib for the PNG: pip install matplotlib; the CSV and summary are written without it).
"""
import argparse
import csv
from datetime import datetime
from pathlib import Path

import numpy as np

from microflow import REPO_ROOT, config
from microflow.run import DATA_ROOT


def read_reference(path: Path, density: float, v_ref: float) -> list:
    """Rows of the gravimetric CSV -> [{v_eff, q_grav, q_sensor, sd_sensor, duty}] (120 s rows and others)."""
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            vals = list(r.values())
            if not vals or not str(vals[0]).strip():
                continue
            duty = float(str(vals[0]).strip().rstrip("%"))
            mass_g, secs = float(vals[1]), float(vals[2])
            v = r.get("V_eff (V)")
            v_eff = float(v) if v not in (None, "") else duty / 100 * float(r.get("Supply VM (V)") or v_ref)
            qs = r.get("SLF3S mean (uL/min)")
            sd = r.get("SLF3S SD (uL/min)")
            out.append({"v_eff": v_eff, "duty_pct": duty, "seconds": secs,
                        "q_grav": mass_g / density / secs * 60_000,
                        "q_sensor": float(qs) if qs not in (None, "") else np.nan,
                        "sd_sensor": float(sd) if sd not in (None, "") else np.nan})
    return out


def read_stall(folder: Path) -> list:
    with open(Path(folder) / "steps.csv", newline="") as f:
        return [{"direction": r["direction"], "v_eff": float(r["v_eff"]), "q": float(r["flow_mean"]),
                 "sd": float(r["flow_sd"]), "running": r["running"] == "1"} for r in csv.DictReader(f)]


def stall_summary(steps: list) -> dict:
    down = [s for s in steps if s["direction"] == "down"]
    up = [s for s in steps if s["direction"] == "up"]
    run_down = [s["v_eff"] for s in down if s["running"]]
    stalled = [s["v_eff"] for s in down if not s["running"]]
    restart = [s["v_eff"] for s in up if s["running"]]
    return {"last_running_v": min(run_down) if run_down else None,
            "stall_v": max(stalled) if stalled else None,
            "restart_v": min(restart) if restart else None}


def _stall_curve(stalls):
    """Mean running flow vs V_eff over the stall runs' down steps, sorted by flow (for np.interp)."""
    by_v = {}
    for _, st in stalls:
        for s in st:
            if s["direction"] == "down" and s["running"]:
                by_v.setdefault(round(s["v_eff"], 3), []).append(s["q"])
    if len(by_v) < 2:
        return None
    v = np.array(sorted(by_v))
    q = np.array([np.mean(by_v[x]) for x in v])
    q = np.maximum.accumulate(q)                     # monotonic for interpolation
    return v, q


def fit(points: list) -> dict:
    v = np.array([p["v_eff"] for p in points])
    q = np.array([p["q_grav"] for p in points])
    a, b = np.polyfit(v, q, 1)
    res = q - (a * v + b)
    return {"slope": float(a), "intercept": float(b), "x0": float(-b / a),
            "r2": float(1 - np.sum(res ** 2) / np.sum((q - q.mean()) ** 2)),
            "resid_sd": float(np.std(res, ddof=2)) if len(v) > 2 else np.nan}


def make(ref_path, stall_folders=(), system="A", out_root=DATA_ROOT, low_paths=()) -> dict:
    cfg = config.load(system)
    t3 = cfg["bench"]["t3"]
    ref_path = Path(ref_path or REPO_ROOT / t3["gravimetric_csv"])
    pts = read_reference(ref_path, t3["gravimetric_density_g_ml"], t3["reference_v_supply"])
    f = fit(pts)
    low = [dict(p, low=True) for lp in low_paths
           for p in read_reference(Path(lp), t3["gravimetric_density_g_ml"], t3["reference_v_supply"])]
    stalls = [(Path(s).name, read_stall(s)) for s in stall_folders]
    sums = [(name, stall_summary(st)) for name, st in stalls]
    vmax = cfg["system"]["pump"].get("max_v_eff") or max(p["v_eff"] for p in pts)

    out = Path(out_root) / f"pump_curve_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True)
    with open(out / "points.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "direction", "v_eff", "q_beaker_ul_min", "q_sensor_ul_min", "sensor_sd",
                    "sensor_vs_beaker_pct", "running"])
        for p in pts + low:
            err = (p["q_sensor"] - p["q_grav"]) / p["q_grav"] * 100 if p["q_grav"] > 0 else np.nan
            w.writerow([ref_path.name if not p.get("low") else "low range", "", f"{p['v_eff']:.3f}", f"{p['q_grav']:.1f}", f"{p['q_sensor']:.1f}",
                        f"{p['sd_sensor']:.1f}", f"{err:.2f}", 1])
        for name, st in stalls:
            for s in st:
                w.writerow([name, s["direction"], f"{s['v_eff']:.3f}", "", f"{s['q']:.1f}", f"{s['sd']:.1f}",
                            "", int(s["running"])])

    L = [f"# Pump curve ({ref_path.name})", "",
         f"Beaker fit: Q = {f['slope']:.1f} × V_eff {f['intercept']:+.1f} µL/min  "
         f"(R² {f['r2']:.4f}, residual SD {f['resid_sd']:.1f} µL/min; line reaches 0 at {f['x0']:.2f} V)", "",
         "| V_eff (V) | Beaker (µL/min) | SLF3S (µL/min) | Sensor − beaker | SLF3S SD (pulsation) |",
         "|---|---|---|---|---|"]
    for p in sorted(pts + low, key=lambda p: -p["v_eff"]):
        err = (p["q_sensor"] - p["q_grav"]) / p["q_grav"] * 100 if p["q_grav"] > 0 else np.nan
        fl = " (low range, not in fit)" if p.get("low") else ""
        L.append(f"| {p['v_eff']:.2f}{fl} | {p['q_grav']:.0f} | {p['q_sensor']:.0f} | {err:+.1f} % | ±{p['sd_sensor']:.0f} |")
    for name, s in sums:
        fmt = lambda x: "not found" if x is None else f"{x:.3f} V"
        L += ["", f"Stall search {name}: lowest running {fmt(s['last_running_v'])}, "
                  f"stall {fmt(s['stall_v'])}, restart from rest {fmt(s['restart_v'])}"]
    L += ["", "Targets from the beaker fit (only valid between the stall and the 3 V rating):", ""]
    curve = _stall_curve(stalls)
    q_min_beaker = min(p["q_grav"] for p in pts)
    low_v = np.array([p["v_eff"] for p in sorted(low, key=lambda p: p["q_grav"])])
    low_q = np.maximum.accumulate([p["q_grav"] for p in sorted(low, key=lambda p: p["q_grav"])]) \
        if low else np.array([])
    for t in t3["matrix_targets_ul_min"]:
        v = (t - f["intercept"]) / f["slope"]
        if t < q_min_beaker and len(low_q) > 1 and low_q.min() <= t <= low_q.max():
            v = float(np.interp(t, low_q, low_v))             # low-range beaker points
            t = f"{t} (from low-range beaker)"
        elif t < q_min_beaker and curve is not None and curve[1].max() >= t:
            v = float(np.interp(t, curve[1], curve[0]))       # measured low end, not the line
            t = f"{t} (from stall-search mean)"
        note = "above pump rating" if v > vmax + 1e-9 else ""
        if sums and sums[0][1]["stall_v"] is not None and v <= sums[0][1]["stall_v"]:
            note = "below stall"
        L.append(f"- {t} µL/min → V_eff {v:.2f} V {('(' + note + ')') if note else ''}")
    summary = "\n".join(L)
    (out / "summary.md").write_text(summary + "\n")
    png = _plot(out / "pump_curve.png", pts, f, stalls, sums, vmax, ref_path.name, low)
    print(summary)
    print(f"\nSaved {out}" + ("" if png else "  (no PNG: pip install matplotlib)"))
    return {"out": out, "fit": f, "stall": sums, "png": png, "low": low}


def _plot(path, pts, f, stalls, sums, vmax, title, low=()):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(8, 7.5), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1.2]})
    v = np.array([p["v_eff"] for p in pts])
    lo = min([f["x0"]] + [s["v_eff"] for _, st in stalls for s in st] + [v.min()] + [p["v_eff"] for p in low])
    xs = np.linspace(max(lo - 0.05, f["x0"], 0), vmax, 50)
    ax.plot(xs, f["slope"] * xs + f["intercept"], "--", color="0.5", lw=1,
            label=f"beaker fit {f['slope']:.0f}·V {f['intercept']:+.0f} (R² {f['r2']:.3f})")
    ax.plot(v, [p["q_grav"] for p in pts], "o", ms=8, mfc="none", mec="k", mew=1.5, label="beaker (gravimetric)")
    ax.plot(v, [p["q_sensor"] for p in pts], "x", ms=7, color="tab:blue", label="SLF3S mean (same run)")
    if low:
        vl = [p["v_eff"] for p in low]
        ax.plot(vl, [p["q_grav"] for p in low], "o", ms=7, color="0.35", label="beaker, low range (not in fit)")
        if any(np.isfinite(p["q_sensor"]) for p in low):
            ax.plot(vl, [p["q_sensor"] for p in low], "+", ms=8, color="tab:blue", label="SLF3S, low range")
    cols = ("tab:red", "tab:orange", "tab:brown", "tab:pink", "tab:olive")
    for i, (name, st) in enumerate(stalls):
        col = cols[i % len(cols)]
        d = [s for s in st if s["direction"] == "down"]
        u = [s for s in st if s["direction"] == "up"]
        ax.plot([s["v_eff"] for s in d], [s["q"] for s in d], "v-", color=col, ms=5, lw=0.8,
                label=f"stall search going down ({name})")
        if u:
            ax.plot([s["v_eff"] for s in u], [s["q"] for s in u], "^", color=col, ms=7, mfc="none",
                    label="restart from rest, going up" if i == 0 else None)
    stall_vs = sorted({s["stall_v"] for _, s in sums if s["stall_v"] is not None})
    restart_vs = sorted({s["restart_v"] for _, s in sums if s["restart_v"] is not None})
    for j, x in enumerate(stall_vs):
        ax.axvline(x, color="tab:red", lw=0.8, ls=":",
                   label=f"stall {'/'.join(f'{v:.2f}' for v in stall_vs)} V ({len(sums)} runs)" if j == 0 else None)
    for j, x in enumerate(restart_vs):
        ax.axvline(x, color="tab:purple", lw=0.8, ls=":",
                   label=f"restart from rest {'/'.join(f'{v:.2f}' for v in restart_vs)} V" if j == 0 else None)
    ax.axvline(vmax, color="k", lw=0.8)
    ax.annotate(f"pump rating {vmax:g} V", (vmax, 0), rotation=90, va="bottom", ha="right", fontsize=8)
    ax.set_ylabel("Q (µL/min)")
    ax.set_ylim(bottom=min(0, ax.get_ylim()[0]))
    ax.set_title(f"Pump flow vs effective voltage\n{title}", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="upper left")
    err = [(p["q_sensor"] - p["q_grav"]) / p["q_grav"] * 100 for p in pts]
    ax2.axhspan(-5, 5, color="tab:green", alpha=0.12, label="±5 %")
    ax2.axhline(0, color="k", lw=0.6)
    ax2.plot(v, err, "o", color="tab:blue")
    if low:
        ax2.plot([p["v_eff"] for p in low], [(p["q_sensor"] - p["q_grav"]) / p["q_grav"] * 100 for p in low],
                 "s", color="0.35", label="low range")
    ax2.set_ylabel("SLF3S − beaker (%)")
    ax2.set_xlabel("V_eff = duty × V_supply (V)")
    lim = max([10] + [abs((p["q_sensor"] - p["q_grav"]) / p["q_grav"] * 100) * 1.2 for p in low
                      if p["q_grav"] > 0 and np.isfinite(p["q_sensor"])])
    ax2.set_ylim(-lim, lim)
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=7, loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("reference", nargs="?", default=None, help="gravimetric CSV (default: bench.yaml)")
    p.add_argument("--stall", nargs="*", default=[], help="C07b stall run folder(s)")
    p.add_argument("--low", nargs="*", default=[], help="low-range gravimetric CSV(s), not fitted")
    p.add_argument("--system", default="A")
    a = p.parse_args(argv)
    return make(a.reference, a.stall, a.system, low_paths=a.low)


if __name__ == "__main__":
    main()
