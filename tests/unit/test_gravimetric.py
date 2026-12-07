"""Gravimetric reference script on simulated hardware."""
import pytest

from analysis.t3_fit import load_gravimetric
from microflow.drivers.sim import pump_curve
from tests.bench import gravimetric as g


def test_parse_mass():
    assert g.parse_mass("2600.5") == 2600.5
    assert g.parse_mass(" redo ") == "redo"
    assert g.parse_mass("2.6g") is None and g.parse_mass("-1") is None


def test_reference_file_matches_beaker(tmp_path):
    v_supply, secs = 7.8, 120
    state = {"v": None}
    answers = []

    def ask(prompt):
        if "TARE" in prompt:
            state["v"] = float(prompt.split("V_eff ")[1].split(" V")[0])
            return ""
        q = pump_curve(state["v"] / 7.4 * 100)                     # sim pump: true µL/min
        mass_mg = q / 60 * secs * 1.005                             # what the beaker would hold
        answers.append(mass_mg)
        return "abc" if len(answers) == 1 else ("redo" if len(answers) == 2 else f"{mass_mg:.1f}")

    ref = g.run(["--sim", "--vsupply", str(v_supply), "--v-eff", "2.96", "2.0", "1.5"],
                ask=ask, data_root=tmp_path, ref_dir=tmp_path)
    grav = load_gravimetric(ref, 1.005)
    assert len(grav) == 3                                           # redo did not duplicate a point
    duty = round(2.0 / v_supply * 100, 3)
    q_true = pump_curve(2.0 / 7.4 * 100)
    assert grav[duty][0] == pytest.approx(q_true, rel=0.005)


def test_points_above_rating_are_skipped(tmp_path):
    ref = g.run(["--sim", "--vsupply", "7.8", "--v-eff", "4.0", "2.0", "--seconds", "5"],
                ask=lambda p: "" if "TARE" in p else "100", data_root=tmp_path, ref_dir=tmp_path)
    assert len(load_gravimetric(ref, 1.005)) == 0                   # 5 s rows are not 120 s rows
    assert sum(1 for _ in open(ref)) == 2                           # header + the 2.0 V point only


def test_pump_plot_with_stall_search(tmp_path):
    from analysis import pump_plot
    from microflow import REPO_ROOT
    from tests.components import c07b_stall
    stall = c07b_stall.main(["--sim", "--vsupply", "7.8", "--start", "1.2", "--stop", "0.8"], data_root=tmp_path)
    res = pump_plot.make(REPO_ROOT / "reference/gravimetric_pump_20261207_0240.csv", [stall["folder"]],
                         out_root=tmp_path)
    assert res["fit"]["slope"] == pytest.approx(612, rel=0.01) and res["fit"]["r2"] > 0.99
    assert res["stall"][0][1]["stall_v"] == 1.0
    assert (res["out"] / "summary.md").exists() and (res["out"] / "points.csv").exists()
