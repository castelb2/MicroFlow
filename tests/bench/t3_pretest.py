"""T3 pretest: check the whole flow loop works before running T3. About 2 minutes.

Loop: pump -> SLF3S-1300F -> PDMS chip 1 -> pump
  chip1 (AMS5915) across chip 1: port 1 = chip inlet, port 2 = chip outlet (role "chip")
  chip2 (AMS5915) both ports open, placeholder for the second chip (role "open")
Both dP sensors are read in every sample row, as in the final two-chip payload on one Pi.

Sequence:
  1. Open every device (pump, flow sensor, every dP sensor in config)
  2. Pump off 20 s: sample rate, I2C errors, fluid temperature, flow zero, air-in-line,
     dP zeros and noise, chip zero vs datasheet accuracy
  3. Pump at the V_eff of 60, 30, 20 % at 7.4 V (descending; duty scaled for --vsupply): flow direction, flow vs gravimetric,
     chip dP > 0, chip sensor not clipped, flow and chip dP fall with duty, R_hyd consistent
  4. Pump off 10 s: flow stops
  5. Every dP channel read in (almost) every row; open sensor unaffected by the pump
Prints PASS / WARN / FAIL per check and GO / NO-GO. Saves a run folder with samples.csv
and checks.csv.

Usage (on the Pi, loop primed and level):
  python -m tests.bench.t3_pretest --system A [--vsupply 7.8]   # measured pump supply (VM)
  python -m tests.bench.t3_pretest --sim          # laptop, simulated hardware
"""
import argparse
import csv
import math
import sys

from analysis.t3_fit import load_gravimetric
from microflow import REPO_ROOT, config
from microflow.hardware import all_devices, build_hardware, close_all, dp_names, open_all
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import RunningStats, SensorHub, sample_header
from tests.bench.t3_sweep import duty_for

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"


class Checks:
    def __init__(self):
        self.rows = []

    def add(self, cid, name, result, value="", limit="", note=""):
        self.rows.append({"id": cid, "check": name, "result": result, "value": value,
                          "limit": limit, "note": note})
        mark = {"PASS": "  ok ", "WARN": " WARN", "FAIL": " FAIL", "INFO": " info"}[result]
        line = f"[{mark}] {cid:4s} {name:38s} {value}"
        if limit:
            line += f"   (limit {limit})"
        print(line)
        if note and result != PASS:
            print(f"              -> {note}")

    def verdict(self) -> str:
        return "NO-GO" if any(r["result"] == FAIL for r in self.rows) else "GO"

    def write(self, path):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, ["id", "check", "result", "value", "limit", "note"])
            w.writeheader()
            w.writerows(self.rows)


def gravimetric_at(grav: dict, duty: float):
    """Gravimetric flow at a duty (reference-voltage duty): the point itself, or linear between the
    two nearest points. Returns (Q or None, how)."""
    pts = sorted((d, sum(q) / len(q)) for d, q in grav.items())
    for d, q in pts:
        if abs(d - duty) < 1e-6:
            return q, "measured point"
    lo = [p for p in pts if p[0] < duty]
    hi = [p for p in pts if p[0] > duty]
    if not lo or not hi:
        return None, f"reference covers {pts[0][0]:g}-{pts[-1][0]:g} %" if pts else "empty reference"
    (d0, q0), (d1, q1) = lo[-1], hi[0]
    return q0 + (q1 - q0) * (duty - d0) / (d1 - d0), f"interpolated {d0:g}-{d1:g} %"


