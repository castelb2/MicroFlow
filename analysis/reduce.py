"""Reduce a run folder to one row per step (log phase only).

Usage: python -m analysis.reduce data/<run>      -> writes <run>/step_summary.csv
"""
import csv
import gzip
import json
import sys
from pathlib import Path

import numpy as np

BASE_HEADER = ["step", "segment", "duty_pct", "v_eff", "n", "flow_mean", "flow_sd",
               "dp_chip_mean", "dp_chip_sd", "fluid_temp_c", "ripple_hz", "ripple_a_fft",
               "ripple_a_minmax", "air_samples", "i2c_errors", "sample_hz", "read_ms_mean", "read_ms_max"]


def dp_channels(columns) -> list:
    """dP sensor names in a samples.csv header: every <name>_pa column except dp_chip_pa."""
    return [c[:-3] for c in columns if c.endswith("_pa") and c != "dp_chip_pa"]


def summary_header(names) -> list:
    per = [f"{n}_{k}" for n in names for k in ("mean", "sd", "floor", "valid")]
    return BASE_HEADER[:9] + per + BASE_HEADER[9:]


def read_csv(path: Path) -> dict:
    """CSV as columns. Reads <name>.csv.gz when only the compressed copy exists (data branch)."""
    path = Path(path)
    gz = path.with_name(path.name + ".gz")
    opener = (lambda: gzip.open(gz, "rt", newline="")) if not path.exists() and gz.exists() \
        else (lambda: open(path, newline=""))
    with opener() as f:
        rows = list(csv.DictReader(f))
    return {k: [r[k] for r in rows] for k in (rows[0].keys() if rows else [])}


def _num(values) -> np.ndarray:
    out = np.empty(len(values))
    for i, v in enumerate(values):
        try:
            out[i] = float(v)
        except (TypeError, ValueError):
            out[i] = np.nan
    return out


def ripple(t: np.ndarray, q: np.ndarray, f_min: float = 0.2):
    """Fundamental frequency and amplitude of flow ripple.

    Returns (f_hz, A_fft, A_minmax) with A as a fraction of the mean flow.
    A_fft = amplitude of the largest spectral peak above f_min / mean.
    """
    ok = ~np.isnan(q)
    t, q = t[ok], q[ok]
    if len(q) < 16 or np.mean(q) <= 0:
        return np.nan, np.nan, np.nan
    mean = np.mean(q)
    a_minmax = (np.max(q) - np.min(q)) / (2 * mean)
    dt = np.median(np.diff(t))
    if not dt > 0:
        return np.nan, np.nan, a_minmax
    grid = np.arange(t[0], t[-1], dt)
    qu = np.interp(grid, t, q) - mean
    n = len(qu)
    spec = np.abs(np.fft.rfft(qu * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, dt)
    band = freqs >= f_min
    if not band.any():
        return np.nan, np.nan, a_minmax
    i = np.argmax(np.where(band, spec, 0))
    amp = 2 * spec[i] / np.sum(np.hanning(n))   # amplitude corrected for the window
    return float(freqs[i]), float(amp / mean), float(a_minmax)


def summarize(run_folder) -> list:
    folder = Path(run_folder)
    s = read_csv(folder / "samples.csv")
    st = read_csv(folder / "steps.csv")
    meta = json.loads((folder / "metadata.json").read_text())
    v_supply = float(meta.get("v_supply", np.nan))
    t = _num(s["t_s"])
    step = _num(s["step"]).astype(int)
    phase = np.array(s["phase"])
    flow = _num(s["flow_ul_min"])
    names = dp_channels(s.keys())
    dp = {k: _num(s[f"{k}_pa"]) for k in (*names, "dp_chip")}
    ftemp = _num(s["flow_temp_c"])
    air = _num(s["air_in_line"])
    floor = {k: _num(s[f"{k}_floor"]) for k in names}
    read_ms = _num(s["read_ms"]) if "read_ms" in s else np.full(len(t), np.nan)
    err = np.array([bool(e) for e in s["i2c_error"]])
    rows = []
    for i, idx in enumerate(_num(st["step"]).astype(int)):
        m = (step == idx) & (phase == "log")
        if not m.any():
            continue
        duty = float(st["duty_pct"][i])
        f_hz, a_fft, a_mm = ripple(t[m], flow[m]) if duty > 0 else (np.nan, np.nan, np.nan)
        span = t[m][-1] - t[m][0]
        rows.append({
            "step": idx, "segment": st["segment"][i], "duty_pct": duty,
            "v_eff": duty / 100 * v_supply, "n": int(m.sum()),
            "flow_mean": np.nanmean(flow[m]), "flow_sd": np.nanstd(flow[m], ddof=1),
            **{f"{k}_{stat}": fn(dp[k][m]) for k in dp
               for stat, fn in (("mean", np.nanmean), ("sd", lambda x: np.nanstd(x, ddof=1)))},
            "fluid_temp_c": np.nanmean(ftemp[m]), "ripple_hz": f_hz, "ripple_a_fft": a_fft,
            "ripple_a_minmax": a_mm, "air_samples": int(np.nansum(air[m])),
            **{f"{k}_floor": int(np.nansum(floor[k][m])) for k in names},
            **{f"{k}_valid": float(np.mean(~np.isnan(dp[k][m]))) for k in names},
            "i2c_errors": int(err[m].sum()),
            "sample_hz": (m.sum() - 1) / span if span > 0 else np.nan,
            "read_ms_mean": float(np.nanmean(read_ms[m])) if np.isfinite(read_ms[m]).any() else np.nan,
            "read_ms_max": float(np.nanmax(read_ms[m])) if np.isfinite(read_ms[m]).any() else np.nan,
        })
    with open(folder / "step_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, summary_header(names))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.5g}" if isinstance(v, float) else v) for k, v in r.items()})
    return rows


def main(argv=None):
    for folder in (argv if argv is not None else sys.argv[1:]):
        rows = summarize(folder)
        print(f"{folder}: {len(rows)} steps -> step_summary.csv")


if __name__ == "__main__":
    main()
