"""C01: check that the flow sensor and dP sensor answer on the I2C bus.

Usage: python -m tests.components.c01_bus_scan --system A
"""
import argparse
import sys

from microflow import config


def main(argv=None) -> bool:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--system", default="A")
    a = p.parse_args(argv)
    cfg = config.load(a.system)["system"]
    from smbus2 import SMBus, i2c_msg
    expected = {"flow (" + cfg["flow_sensor"]["model"] + ")": cfg["flow_sensor"]["address"],
                "dP (" + cfg["dp_sensor"]["model"] + ")": cfg["dp_sensor"]["address"]}
    ok = True
    with SMBus(cfg["i2c_bus"]) as bus:
        found = []
        for addr in range(0x03, 0x78):
            try:
                bus.i2c_rdwr(i2c_msg.read(addr, 1))
                found.append(addr)
            except OSError:
                pass
        print("Addresses answering:", " ".join(f"0x{x:02X}" for x in found) or "none")
        for name, addr in expected.items():
            hit = addr in found
            ok &= hit
            print(f"  {'PASS' if hit else 'FAIL'}  {name} at 0x{addr:02X}")
    print("C01", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
