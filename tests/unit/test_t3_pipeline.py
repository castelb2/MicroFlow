"""End to end on simulated hardware: sweep -> reduce -> fit."""
import csv
import json

import pytest

from analysis import t3_fit
from microflow import config
from tests.bench import t3_sweep


def test_step_plan_matches_design():
    steps = t3_sweep.build_steps(config.load("A")["bench"]["t3"])
    duties = [s.duty_pct for s in steps]
    fine = [s.duty_pct for s in steps if s.segment == "fine"]
    assert duties[0] == 0 and duties[-1] == 0
    assert duties[1:6] == [100, 80, 60, 40, 30]
    assert fine[0] == 25.0 and fine[-1] == 15.0 and len(fine) == 21
    assert all(abs((a - b) - 0.5) < 1e-9 for a, b in zip(fine, fine[1:]))
    assert duties[1:-1] == sorted(duties[1:-1], reverse=True)   # always descending
    total_min = sum(s.settle_s + s.log_s for s in steps) / 60
    assert 18 <= total_min <= 22          # ~20 min per run


@pytest.fixture(scope="module")
def sim_runs(tmp_path_factory):
    # Full timing (10 s + 20 s); the simulated clock makes it run in seconds.
    root = tmp_path_factory.mktemp("t3")
    folders = t3_sweep.main(["--sim", "--repeats", "2"], data_root=root)
    return root, folders


def test_quick_rehearsal_runs(tmp_path):
    folders = t3_sweep.main(["--sim", "--quick"], data_root=tmp_path)
    assert len(folders) == 1


def test_sweep_writes_run_folders(sim_runs):
    root, folders = sim_runs
    assert len(folders) == 2
    for f in folders:
        meta = json.loads(open(f"{f}/metadata.json").read())
        assert meta["status"] == "ok" and meta["v_supply"] == 7.4
        with open(f"{f}/steps.csv") as fh:
            assert len(list(csv.DictReader(fh))) == 35      # 100, 80, 60 % skipped: above 3 V rating
    with open(root / "run_log.csv") as fh:
        assert len(list(csv.DictReader(fh))) == 2


def test_fit_recovers_gravimetric_curve(sim_runs):
    root, folders = sim_runs
    res = t3_fit.analyse(folders, "A", save=False, out_root=root)
    fit = res["pooled"]["15-25"]
    # Gravimetric 15-25 %: ~15.6 uL/min per % duty -> /0.074 V per % = ~210 uL/min per V
    assert fit["slope"] == pytest.approx(210, rel=0.10)
    assert fit["r2"] > 0.98
    assert res["stall_duty"] == 13.9
    shared = [c for c in res["compare"] if c["q_gravimetric"] > 0 and c["duty_ref_pct"] >= 15]
    assert shared and all(abs(c["error_pct"]) < 5 for c in shared)
    assert (res["out"] / "report.md").exists()
    report = (res["out"] / "report.md").read_text()
    assert "Simultaneous dP channels" in report and "| chip2 | open |" in report


def test_step_summary_has_both_channels(sim_runs):
    root, folders = sim_runs
    rows = list(csv.DictReader(open(f"{folders[0]}/step_summary.csv")))
    assert all(float(r["chip1_valid"]) == 1 and float(r["chip2_valid"]) == 1 for r in rows)
    zero = float(rows[0]["chip2_mean"])
    assert all(abs(float(r["chip2_mean"]) - zero) < 2 for r in rows)    # open sensor stays put
    assert float(rows[1]["chip1_mean"]) > float(rows[0]["chip1_mean"]) + 50


def test_sweep_without_dp_sensors(tmp_path):
    """--no-dp: flow + pump only (AMS sensors removed); the pump fit still works."""
    from tests.bench import t3_sweep
    from analysis import t3_fit
    folders = t3_sweep.main(["--sim", "--no-dp", "--repeats", "1"], data_root=tmp_path)
    res = t3_fit.analyse(folders, "A", save=False, out_root=tmp_path)
    assert "15-25" in res["pooled"] and res["pooled"]["15-25"]["r2"] > 0.99


def test_other_supply_voltage_keeps_v_eff(tmp_path):
    """At 7.8 V the duties scale down so every step keeps its 7.4 V-reference V_eff; the
    gravimetric comparison and stall are matched on V_eff, so nothing shifts."""
    t3 = config.load("A")["bench"]["t3"]
    ref = t3_sweep.build_steps(t3)
    hi = t3_sweep.build_steps(t3, v_supply=7.8)
    assert all(abs(a.duty_pct * 7.4 - b.duty_pct * 7.8) < 1e-2 for a, b in zip(ref, hi))
    low = t3_sweep.build_steps(t3, v_supply=4.8)
    assert max(s.duty_pct for s in low) == 100.0                       # capped, not > 100 %
    folders = t3_sweep.main(["--sim", "--vsupply", "7.8"], data_root=tmp_path)
    res = t3_fit.analyse(folders, "A", save=False, out_root=tmp_path)
    assert res["stall_duty"] == 13.9                                   # same V_eff as at 7.4 V
    assert res["pooled"]["15-25"]["slope"] == pytest.approx(210, rel=0.10)
    shared = [c for c in res["compare"] if c["q_gravimetric"] > 0 and c["duty_ref_pct"] >= 15]
    assert len(shared) >= 4 and all(abs(c["error_pct"]) < 5 for c in shared)


def test_flow_interpolated_between_steps():
    pts = [{"run": "r", "v_eff": 1.0, "flow": 100.0, "stalled": False},
           {"run": "r", "v_eff": 2.0, "flow": 300.0, "stalled": False}]
    assert t3_fit._flow_at(pts, "r", 1.5) == pytest.approx(200.0)
    assert t3_fit._flow_at(pts, "r", 2.0) == 300.0
    assert t3_fit._flow_at(pts, "r", 2.5) is None                     # no extrapolation


def test_bench_plan_rev3():
    """The real bench plan (not the sim one): within the 3 V rating, ends past the 0.45 V stall."""
    import yaml
    from microflow import REPO_ROOT
    t3 = yaml.safe_load(open(REPO_ROOT / "config/bench.yaml"))["t3"]
    steps = t3_sweep.build_steps(t3, v_supply=7.8, max_v_eff=3.0)
    v = [s.v_eff for s in steps if s.duty_pct > 0]
    assert len(v) == 46 and max(v) <= 3.0 and min(v) < 0.45 < 0.5 < sorted(v)[2]
    assert v == sorted(v, reverse=True)                                 # always descending
    assert 24 <= sum(s.settle_s + s.log_s for s in steps) / 60 <= 27
