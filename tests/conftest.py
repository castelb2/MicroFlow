"""Unit tests run on the simulated pump, whose curve is the 2026 gravimetric data at 7.4 V.
Pin the T3 reference to that data, so tests don't change when the bench reference is redone."""
import pytest

from microflow import config

SIM_REFERENCE = {"reference_v_supply": 7.4, "gravimetric_csv": "reference/gravimetric_pump_2026.csv",
                 # T3 plan rev 2, written for that curve (stall at 13.9 %)
                 "coarse_pct": [100, 80, 60, 40, 30], "fine": {"start": 25.0, "stop": 15.0, "step": 0.5},
                 "near_stall_pct": [14.75, 14.7, 14.6, 14.5, 14.4, 14.3, 14.2, 14.1, 14.0, 13.9],
                 "fit_ranges_pct": [[15, 25], [15, 40]],
                 "matrix_targets_ul_min": [165, 250, 500, 1000, 1700]}


@pytest.fixture(autouse=True, scope="session")
def sim_reference():
    real = config.load

    def load(*args, **kwargs):
        cfg = real(*args, **kwargs)
        cfg["bench"]["t3"].update(SIM_REFERENCE)
        return cfg
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(config, "load", load)
        yield
