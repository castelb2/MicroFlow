"""C03: both AMS5915 sensors (dp_in, dp_out): zero and noise (pump off, loop full and still, taps level).

Pass: no I2C errors and zero SD <= limits.dp_zero_sd_pa (1.7 Pa) for each sensor.
Note: the -D part clips below zero; if many samples sit on the floor, SD reads low.

Usage: python -m tests.components.c03_dp --system A [--seconds 120] [--sim]
"""
import argparse
import sys

from microflow import config
from tests.components._zero_test import zero_test


def main(argv=None) -> bool:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--system", default="A")
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--sim", action="store_true")
    a = p.parse_args(argv)
    limit = config.load(a.system)["bench"]["limits"]["dp_zero_sd_pa"]
    stats, status, _ = zero_test("C03", ("dp_in", "dp_out"), a.seconds, a.system, a.sim)
    ok = status == "ok" and stats.n > 0 and stats.errors == 0
    for k in ("dp_in", "dp_out"):
        _, sd = stats.mean_sd(k)
        ok &= sd <= limit
        if stats.floor_fraction(k) > 0.05:
            print(f"  {k}: {stats.floor_fraction(k):.0%} of samples at the sensor zero: SD is clipped.")
    print(f"  noise limit {limit} Pa per sensor")
    print("C03", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
