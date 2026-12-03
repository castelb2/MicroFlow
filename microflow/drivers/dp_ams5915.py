"""AMS 5915 differential pressure sensor (I2C). Target: AMS5915-0100-D (0-100 mbar).

A read returns 4 bytes: pressure counts (14 bit) then temperature counts (11 bit).
  p = (counts - counts_min) / ((counts_max - counts_min) / (p_max - p_min)) + p_min
  T = t_counts * 200 / 2048 - 50   (deg C)
The -D variant is one-directional: anything below zero reads as counts_min,
so `at_floor` flags samples sitting on that limit (their SD is clipped).
"""
from dataclasses import dataclass


@dataclass
class DpReading:
    dp_pa: float
    temp_c: float
    counts: int
    at_floor: bool


def decode(raw, p_min_mbar: float, p_max_mbar: float, counts_min: int = 1638,
           counts_max: int = 14745) -> DpReading:
    counts = ((raw[0] & 0x3F) << 8) | raw[1]
    t_counts = (raw[2] << 3) | (raw[3] >> 5)
    p_mbar = (counts - counts_min) / ((counts_max - counts_min) / (p_max_mbar - p_min_mbar)) + p_min_mbar
    return DpReading(dp_pa=p_mbar * 100.0, temp_c=t_counts * 200.0 / 2048.0 - 50.0,
                     counts=counts, at_floor=counts <= counts_min)


class AMS5915:
    def __init__(self, bus: int, address: int, p_min_mbar: float, p_max_mbar: float,
                 counts_min: int = 1638, counts_max: int = 14745, **_):
        self.bus_num = bus
        self.address = address
        self.p_min, self.p_max = p_min_mbar, p_max_mbar
        self.counts_min, self.counts_max = counts_min, counts_max
        self.bus = None

    def open(self) -> None:
        from smbus2 import SMBus
        self.bus = SMBus(self.bus_num)
        self.read()                        # fails here if the sensor is missing

    def read(self) -> DpReading:
        from smbus2 import i2c_msg
        msg = i2c_msg.read(self.address, 4)
        self.bus.i2c_rdwr(msg)
        return decode(list(msg), self.p_min, self.p_max, self.counts_min, self.counts_max)

    def close(self) -> None:
        if self.bus is not None:
            self.bus.close()
            self.bus = None
