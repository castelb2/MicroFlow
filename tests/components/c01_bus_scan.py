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
                print("  enable it: 'dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=4,i2c_gpio_scl=5' (no spaces)")
                print("  under [all] at the end of /boot/firmware/config.txt, then reboot.")
                print("  Test now: sudo dtoverlay i2c-gpio bus=3 i2c_gpio_sda=4 i2c_gpio_scl=5")
            for addr, name in want.items():
                print(f"  FAIL  {name} at 0x{addr:02X}")
            ok = False
            continue
        with bus:
            found = []
            for addr in range(0x03, 0x78):
                # Sensirion parts (SLF3S) may NACK a read while idle, so also try a
                # quick write, as i2cdetect does.
                for probe in (lambda: bus.i2c_rdwr(i2c_msg.read(addr, 1)),
                              lambda: bus.write_quick(addr)):
                    try:
                        probe()
                        found.append(addr)
                        break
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
