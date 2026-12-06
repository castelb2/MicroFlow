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
            assert len(list(csv.DictReader(fh))) == 38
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
    shared = [c for c in res["compare"] if c["q_gravimetric"] > 0 and c["duty_pct"] >= 15]
    assert shared and all(abs(c["error_pct"]) < 5 for c in shared)
    assert (res["out"] / "report.md").exists()


def test_sweep_without_dp_sensors(tmp_path):
    """--no-dp: flow + pump only (AMS sensors removed); the pump fit still works."""
    from tests.bench import t3_sweep
    from analysis import t3_fit
    folders = t3_sweep.main(["--sim", "--no-dp", "--repeats", "1"], data_root=tmp_path)
    res = t3_fit.analyse(folders, "A", save=False, out_root=tmp_path)
    assert "15-25" in res["pooled"] and res["pooled"]["15-25"]["r2"] > 0.99
