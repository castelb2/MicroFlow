"""Unit tests run on the simulated pump, whose curve is the 2026 gravimetric data at 7.4 V.
Pin the T3 reference to that data, so tests don't change when the bench reference is redone."""
import pytest

from microflow import config

SIM_REFERENCE = {"reference_v_supply": 7.4, "gravimetric_csv": "reference/gravimetric_pump_2026.csv"}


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
