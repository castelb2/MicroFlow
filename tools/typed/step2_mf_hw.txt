# mf_hw.py - MicroFlow sensors + pump (shared by check.py and sweep.py)
import os, sys, time, fcntl, math
from gpiozero import PWMOutputDevice, DigitalOutputDevice

BUS_FLOW, BUS_IN, BUS_OUT = 1, 3, 1
VSUP = 7.4
SETTLE, LOG, ZERO = 10, 20, 60
STEPS = [100, 80, 60, 40, 30] + [25 - 0.5 * i for i in range(21)] + [14.7, 14.5, 14.3, 14.1, 14.0, 13.9]
GRAV = {100: 1697, 80: 1280, 60: 905, 40: 566, 30: 400, 20: 242, 15: 165}
OUT = os.path.expanduser("~/mf_data")
COLS = "flow,temp,air,dp_in,dp_out,dp_chip"


def i2c(bus, addr):
    fd = os.open("/dev/i2c-%d" % bus, os.O_RDWR)
    fcntl.ioctl(fd, 0x0703, addr)
    return fd


def crc(b):
    c = 0xFF
    for x in b:
        c ^= x
        for _ in range(8):
            c = ((c << 1) ^ 0x31) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def s16(hi, lo):
    v = hi << 8 | lo
    return v - 65536 if v > 32767 else v


class Sensors:
    def __init__(self):
        self.f = i2c(BUS_FLOW, 0x08)
        self.pin = i2c(BUS_IN, 0x28)
        self.pout = i2c(BUS_OUT, 0x28)
        self.err = 0
        try:
            os.write(self.f, bytes([0x3F, 0xF9]))
        except OSError:
            pass
        time.sleep(0.5)
        os.write(self.f, bytes([0x36, 0x08]))
        time.sleep(0.1)

    def dp(self, fd):
        b = os.read(fd, 2)
        c = (b[0] & 0x3F) << 8 | b[1]
        return (c - 1638) * 10000.0 / (14745 - 1638)

    def read(self):
        try:
            b = os.read(self.f, 9)
            for i in (0, 3, 6):
                if crc(b[i:i + 2]) != b[i + 2]:
                    raise OSError("crc")
            q = s16(b[0], b[1]) * 2.0
            t = s16(b[3], b[4]) / 200.0
            air = b[7] & 1
            pi = self.dp(self.pin)
            po = self.dp(self.pout)
            return [q, t, air, pi, po, pi - po]
        except OSError:
            self.err += 1
            return None


class Pump:
    def __init__(self):
        self.pwm = PWMOutputDevice(18, frequency=100)
        self.a1 = DigitalOutputDevice(23)
        self.a2 = DigitalOutputDevice(24)
        self.sb = DigitalOutputDevice(22)

    def set(self, duty):
        self.a1.on()
        self.a2.off()
        self.sb.on()
        self.pwm.value = duty / 100.0

    def stop(self):
        self.pwm.value = 0
        self.sb.off()


def log(s, secs, tag, f=None, show=False):
    rows = []
    t0 = time.time()
    nxt = t0
    while time.time() - t0 < secs:
        r = s.read()
        if r:
            rows.append(r)
            if f:
                f.write("%.3f,%s,%s\n" % (time.time() - t0, tag, ",".join("%.3f" % x for x in r)))
            if show and time.time() >= nxt:
                nxt += 1
                print("  flow %7.1f uL/min  T %5.2f C  air %d  dp_in %7.1f  dp_out %7.1f  chip %7.1f Pa" % tuple(r))
        time.sleep(0.01)
    return rows


def stats(rows, k):
    v = [r[k] for r in rows]
    if not v:
        return float("nan"), float("nan")
    m = sum(v) / len(v)
    return m, math.sqrt(sum((x - m) ** 2 for x in v) / max(len(v) - 1, 1))


def ok(name, good):
    print("  %s  %s" % ("PASS" if good else "FAIL", name))
    return good


