"""C02: SLF3S flow sensor zero (pump off, loop full and still).

Pass: no I2C errors, air-in-line flag never set, sample rate reached.
Reports the zero offset (uL/min) that T3 subtracts.

Usage: python -m tests.components.c02_flow --system A [--seconds 60] [--sim]
"""
import argparse
import sys

from tests.components._zero_test import zero_test


def main(argv=None) -> bool:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--system", default="A")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--sim", action="store_true")
    a = p.parse_args(argv)
    stats, status, _ = zero_test("C02", ("flow",), a.seconds, a.system, a.sim)
    ok = status == "ok" and stats.n > 0 and stats.air == 0
    if stats.air:
        print("  Air-in-line flag set: re-prime before T3.")
    print("C02", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
