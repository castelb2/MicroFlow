"""Peristaltic pump driven by a TB6612 H-bridge (channel A), PWM speed control via gpiozero."""


class TB6612Pump:
    def __init__(self, pwm_pin: int, in1_pin: int, in2_pin: int, stby_pin: int,
                 pwm_hz: float = 100, reverse: bool = False, supply_v: float = 7.4, **_):
        self.pins = (pwm_pin, in1_pin, in2_pin, stby_pin)
        self.pwm_hz = pwm_hz
        self.reverse = reverse
        self.supply_v = supply_v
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
        pct = min(max(float(pct), 0.0), 100.0)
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