def _fmt(x, nd=1):
    return "nan" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def run_pretest(cfg, sim=False, data_root=DATA_ROOT, hardware=None, v_supply=None) -> tuple:
    pt = cfg["bench"]["t3_pretest"]
    v_ref = cfg["bench"]["t3"]["reference_v_supply"]
    v_supply = cfg["system"]["pump"]["supply_v"] if v_supply is None else v_supply
    lim = cfg["bench"]["limits"]
    sys_cfg = cfg["system"]
    ck = Checks()
    dp_cfg = sys_cfg["dp_sensors"]
    primary = sys_cfg.get("primary_dp", next(iter(dp_cfg)))
    print("\n== T3 pretest: pump -> SLF3S -> chip 1 -> pump; "
          + ", ".join(f"{n} ({c.get('role', 'chip')})" for n, c in dp_cfg.items()) + " ==")

    # 1. Devices
    clock, dev = hardware if hardware else build_hardware(cfg, sim)
    expected = [n for n in all_devices(cfg) if n in dev]
    errors = open_all(dev, strict=False)
    for name in expected:
        where = ""
        if name == "flow":
            where = f"bus {sys_cfg['i2c_bus']} 0x{sys_cfg['flow_sensor']['address']:02X}"
        elif name in dp_cfg:
            c = dp_cfg[name]
            where = f"bus {c['bus']} 0x{c['address']:02X}, {c.get('role', 'chip')}"
        elif name == "pump":
            p = sys_cfg["pump"]
            where = f"PWMA {p['pwm_pin']} AIN1 {p['in1_pin']} AIN2 {p['in2_pin']} STBY {p['stby_pin']}"
        if name in errors:
            hint = ("enable the bus (dtoverlay) and check wiring/pull-ups" if name != "pump"
                    else "check gpiozero/lgpio and the pins")
            ck.add("P1", f"open {name} ({where})", FAIL, errors[name], note=hint)
        else:
            ck.add("P1", f"open {name} ({where})", PASS, "ok")
    if errors:
        close_all(dev)
        print(f"\nVerdict: NO-GO (devices missing: {', '.join(errors)})")
        return ck, None
    info = getattr(dev["flow"], "info", {})
    ck.add("P2", "flow sensor identity", INFO,
           f"{sys_cfg['flow_sensor']['model']} product {info.get('product_number', '?')} "
           f"serial {info.get('serial', '?')}")

    if "pump" in dev:
        dev["pump"].supply_v = v_supply                 # duty cap uses the measured supply
    names = dp_names(dev)
    chips = [n for n in names if dp_cfg.get(n, {}).get("role", "chip") == "chip"]
    opens = [n for n in names if dp_cfg.get(n, {}).get("role") == "open"]
    primary = primary if primary in names else (chips or names or [None])[0]
    run = Run("T3pre", "check", sys_cfg["system"], clock,
              meta={"sim": sim, "pretest": pt, "v_supply": v_supply, "reference_v_supply": v_ref, "dp_sensors": dp_cfg, "primary_dp": primary,
                    "flow_sensor": {**sys_cfg["flow_sensor"], **info}, "pump": sys_cfg["pump"]},
              data_root=data_root)
    hub = SensorHub(clock, dev, run.csv("samples.csv", sample_header(names)),
                    sys_cfg["sampling"]["target_hz"], primary=primary)
    pump = dev["pump"]
    status = "ok"
    try:
        # 2. Pump off
        pump.stop()
        print(f"\n-- pump off {pt['zero_s']} s (loop full and still) --")
        zs = RunningStats()
        hub.run_for(pt["zero_s"], 0, "zero", zs)
        rate = zs.n / pt["zero_s"]
        ck.add("P3", f"sample rate (flow + {len(names)} dP)", PASS if rate >= pt["min_sample_hz"] else WARN,
               f"{rate:.0f} Hz", f">= {pt['min_sample_hz']} Hz",
               "slow polling: check I2C at 400 kHz and CPU load")
        err_frac = zs.errors / zs.n if zs.n else 1
        ck.add("P4", "I2C errors at rest", PASS if zs.errors == 0 else (WARN if err_frac < 0.01 else FAIL),
               f"{zs.errors} of {zs.n}", "0", "check wiring, cable length and pull-ups")
        t, _ = zs.mean_sd("temp")
        lo, hi = pt["temp_range_c"]
        ck.add("P5", "fluid temperature (SLF3S)", PASS if lo <= t <= hi else WARN,
               f"{_fmt(t, 2)} °C", f"{lo}-{hi} °C")
        q0, q0sd = zs.mean_sd("flow")
        ck.add("P6", "flow zero (pump off)", PASS if abs(q0) <= pt["max_flow_zero_ul_min"] else WARN,
               f"{_fmt(q0, 2)} ± {_fmt(q0sd, 2)} µL/min", f"|zero| <= {pt['max_flow_zero_ul_min']}",
               "offset is subtracted in T3, but a large one with the pump off can mean a siphon "
               "(loop not level) or a still-moving loop")
        ck.add("P7", "air-in-line at rest", PASS if zs.air == 0 else FAIL, f"{zs.air} samples", "0",
               "re-prime until no bubbles and the flag stays clear")
        zeros = {}
        valid = {n: [zs.valid_fraction(n)] for n in names}
        read_ms = [zs.mean_sd("read_ms")[0]]
        read_max = [zs.max.get("read_ms", math.nan)]
        for n in names:
            m, sd = zs.mean_sd(n)
            zeros[n] = m
            ff = zs.floor_fraction(n)
            res = PASS if sd <= lim["dp_zero_sd_pa"] else WARN
            note = "noisy zero: check grounding and the tubing for vibration"
            if ff > pt["max_floor_fraction"]:
                res, note = WARN, (f"{ff:.0%} of samples at or below the sensor's zero: this sensor "
                                   "reads below 0 at rest, so its SD is clipped (the -D part cannot "
                                   "read negative); the zero is still subtracted")
            ck.add("P8", f"{n} zero and noise", res, f"{_fmt(m)} ± {_fmt(sd, 2)} Pa",
                   f"SD <= {lim['dp_zero_sd_pa']} Pa", note)
        for n in chips:
            c = dp_cfg[n]
            acc = (c["p_max_mbar"] - c["p_min_mbar"]) * 100 * pt["zero_accuracy_fso"]
            ck.add("P9", f"{n} zero within datasheet accuracy",
                   PASS if abs(zeros[n]) <= acc else WARN, f"{_fmt(zeros[n])} Pa", f"|zero| <= {acc:.0f} Pa",
                   "larger than the datasheet total error (±1 %FSO): air columns of different height "
                   "on port 1 and port 2 (keep both lines short and level, procedure C03b §7), or "
                   "liquid in a port. It is subtracted as the chip zero.")
        chip_zero = zeros.get(primary, math.nan)

        # 3. Pump sweep (descending)
        grav = load_gravimetric(REPO_ROOT / cfg["bench"]["t3"]["gravimetric_csv"],
                                cfg["bench"]["t3"]["gravimetric_density_g_ml"])
        points = []
        print(f"\n-- pump sweep at V_supply {v_supply} V (duties scaled x{v_ref / v_supply:.3f} "
              f"to match the {v_ref} V gravimetric V_eff) --")
        vmax = sys_cfg["pump"].get("max_v_eff") or math.inf
        for i, duty in enumerate([d for d in pt["sweep_pct"] if d / 100 * v_ref <= vmax + 1e-9], start=1):
            set_pct = duty_for(duty, v_ref, v_supply)
            pump.set_duty(set_pct)
            run.event(f"pretest ref duty {duty} -> duty {set_pct:.2f} at {v_supply} V")
            hub.run_for(pt["settle_s"], i, "settle")
            st = RunningStats()
            hub.run_for(pt["log_s"], i, "log", st)
            q, qsd = st.mean_sd("flow")
            dp = {n: st.mean_sd(n)[0] - zeros[n] for n in names}
            for n in names:
                valid[n].append(st.valid_fraction(n))
            read_ms.append(st.mean_sd("read_ms")[0])
            read_max.append(st.max.get("read_ms", math.nan))
            points.append({"duty": duty, "q": q - q0, "qsd": qsd, "dp": dp,
                           "dp_chip": dp.get(primary, math.nan), "air": st.air,
                           "chip_floor": st.floor_fraction(primary), "errors": st.errors, "n": st.n})
            print(f"   duty {set_pct:5.1f}% (V_eff {set_pct / 100 * v_supply:.2f} V)  Q {q - q0:7.1f} ± {qsd:4.1f} µL/min   "
                  + "  ".join(f"{n} {dp[n]:6.1f}" for n in names) + f" Pa (zero-corrected)   air {st.air}")
        pump.stop()

        chk = next((p for p in points if p["duty"] == pt["check_duty_pct"]), points[0])
        vchk = f"V_eff {chk['duty'] / 100 * v_ref:.2f} V"
        ck.add("P10", f"flow direction at {vchk}", PASS if chk["q"] > 0 else FAIL,
               f"{_fmt(chk['q'])} µL/min", "> 0",
               "negative: set pump.reverse: true in config/system_A.yaml, or the sensor is mounted backwards")
        qg, how = gravimetric_at(grav, float(chk["duty"]))
        if qg is None:
            ck.add("P11", f"flow vs gravimetric at {vchk}", INFO, "not checked",
                   note=f"{vchk} is outside the gravimetric reference ({how})")
        else:
            ratio = chk["q"] / qg
            note = "check the flow sensor scale factor (counts_per_ul_min), tubing and pump supply voltage"
            if 1.8 < ratio < 2.2 or 0.45 < ratio < 0.55:
                note = "off by ~2x: the scale factor is likely wrong for this sensor model"
            ck.add("P11", f"flow vs gravimetric at {vchk}",
                   PASS if abs(ratio - 1) <= pt["expected_flow_tol"] else WARN,
                   f"{_fmt(chk['q'])} vs {_fmt(qg)} µL/min ({(ratio - 1) * 100:+.1f} %, {how})",
                   f"±{pt['expected_flow_tol']:.0%}", note)
        air = sum(p["air"] for p in points)
        ck.add("P12", "air-in-line while pumping", PASS if air == 0 else FAIL, f"{air} samples", "0",
               "bubble in the flow sensor: stop and re-prime")
        run_err = sum(p["errors"] for p in points)
        ck.add("P13", "I2C errors while pumping", PASS if run_err == 0 else WARN,
               f"{run_err} of {sum(p['n'] for p in points)}", "0",
               "errors only with the pump on point to motor noise on the I2C lines")
        for n in chips:
            ok = all(p["dp"][n] > 0 for p in points)
            ck.add("P14", f"pressure falls across the chip ({n})", PASS if ok else FAIL,
                   ", ".join(f"{p['duty'] / 100 * v_ref:.2f} V: {_fmt(p['dp'][n])} Pa" for p in points), "chip ΔP > 0",
                   "port 1 must go to the chip INLET and port 2 to the chip OUTLET; swap the two lines "
                   "(or the pump runs backwards: see P10)")
        worst_floor = max(p["chip_floor"] for p in points)
        ck.add("P15", f"{primary} readable while pumping",
               PASS if worst_floor <= pt["max_floor_fraction"] else WARN,
               f"{worst_floor:.0%} at floor", f"<= {pt['max_floor_fraction']:.0%}",
               "the sensor reads at or below its zero while pumping: ports swapped, or chip ΔP is "
               "smaller than the negative zero offset; chip ΔP will be overestimated")
        qs = [p["q"] for p in points]
        dps = [p["dp_chip"] for p in points]
        mono_q = all(a > b for a, b in zip(qs, qs[1:]))
        mono_dp = all(a > b for a, b in zip(dps, dps[1:]))
        ck.add("P16", "flow falls with duty", PASS if mono_q else FAIL,
               " > ".join(_fmt(x) for x in qs) + " µL/min", "decreasing", "pump not following PWM")
        ck.add("P17", "chip ΔP falls with flow", PASS if mono_dp else WARN,
               " > ".join(_fmt(x) for x in dps) + " Pa", "decreasing",
               "dP not following flow: bubble in the chip, blocked tap or sensor problem")
        r = [p["dp_chip"] / (p["q"] * 1e-9 / 60) for p in points if p["q"] > 0]
        if len(r) >= 2:
            rm = sum(r) / len(r)
            cv = (sum((x - rm) ** 2 for x in r) / (len(r) - 1)) ** 0.5 / rm if rm else math.inf
            ck.add("P18", "R_hyd = chip ΔP / Q consistent", PASS if cv <= pt["max_r_hyd_cv"] else WARN,
                   f"{rm:.3g} Pa·s/m³ (CV {cv:.0%}, model ratio {rm / float(pt['model_r_hyd_pa_s_m3']):.2f})",
                   f"CV <= {pt['max_r_hyd_cv']:.0%}",
                   "resistance changes with flow: bubbles or compliance, or dP clipping")

        # 4. Pump off: flow must stop
        print(f"\n-- pump off {pt['stop_s']} s --")
        t_stop = None
        chunk = 0.5
        elapsed = 0.0
        while elapsed < pt["stop_s"]:
            st = RunningStats()
            hub.run_for(chunk, 99, "stop", st)
            elapsed += chunk
            q, _ = st.mean_sd("flow")
            if t_stop is None and abs(q - q0) < pt["stop_flow_ul_min"]:
                t_stop = elapsed
        ck.add("P19", "flow stops with pump off", PASS if t_stop is not None else FAIL,
               f"{_fmt(t_stop)} s" if t_stop is not None else "still flowing",
               f"< {pt['stop_flow_ul_min']} µL/min within {pt['stop_s']} s",
               "flow continues with the pump off: siphon (loop not level) or a leak")
        ck.add("P20", "polling overruns", INFO, f"{hub.overruns}")

        # 5. Simultaneous channels (the flight payload reads two chips on one Pi)
        worst = {n: min(v) for n, v in valid.items()}
        bad = [n for n, v in worst.items() if not v >= pt["min_valid_fraction"]]
        ck.add("P21", "all dP channels read together", FAIL if bad else PASS,
               ", ".join(f"{n} {v:.1%}" for n, v in worst.items()) + " of rows valid",
               f">= {pt['min_valid_fraction']:.0%} per phase",
               f"{', '.join(bad)} dropped samples: check that sensor's bus, wiring and pull-ups (C01)")
        ck.add("P21b", "time to read one row (all sensors)", INFO,
               f"mean {_fmt(sum(read_ms) / len(read_ms), 2)} ms, max {_fmt(max(read_max), 2)} ms",
               note="channels in one row are at most this far apart in time")
        for n in opens:
            shifts = [p["dp"][n] for p in points]
            w = max(shifts, key=abs)
            ck.add("P22", f"{n} (ports open) unaffected by pump",
                   PASS if abs(w) <= pt["max_open_shift_pa"] else WARN,
                   ", ".join(f"{p['duty'] / 100 * v_ref:.2f} V: {_fmt(p['dp'][n])} Pa" for p in points),
                   f"|shift| <= {pt['max_open_shift_pa']} Pa",
                   "an open sensor should not see the pump: tubing still on a port, vibration from "
                   "the pump, air drafts, or electrical noise from the motor on that bus")
    except KeyboardInterrupt:
        status = "aborted (Ctrl-C)"
        print("\nStopped by operator. Pump off.")
    except Exception as e:
        status = f"error: {e}"
        ck.add("P99", "pretest ran to the end", FAIL, str(e))
    finally:
        close_all(dev)
        ck.write(run.folder / "checks.csv")
        verdict = ck.verdict() if status == "ok" else "NO-GO"
        run.close(status, notes=f"verdict {verdict}")
    n_w = sum(r["result"] == WARN for r in ck.rows)
    n_f = sum(r["result"] == FAIL for r in ck.rows)
    print(f"\nVerdict: {verdict}   ({n_f} fail, {n_w} warn)   saved {run.folder}")
    if verdict == "GO" and n_w:
        print("GO with warnings: read the notes above before starting T3.")
    return ck, run.folder


def main(argv=None, data_root=DATA_ROOT) -> bool:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--system", default="A")
    p.add_argument("--sim", action="store_true", help="simulated hardware")
    p.add_argument("--yes", action="store_true", help="skip the start prompt")
    p.add_argument("--vsupply", type=float, default=None, help="measured pump supply (VM), V")
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    if not (a.yes or a.sim):
        print("Before starting: loop primed (no bubbles), chip level; chip1 port 1 -> chip inlet, "
              "port 2 -> chip outlet, short air lines; chip2 ports open.")
        input("Press ENTER to start (Ctrl-C to cancel)... ")
    ck, _ = run_pretest(cfg, a.sim, data_root, v_supply=a.vsupply)
    return ck.verdict() == "GO"


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
