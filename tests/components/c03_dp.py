"""C03: AMS5915 dP sensor zero and noise (pump off, loop full and still, taps level).

Pass: no I2C errors and zero SD <= limits.dp_zero_sd_pa (1.7 Pa).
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
    stats, status, _ = zero_test("C03", "dp", a.seconds, a.system, a.sim)
    _, sd = stats.mean_sd("dp")
    ok = status == "ok" and stats.n > 0 and sd <= limit
    if stats.n and stats.floor / stats.n > 0.05:
        print(f"  {stats.floor / stats.n:.0%} of samples at the sensor floor: zero SD is clipped.")
    print(f"  noise limit {limit} Pa")
    print("C03", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
