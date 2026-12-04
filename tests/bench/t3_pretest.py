"""T3 pretest: check the whole flow loop works before running T3. About 2 minutes.

Loop: pump -> SLF3S-1300F -> AMS (dp_in) -> PDMS chip -> AMS (dp_out) -> pump

Sequence:
  1. Open every device (pump, flow sensor, dp_in, dp_out)
  2. Pump off 20 s: sample rate, I2C errors, fluid temperature, flow zero, air-in-line,
     dP zeros and noise, tap level (dp_in vs dp_out at rest)
  3. Pump at 60, 30, 20 % (descending): flow direction, flow vs gravimetric,
     dp_in > dp_out, outlet clipping, flow and chip dP fall with duty, R_hyd consistent
  4. Pump off 10 s: flow stops
Prints PASS / WARN / FAIL per check and GO / NO-GO. Saves a run folder with samples.csv
and checks.csv.

Usage (on the Pi, loop primed and level):
  python -m tests.bench.t3_pretest --system A
  python -m tests.bench.t3_pretest --sim          # laptop, simulated hardware
"""
import argparse
import csv
import math
import sys

from analysis.t3_fit import load_gravimetric
from microflow import REPO_ROOT, config
from microflow.hardware import ALL, build_hardware, close_all, open_all
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import DP_NAMES, SAMPLE_HEADER, RunningStats, SensorHub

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


