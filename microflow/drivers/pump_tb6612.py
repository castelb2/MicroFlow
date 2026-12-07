"""Peristaltic pump driven by a TB6612 H-bridge (channel A), PWM speed control via gpiozero."""


def cap_duty(pump, pct: float) -> float:
    """Clamp to 0-100 % and to max_v_eff / supply_v (protects a low-voltage pump motor)."""
    pct = min(max(float(pct), 0.0), 100.0)
    if pump.max_v_eff and pump.supply_v:
        top = 100.0 * pump.max_v_eff / pump.supply_v
        if pct > top + 1e-9:
            pump.limited += 1
            print(f"pump: duty {pct:.1f} % would give {pct / 100 * pump.supply_v:.2f} V > rated "
                  f"{pump.max_v_eff} V; capped at {top:.1f} %")
            pct = top
    return pct


class TB6612Pump:
    def __init__(self, pwm_pin: int, in1_pin: int, in2_pin: int, stby_pin: int,
                 pwm_hz: float = 100, reverse: bool = False, supply_v: float = 7.4,
                 max_v_eff: float = None, **_):
        self.pins = (pwm_pin, in1_pin, in2_pin, stby_pin)
        self.pwm_hz = pwm_hz
        self.reverse = reverse
        self.supply_v = supply_v
        self.max_v_eff = max_v_eff
        self.limited = 0                  # set_duty calls capped by max_v_eff
        self.duty_pct = 0.0
        self._pwm = self._in1 = self._in2 = self._stby = None

    def open(self) -> None:
        from gpiozero import DigitalOutputDevice, PWMOutputDevice
        pwm_pin, in1_pin, in2_pin, stby_pin = self.pins
        self._pwm = PWMOutputDevice(pwm_pin, frequency=self.pwm_hz, initial_value=0)
        self._in1 = DigitalOutputDevice(in1_pin, initial_value=not self.reverse)
        self._in2 = DigitalOutputDevice(in2_pin, initial_value=self.reverse)
        self._stby = DigitalOutputDevice(stby_pin, initial_value=True)

    def set_duty(self, pct: float) -> None:
        pct = cap_duty(self, pct)
        self._pwm.value = pct / 100.0
        self.duty_pct = pct

    def stop(self) -> None:
        if self._pwm is not None:
            self._pwm.value = 0
        self.duty_pct = 0.0

    def close(self) -> None:
        self.stop()
        for dev in (self._stby, self._in1, self._in2, self._pwm):
            if dev is not None:
                if dev is self._stby:
                    dev.off()
                dev.close()
        self._pwm = self._in1 = self._in2 = self._stby = None
