"""Simulated pump, flow sensor and dP sensor, so every script runs on a laptop.

The simulated pump follows the measured gravimetric curve (reference CSV means),
including the flat zone at 14.1-14.7 % and the stall at 13.9 %.
"""
import math
import random

from microflow.drivers.dp_ams5915 import DpReading
from microflow.drivers.flow_slf3s import FlowReading

# Gravimetric means (duty %, uL/min), from reference/gravimetric_pump_2026.csv, at GRAVIMETRIC_V
GRAVIMETRIC_V = 7.4
GRAVIMETRIC_CURVE = [
    (13.9, 0.0), (14.0, 150.8), (14.1, 161.0), (14.7, 161.6), (14.75, 169.8),
    (15.0, 165.3), (20.0, 242.3), (30.0, 399.7), (40.0, 566.1), (60.0, 904.7),
    (80.0, 1280.1), (100.0, 1697.3),
]


def pump_curve(duty_pct: float) -> float:
    if duty_pct < 13.95:
        return 0.0
    pts = GRAVIMETRIC_CURVE
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= duty_pct <= x1:
            return y0 + (y1 - y0) * (duty_pct - x0) / (x1 - x0)
    return pts[-1][1]


class SimPump:
    def __init__(self, clock, supply_v: float = 7.4, tau_s: float = 1.5, max_v_eff: float = None, **_):
        self.clock = clock
        self.supply_v = supply_v
        self.max_v_eff = max_v_eff
        self.limited = 0
        self.tau = tau_s
        self.duty_pct = 0.0
        self._q = 0.0
        self._t = clock.now()

    def open(self):
        pass

    def set_duty(self, pct: float) -> None:
        self.flow()                       # advance the lag before changing input
        from microflow.drivers.pump_tb6612 import cap_duty
        self.duty_pct = cap_duty(self, pct)

    def stop(self) -> None:
        self.set_duty(0)

    def close(self) -> None:
        self.stop()

    def flow(self) -> float:
        """True mean flow with first-order settling (uL/min)."""
        now = self.clock.now()
        dt = now - self._t
        self._t = now
        target = pump_curve(self.duty_pct * self.supply_v / GRAVIMETRIC_V)   # same V_eff, same flow
        self._q += (target - self._q) * (1 - math.exp(-dt / self.tau)) if dt > 0 else 0
        return self._q

    def ripple_hz(self) -> float:
        return 5.0 * self._q / 1700.0


class SimFlowSensor:
    def __init__(self, pump: SimPump, offset_ul_min: float = 1.0, noise_ul_min: float = 2.0,
                 ripple_frac: float = 0.03, seed: int = 1, **_):
        self.pump = pump
        self.offset, self.noise, self.ripple = offset_ul_min, noise_ul_min, ripple_frac
        self.rng = random.Random(seed)
        self.info = {"product_number": "SIM", "serial": "SIM"}

    def open(self):
        pass

    def read(self) -> FlowReading:
        q = self.pump.flow()
        t = self.pump.clock.now()
        q_meas = (q * (1 + self.ripple * math.sin(2 * math.pi * self.pump.ripple_hz() * t))
                  + self.offset + self.rng.gauss(0, self.noise))
        return FlowReading(flow_ul_min=q_meas, temp_c=23.0 + self.rng.gauss(0, 0.02),
                           air_in_line=False, high_flow=False, flags=0)

    def close(self):
        pass


class SimDpSensor:
    """AMS5915-0100-D mounted across a chip (port 1 inlet, port 2 outlet): reads R_chip * Q.

    role "chip": dP = R_chip * Q + offset (R_chip = the paper's model resistance)
    role "open": both ports open, reads only its offset (and noise).
    Like the real part it reads a little below zero (no hard clip); at_floor marks dP <= 0.
    """

    def __init__(self, pump: SimPump, role: str = "chip", r_chip_pa_s_m3: float = 3.16e10,
                 offset_pa: float = 3.0, noise_pa: float = 1.0, seed: int = 2, **_):
        self.pump = pump
        self.r = r_chip_pa_s_m3 if role == "chip" else 0.0
        self.offset, self.noise = offset_pa, noise_pa
        self.rng = random.Random(seed)

    def open(self):
        pass

    def read(self) -> DpReading:
        q_m3_s = self.pump.flow() * 1e-9 / 60.0
        dp = self.r * q_m3_s + self.offset + self.rng.gauss(0, self.noise)
        return DpReading(dp_pa=dp, temp_c=23.0, counts=int(1638 + dp * 13107 / 10000), at_floor=dp <= 0)

    def close(self):
        pass