def _fmt(x, nd=1):
    return "nan" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def run_pretest(cfg, sim=False, data_root=DATA_ROOT, hardware=None) -> tuple:
    pt = cfg["bench"]["t3_pretest"]
    lim = cfg["bench"]["limits"]
    sys_cfg = cfg["system"]
    ck = Checks()
    print("\n== T3 pretest: pump -> SLF3S -> dp_in -> chip -> dp_out -> pump ==")

    # 1. Devices
    clock, dev = hardware if hardware else build_hardware(cfg, sim, ALL)
    errors = open_all(dev, strict=False)
    for name in ALL:
        where = ""
        if name == "flow":
            where = f"bus {sys_cfg['i2c_bus']} 0x{sys_cfg['flow_sensor']['address']:02X}"
        elif name in sys_cfg["dp_sensors"]:
            c = sys_cfg["dp_sensors"][name]
            where = f"bus {c['bus']} 0x{c['address']:02X}"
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

    run = Run("T3pre", "check", sys_cfg["system"], clock,
              meta={"sim": sim, "pretest": pt, "dp_sensors": sys_cfg["dp_sensors"],
                    "flow_sensor": {**sys_cfg["flow_sensor"], **info}, "pump": sys_cfg["pump"]},
              data_root=data_root)
    hub = SensorHub(clock, dev, run.csv("samples.csv", SAMPLE_HEADER), sys_cfg["sampling"]["target_hz"])
    pump = dev["pump"]
    status = "ok"
    try:
        # 2. Pump off
        pump.stop()
        print(f"\n-- pump off {pt['zero_s']} s (loop full and still) --")
        zs = RunningStats()
        hub.run_for(pt["zero_s"], 0, "zero", zs)
        rate = zs.n / pt["zero_s"]
        ck.add("P3", "sample rate (flow + 2 dP)", PASS if rate >= pt["min_sample_hz"] else WARN,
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
        for n in DP_NAMES:
            m, sd = zs.mean_sd(n)
            zeros[n] = m
            ff = zs.floor_fraction(n)
            res = PASS if sd <= lim["dp_zero_sd_pa"] else WARN
            note = "noisy zero: check grounding and the tubing for vibration"
            if ff > pt["max_floor_fraction"]:
                res, note = WARN, (f"{ff:.0%} of samples at the sensor's zero: the tap reads at or below "
                                   "room pressure, so its SD is clipped (the -D part cannot read negative)")
            ck.add("P8", f"{n} zero and noise", res, f"{_fmt(m)} ± {_fmt(sd, 2)} Pa",
                   f"SD <= {lim['dp_zero_sd_pa']} Pa", note)
        chip_zero = zeros["dp_in"] - zeros["dp_out"]
        ck.add("P9", "tap level (dp_in - dp_out at rest)",
               PASS if abs(chip_zero) <= pt["max_level_offset_pa"] else WARN,
               f"{_fmt(chip_zero)} Pa", f"|x| <= {pt['max_level_offset_pa']} Pa",
               "taps at different heights (~98 Pa per cm) or sensor offsets differ; it is "
               "subtracted as the chip zero, but level the taps if you can")

        # 3. Pump sweep (descending)
        grav = load_gravimetric(REPO_ROOT / cfg["bench"]["t3"]["gravimetric_csv"],
                                cfg["bench"]["t3"]["gravimetric_density_g_ml"])
        points = []
        for i, duty in enumerate(pt["sweep_pct"], start=1):
            pump.set_duty(duty)
            run.event(f"pretest duty {duty}")
            hub.run_for(pt["settle_s"], i, "settle")
            st = RunningStats()
            hub.run_for(pt["log_s"], i, "log", st)
            q, qsd = st.mean_sd("flow")
            din, _ = st.mean_sd("dp_in")
            dout, _ = st.mean_sd("dp_out")
            dchip, _ = st.mean_sd("dp_chip")
            points.append({"duty": duty, "q": q - q0, "qsd": qsd, "dp_in": din, "dp_out": dout,
                           "dp_chip": dchip - chip_zero, "air": st.air,
                           "out_floor": st.floor_fraction("dp_out"), "errors": st.errors, "n": st.n})
            print(f"   duty {duty:5.1f}%  Q {q - q0:7.1f} ± {qsd:4.1f} µL/min   dp_in {din:6.1f}  "
                  f"dp_out {dout:6.1f}  chip ΔP {dchip - chip_zero:6.1f} Pa   air {st.air}")
        pump.stop()

        chk = next((p for p in points if p["duty"] == pt["check_duty_pct"]), points[0])
        ck.add("P10", f"flow direction at {chk['duty']} %", PASS if chk["q"] > 0 else FAIL,
               f"{_fmt(chk['q'])} µL/min", "> 0",
               "negative: set pump.reverse: true in config/system_A.yaml, or the sensor is mounted backwards")
        g = grav.get(round(float(chk["duty"]), 3))
        if g:
            qg = sum(g) / len(g)
            ratio = chk["q"] / qg
            note = "check the flow sensor scale factor (counts_per_ul_min), tubing and pump supply voltage"
            if 1.8 < ratio < 2.2 or 0.45 < ratio < 0.55:
                note = "off by ~2x: the scale factor is likely wrong for this sensor model"
            ck.add("P11", f"flow vs gravimetric at {chk['duty']} %",
                   PASS if abs(ratio - 1) <= pt["expected_flow_tol"] else WARN,
                   f"{_fmt(chk['q'])} vs {_fmt(qg)} µL/min ({(ratio - 1) * 100:+.1f} %)",
                   f"±{pt['expected_flow_tol']:.0%}", note)
        air = sum(p["air"] for p in points)
        ck.add("P12", "air-in-line while pumping", PASS if air == 0 else FAIL, f"{air} samples", "0",
               "bubble in the flow sensor: stop and re-prime")
        run_err = sum(p["errors"] for p in points)
        ck.add("P13", "I2C errors while pumping", PASS if run_err == 0 else WARN,
               f"{run_err} of {sum(p['n'] for p in points)}", "0",
               "errors only with the pump on point to motor noise on the I2C lines")
        order_ok = all(p["dp_in"] > p["dp_out"] and p["dp_chip"] > 0 for p in points)
        ck.add("P14", "pressure falls across the chip", PASS if order_ok else FAIL,
               ", ".join(f"{p['duty']}%: {_fmt(p['dp_chip'])} Pa" for p in points), "chip ΔP > 0",
               "dp_in and dp_out swapped (bus/config) or the loop is plumbed the other way")
        worst_floor = max(p["out_floor"] for p in points)
        ck.add("P15", "dp_out readable while pumping",
               PASS if worst_floor <= pt["max_floor_fraction"] else WARN,
               f"{worst_floor:.0%} clipped", f"<= {pt['max_floor_fraction']:.0%}",
               "the outlet tap is below room pressure (pump suction); the -D part reads 0 there, "
               "so chip ΔP is overestimated. Raise the outlet pressure or use a bidirectional sensor")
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
    a = p.parse_args(argv)
    cfg = config.load(a.system)
    if not (a.yes or a.sim):
        print("Before starting: loop primed (no bubbles), chip level, both taps at the same height.")
        input("Press ENTER to start (Ctrl-C to cancel)... ")
    ck, _ = run_pretest(cfg, a.sim, data_root)
    return ck.verdict() == "GO"


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
