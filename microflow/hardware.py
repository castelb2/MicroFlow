"""Build the clock + pump + sensors for a system, real or simulated.

Device names: "pump", "flow", and one per entry in config dp_sensors ("dp_in", "dp_out").
"""
from microflow.run import RealClock, SimClock

ALL = ("pump", "flow", "dp_in", "dp_out")


def build_hardware(cfg: dict, sim: bool = False, need=ALL):
    """Return (clock, devices) with devices constructed but NOT opened."""
    s = cfg["system"]
    dp_cfg = s["dp_sensors"]
    if sim:
        from microflow.drivers import sim as simdrv
        clock = SimClock()
        pump = simdrv.SimPump(clock, supply_v=s["pump"]["supply_v"])
        devices = {"pump": pump, "flow": simdrv.SimFlowSensor(pump)}
        for i, name in enumerate(dp_cfg):
            devices[name] = simdrv.SimDpSensor(pump, tap=name, seed=10 + i)
    else:
        clock = RealClock()
        devices = {}
        if "pump" in need:
            from microflow.drivers.pump_tb6612 import TB6612Pump
            devices["pump"] = TB6612Pump(**s["pump"])
        if "flow" in need:
            from microflow.drivers.flow_slf3s import SLF3S
            devices["flow"] = SLF3S(bus=s["i2c_bus"], **s["flow_sensor"])
        from microflow.drivers.dp_ams5915 import AMS5915
        for name, c in dp_cfg.items():
            if name in need:
                devices[name] = AMS5915(**c)
    return clock, {k: v for k, v in devices.items() if k in need}


def open_all(devices: dict, strict: bool = True) -> dict:
    """Open every device. strict: close and raise on the first failure.
    Not strict: return {name: error} and drop failed devices from `devices`."""
    errors, opened = {}, []
    for name, d in list(devices.items()):
        try:
            d.open()
            opened.append(d)
        except Exception as e:
            if strict:
                for o in opened:
                    o.close()
                raise RuntimeError(f"{name} failed to open: {e}") from e
            errors[name] = str(e)
            del devices[name]
    return errors


def open_hardware(cfg: dict, sim: bool = False, need=ALL):
    """Return (clock, devices); all devices opened, or an exception naming the one that failed."""
    clock, devices = build_hardware(cfg, sim, need)
    open_all(devices, strict=True)
    return clock, devices


def close_all(devices: dict) -> None:
    pump = devices.get("pump")
    if pump is not None:
        pump.stop()                       # pump off first, always
    for d in devices.values():
        try:
            d.close()
        except Exception as e:            # keep closing the rest
            print(f"warning: close failed for {type(d).__name__}: {e}")
