# sweep.py - T3 sweep.  python3 sweep.py 3   |  python3 sweep.py quick  |  python3 sweep.py fit FILES
from mf_hw import *


def sweep(rep):
    os.makedirs(OUT, exist_ok=True)
    name = os.path.join(OUT, time.strftime("%Y%m%d_%H%M") + "_T3_r%d" % rep)
    s, p = Sensors(), Pump()
    f = open(name + "_samples.csv", "w")
    f.write("t_s,step," + COLS + "\n")
    g = open(name + "_steps.csv", "w")
    g.write("rep,duty,v_eff,n,flow,flow_sd,temp,air,dp_in,dp_out,dp_chip,dp_chip_sd,errors\n")
    try:
        p.stop()
        print("RUN %d: zero, pump off %d s" % (rep, ZERO))
        z = log(s, ZERO, "zero", f)
        dz = stats(z, 5)[0]
        print("  zero flow %.1f uL/min, chip dP %.1f Pa" % (stats(z, 0)[0], dz))
        for i, d in enumerate(STEPS):
            p.set(d)
            log(s, SETTLE, "s%g" % d, f)
            r = log(s, LOG, "%g" % d, f)
            q, qsd = stats(r, 0)
            c, csd = stats(r, 5)
            air = sum(x[2] for x in r)
            g.write("%d,%g,%.4f,%d,%.2f,%.2f,%.2f,%d,%.1f,%.1f,%.1f,%.1f,%d\n" % (
                rep, d, d / 100 * VSUP, len(r), q, qsd, stats(r, 1)[0], air,
                stats(r, 3)[0], stats(r, 4)[0], c - dz, csd, s.err))
            f.flush()
            g.flush()
            ref = GRAV.get(d)
            print("[%2d/%d] %5.2f%%  flow %7.1f +- %5.1f  chip %7.1f Pa%s%s%s" % (
                i + 1, len(STEPS), d, q, qsd, c - dz, "  grav %d" % ref if ref else "",
                "  AIR!" if air else "", "  STALLED" if q < 20 else ""))
        p.stop()
        log(s, ZERO, "zero_end", f)
    finally:
        p.stop()
        f.close()
        g.close()
    return name + "_steps.csv"


def fit(files):
    out = open(os.path.join(OUT, time.strftime("%Y%m%d_%H%M") + "_T3_fit.txt"), "w")
    for lo, hi in ((15, 25), (15, 40)):
        pts = []
        for fn in files:
            for line in open(fn).readlines()[1:]:
                c = line.split(",")
                if lo <= float(c[1]) <= hi:
                    pts.append((float(c[2]), float(c[4])))
        n = len(pts)
        mx = sum(x for x, y in pts) / n
        my = sum(y for x, y in pts) / n
        sxx = sum((x - mx) ** 2 for x, y in pts)
        a = sum((x - mx) * (y - my) for x, y in pts) / sxx
        b = my - a * mx
        r2 = 1 - sum((y - a * x - b) ** 2 for x, y in pts) / sum((y - my) ** 2 for x, y in pts)
        t = "duty %g-%g%%, %d points: Q = %.2f * V + %.1f uL/min  (= %.3f * duty + %.1f)  R2 = %.4f" % (
            lo, hi, n, a, b, a * VSUP / 100, b, r2)
        print(t)
        out.write(t + "\n")
    out.write("gravimetric 15-40%: Q = 16.02 * duty - 77.3, R2 0.9996\n")
    out.close()
    print("gravimetric 15-40%: Q = 16.02 * duty - 77.3")


cmd = sys.argv[1] if len(sys.argv) > 1 else "3"
if cmd == "quick":
    SETTLE, LOG, ZERO = 2, 3, 5
    STEPS = [100, 30, 20, 15]
    sweep(0)
elif cmd == "fit":
    fit(sys.argv[2:])
else:
    fit([sweep(k + 1) for k in range(int(cmd))])
