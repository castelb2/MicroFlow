# check.py - all sensors + pump quick test
from mf_hw import *


def check():
    s, p = Sensors(), Pump()
    for name, fd, n in (("flow", s.f, 9), ("dp_in", s.pin, 2), ("dp_out", s.pout, 2)):
        try:
            os.read(fd, n)
            print("  %-6s answers" % name)
        except OSError as e:
            print("  %-6s NO ANSWER (%s) - check wiring" % (name, e))
    try:
        p.stop()
        print("PUMP OFF, 10 s:")
        r0 = log(s, 10, "off", show=True)
        print("PUMP 30%, 15 s (expect about 400 uL/min):")
        p.set(30)
        r1 = log(s, 15, "on", show=True)[-300:]
    finally:
        p.stop()
    print("RESULT  (%d + %d samples, %d I2C errors)" % (len(r0), len(r1), s.err))
    g = ok("samples arriving (>50 Hz)", len(r0) > 500)
    g &= ok("flow near 0 with pump off: %.1f" % stats(r0, 0)[0], abs(stats(r0, 0)[0]) < 5)
    q = stats(r1, 0)[0]
    g &= ok("flow at 30%%: %.0f uL/min (gravimetric 400)" % q, abs(q - 400) < 60)
    g &= ok("no air in line", sum(r[2] for r in r0 + r1) == 0)
    g &= ok("dp_in > dp_out when pumping: %.0f > %.0f Pa" % (stats(r1, 3)[0], stats(r1, 4)[0]),
            stats(r1, 3)[0] > stats(r1, 4)[0])
    g &= ok("dp_out not stuck at zero: %.0f Pa" % stats(r1, 4)[0], stats(r1, 4)[0] > 5)
    print("GO" if g else "NO-GO (send me this screen)")


check()
