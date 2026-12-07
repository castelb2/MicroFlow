"""Gravimetric low range: beaker mass from 1.0 V down to 0.5 V effective voltage (near stall).

Extends reference/gravimetric_pump_20261207_0240.csv (2.96 -> 1.1 V) into the range where the
stall search (C07b) found the pump stops at 0.45 V and restarts from rest at 0.50 V.
Same setup and prompts as tests.bench.gravimetric (open outlet, beaker tared before each point,
cup and beaker within ~2 cm in height, 120 s per point), with two differences:
  - each point starts with a 0.3 s kick at 1.2 V so the pump starts from rest; the extra volume
    of the kick (from the SLF3S) is taken off the beaker mass;
  - a point whose flow is below the stall threshold is flagged: type "redo".
Low flow means little mass (about 220 mg at 0.5 V in 120 s): wait for the last drop and wipe
nothing off the tip during a point.

Usage (on the Pi, line full and dripping):
  python -m tests.bench.gravimetric_low --vsupply 7.8
  python -m tests.bench.gravimetric_low --vsupply 7.8 --seconds 300      # longer, less drop error
Writes data/<date>_GRAV_low_rN/ and reference/gravimetric_pump_low_<YYYYMMDD_HHMM>.csv.
It does not change config/bench.yaml: the T3 reference stays the 2.96 -> 1.1 V file. Plot both:
  python -m analysis.pump_plot --low reference/gravimetric_pump_low_<...>.csv --stall data/<C07b runs>
"""
import sys

from tests.bench import gravimetric

LOW_V_EFF = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5]
KICK_V, KICK_S = 1.2, 0.3


def run(argv=None, **kw) -> str:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--apply" in argv:
        raise SystemExit("--apply is not used here: the low range does not replace the T3 reference.")
    defaults = []
    if "--v-eff" not in argv:
        defaults += ["--v-eff", *map(str, LOW_V_EFF)]
    if "--kick-v" not in argv:
        defaults += ["--kick-v", str(KICK_V), "--kick-s", str(KICK_S)]
    return gravimetric.run(defaults + argv, ref_prefix="gravimetric_pump_low", run_name="low", **kw)


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
