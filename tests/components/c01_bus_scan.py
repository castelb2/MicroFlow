"""C01: check that the flow sensor and both dP sensors answer on their I2C buses.

Usage: python -m tests.components.c01_bus_scan --system A
"""
import argparse
import sys
from collections import defaultdict

from microflow import config


def main(argv=None) -> bool:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--system", default="A")
    a = p.parse_args(argv)
    cfg = config.load(a.system)["system"]
    from smbus2 import SMBus, i2c_msg
    expected = defaultdict(dict)        # bus -> {address: name}
    expected[cfg["i2c_bus"]][cfg["flow_sensor"]["address"]] = "flow " + cfg["flow_sensor"]["model"]
    for name, c in cfg["dp_sensors"].items():
        expected[c["bus"]][c["address"]] = f"{name} {c['model']} ({c['position']})"
    ok = True
    for bus_num, want in sorted(expected.items()):
        try:
            bus = SMBus(bus_num)
        except (FileNotFoundError, OSError) as e:
            print(f"bus {bus_num}: cannot open /dev/i2c-{bus_num} ({e})")
            if bus_num != 1:
                print("  enable it: add 'dtoverlay=i2c3,pins_4_5' to /boot/firmware/config.txt and reboot")
            for addr, name in want.items():
                print(f"  FAIL  {name} at 0x{addr:02X}")
            ok = False
            continue
        with bus:
            found = []
            for addr in range(0x03, 0x78):
                try:
                    bus.i2c_rdwr(i2c_msg.read(addr, 1))
                    found.append(addr)
                except OSError:
                    pass
        print(f"bus {bus_num}: answering " + (" ".join(f"0x{x:02X}" for x in found) or "none"))
        for addr, name in want.items():
            hit = addr in found
            ok &= hit
            print(f"  {'PASS' if hit else 'FAIL'}  {name} at 0x{addr:02X}")
    print("C01", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
