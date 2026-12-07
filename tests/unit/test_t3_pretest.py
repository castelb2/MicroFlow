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
    assert {"P1", "P6", "P9", "P10", "P11", "P14", "P16", "P18", "P19"} <= ids


def test_swapped_dp_sensors_fail(tmp_path):
    cfg = config.load("A")
    clock, dev = build_hardware(cfg, sim=True)
    dev["dp_in"], dev["dp_out"] = dev["dp_out"], dev["dp_in"]
    ck, _ = t3_pretest.run_pretest(cfg, data_root=tmp_path, hardware=(clock, dev))
    assert ck.verdict() == "NO-GO"
    assert any(r["id"] == "P14" and r["result"] == "FAIL" for r in ck.rows)


def test_missing_sensor_fails(tmp_path):
    cfg = config.load("A")
    clock, dev = build_hardware(cfg, sim=True)

    def broken_open():
        raise OSError("[Errno 121] Remote I/O error")
    dev["dp_out"].open = broken_open
    ck, folder = t3_pretest.run_pretest(cfg, data_root=tmp_path, hardware=(clock, dev))
    assert ck.verdict() == "NO-GO" and folder is None
    assert any(r["id"] == "P1" and "dp_out" in r["check"] and r["result"] == "FAIL" for r in ck.rows)


def test_ams_check_runs_in_sim(tmp_path):
    from tests.components import c03b_ams_check
    ok = c03b_ams_check.main(["--sim", "--zero"], ask=lambda _: "", data_root=tmp_path)
    assert ok and list(tmp_path.glob("ams_check_*.csv"))
