"""T3 pretest on simulated hardware: healthy loop -> GO; known faults -> NO-GO with the right check."""
from microflow import config
from microflow.hardware import build_hardware
from tests.bench import t3_pretest


def _results(ck):
    return {(r["id"], r["check"]): r["result"] for r in ck.rows}


def test_healthy_loop_is_go(tmp_path):
    ck, folder = t3_pretest.run_pretest(config.load("A"), sim=True, data_root=tmp_path)
    assert ck.verdict() == "GO", [r for r in ck.rows if r["result"] == "FAIL"]
    assert (folder / "checks.csv").exists() and (folder / "samples.csv").exists()
    ids = {r["id"] for r in ck.rows}
    assert {"P1", "P6", "P9", "P10", "P11", "P14", "P16", "P18", "P19", "P21", "P22"} <= ids
    res = {r["id"]: r["result"] for r in ck.rows}
    assert res["P21"] == "PASS" and res["P22"] == "PASS" and res["P14"] == "PASS"


def test_both_channels_sampled_together(tmp_path):
    """Every sample row has both dP sensors; chip1 follows the pump, chip2 (open) stays at its zero."""
    import csv
    ck, folder = t3_pretest.run_pretest(config.load("A"), sim=True, data_root=tmp_path)
    rows = list(csv.DictReader(open(folder / "samples.csv")))
    assert rows and all(r["chip1_pa"] != "nan" and r["chip2_pa"] != "nan" for r in rows)
    on = [r for r in rows if r["phase"] == "log" and float(r["duty_pct"]) >= 37]
    off = [r for r in rows if r["phase"] == "zero"]
    mean = lambda rs, k: sum(float(r[k]) for r in rs) / len(rs)
    assert mean(on, "chip1_pa") - mean(off, "chip1_pa") > 50          # chip dP with flow
    assert abs(mean(on, "chip2_pa") - mean(off, "chip2_pa")) < 2      # open ports: no change
    assert all(r["dp_chip_pa"] == r["chip1_pa"] for r in rows)        # primary = chip1


def test_reversed_chip_sensor_fails(tmp_path):
    """chip1 plumbed backwards (port 1 on the chip outlet): chip dP negative -> P14 FAIL."""
    cfg = config.load("A")
    clock, dev = build_hardware(cfg, sim=True)
    dev["chip1"].r = -dev["chip1"].r
    ck, _ = t3_pretest.run_pretest(cfg, data_root=tmp_path, hardware=(clock, dev))
    assert ck.verdict() == "NO-GO"
    assert any(r["id"] == "P14" and r["result"] == "FAIL" for r in ck.rows)


def test_open_sensor_seeing_pump_warns(tmp_path):
    """chip2 should not see the pump; if it does (tube left on a port), P22 warns."""
    cfg = config.load("A")
    clock, dev = build_hardware(cfg, sim=True)
    dev["chip2"].r = 0.2 * dev["chip1"].r
    ck, _ = t3_pretest.run_pretest(cfg, data_root=tmp_path, hardware=(clock, dev))
    assert any(r["id"] == "P22" and r["result"] == "WARN" for r in ck.rows)


def test_missing_sensor_fails(tmp_path):
    cfg = config.load("A")
    clock, dev = build_hardware(cfg, sim=True)

    def broken_open():
        raise OSError("[Errno 121] Remote I/O error")
    dev["chip2"].open = broken_open
    ck, folder = t3_pretest.run_pretest(cfg, data_root=tmp_path, hardware=(clock, dev))
    assert ck.verdict() == "NO-GO" and folder is None
    assert any(r["id"] == "P1" and "chip2" in r["check"] and r["result"] == "FAIL" for r in ck.rows)


def test_ams_check_runs_in_sim(tmp_path):
    from tests.components import c03b_ams_check
    ok = c03b_ams_check.main(["--sim", "--zero"], ask=lambda _: "", data_root=tmp_path)
    assert ok and list(tmp_path.glob("ams_check_*.csv"))


def test_ams_sweep_fit(tmp_path):
    """Fake sensors that read rho*g*h (+ offset) for the depth the operator types."""
    from tests.components import c03b_ams_check as c
    from microflow.drivers.dp_ams5915 import DpReading
    import microflow.hardware as hw
    state = {"p": 0.0}

    class Fake:
        def __init__(self, off, gain):
            self.off, self.gain = off, gain
        def open(self): pass
        def close(self): pass
        def read(self):
            return DpReading(self.gain * state["p"] + self.off, 23.0, 0, False)

    answers = iter(["", "0", "2", "4", "910", "no", "6", "7", "undo", "8", "6", "4", "2", "0", "done"])

    def ask(_):
        a = next(answers)
        try:
            state["p"] = c.SALINE_RHO * c.G * float(a) / 100
        except ValueError:
            pass
        return a

    real = c.build_hardware
    c.build_hardware = lambda cfg, sim, need: (real(cfg, True, need)[0],
                                              {"chip1": Fake(3, 1.0), "chip2": Fake(-33, 1.3)})
    try:
        ok = c.main(["--sweep", "--seconds", "1"], ask=ask, data_root=tmp_path)
    finally:
        c.build_hardware = real
    assert not ok                     # chip2 gain 1.3 -> 236 Pa error at 8 cm: FAIL
    summary = next(p for p in tmp_path.glob("ams_check_*.csv") if not p.name.endswith("_raw.csv"))
    rows = list(__import__("csv").DictReader(open(summary)))
    fits = {r["sensor"]: r for r in rows if r["test"] == "sweep_fit"}
    assert abs(float(fits["chip1"]["gain"]) - 1) < 1e-6 and fits["chip1"]["pass"] == "True"
    assert abs(float(fits["chip2"]["gain"]) - 1.3) < 1e-6 and fits["chip2"]["pass"] == "False"


def test_ams_check_writes_raw_and_meta(tmp_path):
    import csv, json
    from tests.components import c03b_ams_check
    c03b_ams_check.main(["--sim", "--zero", "--seconds", "2"], ask=lambda _: "", data_root=tmp_path)
    raw = next(tmp_path.glob("ams_check_*_raw.csv"))
    rows = list(csv.DictReader(open(raw)))
    samples = [r for r in rows if r["sensor"]]
    assert len(samples) >= 2 * 90                      # ~50 Hz x 2 s x 2 sensors
    assert {r["sensor"] for r in samples} == {"chip1", "chip2"}
    assert [r["event"] for r in rows if r["event"]] == ["start", "end"]
    meta = json.loads(next(tmp_path.glob("ams_check_*_meta.json")).read_text())
    assert meta["result"] == "PASS" and meta["constants"]["accuracy_fso"] == 0.01
    summary = [p for p in tmp_path.glob("ams_check_*.csv") if not p.name.endswith("_raw.csv")]
    assert len(summary) == 1


def test_pretest_at_other_supply_voltage(tmp_path):
    """At 7.8 V the pretest scales duty, so flow still matches gravimetric at the same V_eff."""
    ck, _ = t3_pretest.run_pretest(config.load("A"), sim=True, data_root=tmp_path, v_supply=7.8)
    assert ck.verdict() == "GO"
    assert next(r for r in ck.rows if r["id"] == "P11")["result"] == "PASS"


def test_gravimetric_interpolated_between_points():
    g = {25.641: [946.4], 32.051: [1304.1]}
    q, how = t3_pretest.gravimetric_at(g, 30.0)
    assert abs(q - (946.4 + (1304.1 - 946.4) * (30 - 25.641) / (32.051 - 25.641))) < 1e-9 and "interp" in how
    assert t3_pretest.gravimetric_at(g, 40.0)[0] is None
