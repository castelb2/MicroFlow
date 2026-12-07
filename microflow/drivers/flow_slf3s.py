"""Sensirion SLF3S liquid flow sensor (I2C). Tested target: SLF3S-1300F.

Protocol (Sensirion SLF3S datasheet):
  start continuous measurement  0x3608 (water) / 0x3615 (IPA)
  stop continuous measurement   0x3FF9
  read product id               0x367C 0xE102, then 18 bytes
  each read returns 9 bytes: flow(2)+CRC, temperature(2)+CRC, flags(2)+CRC
  CRC-8: polynomial 0x31, init 0xFF
  flags: bit0 air-in-line, bit1 high flow, bit5 exponential smoothing active
"""
from dataclasses import dataclass
import time

CMD_STOP = 0x3FF9
CMD_PRODUCT_ID = (0x367C, 0xE102)
FLAG_AIR_IN_LINE = 0x0001
FLAG_HIGH_FLOW = 0x0002
FLAG_SMOOTHING = 0x0020


def crc8(data) -> int:
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _int16(msb: int, lsb: int) -> int:
    v = (msb << 8) | lsb
    return v - 0x10000 if v & 0x8000 else v


def _check_words(raw) -> list:
    """Split raw bytes into 16-bit words, verifying each word's CRC."""
    words = []
    for i in range(0, len(raw), 3):
        msb, lsb, crc = raw[i], raw[i + 1], raw[i + 2]
        if crc8((msb, lsb)) != crc:
            raise IOError(f"SLF3S CRC mismatch at byte {i}")
        words.append((msb, lsb))
    return words


@dataclass
class FlowReading:
    flow_ul_min: float
    temp_c: float
    air_in_line: bool
    high_flow: bool
    flags: int


def decode(raw, counts_per_ul_min: float, counts_per_deg_c: float = 200.0) -> FlowReading:
    """Convert the 9-byte measurement frame to engineering units."""
    (f_m, f_l), (t_m, t_l), (s_m, s_l) = _check_words(raw)
    flags = (s_m << 8) | s_l
    return FlowReading(
        flow_ul_min=_int16(f_m, f_l) / counts_per_ul_min,
        temp_c=_int16(t_m, t_l) / counts_per_deg_c,
        air_in_line=bool(flags & FLAG_AIR_IN_LINE),
        high_flow=bool(flags & FLAG_HIGH_FLOW),
        flags=flags,
    )


class SLF3S:
    def __init__(self, bus: int, address: int, counts_per_ul_min: float,
                 start_cmd: int = 0x3608, counts_per_deg_c: float = 200.0, **_):
        self.bus_num = bus
        self.address = address
        self.counts_per_ul_min = counts_per_ul_min
        self.counts_per_deg_c = counts_per_deg_c
        self.start_cmd = start_cmd
        self.bus = None
        self.info = {}

    def _write(self, *words) -> None:
        from smbus2 import i2c_msg
        data = []
        for w in words:
            data += [(w >> 8) & 0xFF, w & 0xFF]
        self.bus.i2c_rdwr(i2c_msg.write(self.address, data))

    def _read(self, n: int) -> list:
        from smbus2 import i2c_msg
        msg = i2c_msg.read(self.address, n)
        self.bus.i2c_rdwr(msg)
        return list(msg)

    def _product_id(self) -> dict:
        # Two separate commands, as in Sensirion's driver (0x367C, then 0xE102 + read 18 bytes).
        self._write(CMD_PRODUCT_ID[0])
        time.sleep(0.001)
        self._write(CMD_PRODUCT_ID[1])
        time.sleep(0.001)
        words = _check_words(self._read(18))
        product = (words[0][0] << 24) | (words[0][1] << 16) | (words[1][0] << 8) | words[1][1]
        serial = 0
        for msb, lsb in words[2:6]:
            serial = (serial << 16) | (msb << 8) | lsb
        return {"product_number": f"0x{product:08X}", "serial": f"0x{serial:016X}"}

    def open(self, attempts: int = 3) -> None:
        """Stop any running measurement, read the ID (optional), start measuring, and check one
        measurement frame. Only a failed measurement makes open() fail."""
        from smbus2 import SMBus
        self.bus = SMBus(self.bus_num)
        last = None
        for i in range(attempts):
            try:
                self._write(CMD_STOP)      # in case it was left measuring (may NACK if idle)
            except OSError:
                pass
            time.sleep(0.05)
            try:
                self.info = self._product_id()
            except (OSError, IOError) as e:
                self.info = {"product_number": "unread", "serial": "unread", "id_error": str(e)}
            try:
                self._write(self.start_cmd)
                time.sleep(0.06)           # first valid result after ~60 ms
                self.read()
                return
            except (OSError, IOError) as e:
                last = e
                time.sleep(0.2 * (i + 1))
        self.bus.close()
        self.bus = None
        raise OSError(f"SLF3S at bus {self.bus_num} 0x{self.address:02X}: no measurement after "
                      f"{attempts} tries ({last}); ID: {self.info.get('id_error', 'ok')}")

    def read(self) -> FlowReading:
        return decode(self._read(9), self.counts_per_ul_min, self.counts_per_deg_c)

    def close(self) -> None:
        if self.bus is not None:
            try:
                self._write(CMD_STOP)
            except OSError:
                pass
            self.bus.close()
            self.bus = None
