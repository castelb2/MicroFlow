"""Build the clock + pump + sensors for a system, real or simulated.

Device names: "pump", "flow", and one per entry in config dp_sensors (e.g. "chip1", "chip2").
"""
from microflow.run import RealClock, SimClock

def all_devices(cfg: dict) -> tuple:
    return ("pump", "flow", *cfg["system"]["dp_sensors"])


def dp_names(devices) -> list:
    """dP channel names among devices, in config order."""
    return [k for k in devices if k not in ("pump", "flow")]


def build_hardware(cfg: dict, sim: bool = False, need=None):
    """Return (clock, devices) with devices constructed but NOT opened. need=None: everything."""
    s = cfg["system"]
    dp_cfg = s["dp_sensors"]
    need = all_devices(cfg) if need is None else need
    if sim:
        from microflow.drivers import sim as simdrv
        clock = SimClock()
        pump = simdrv.SimPump(clock, supply_v=s["pump"]["supply_v"], max_v_eff=s["pump"].get("max_v_eff"))
        devices = {"pump": pump, "flow": simdrv.SimFlowSensor(pump)}
        for i, (name, c) in enumerate(dp_cfg.items()):
            devices[name] = simdrv.SimDpSensor(pump, role=c.get("role", "chip"), seed=10 + i,
                                               offset_pa=(3.0, -33.0)[i % 2])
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


def open_hardware(cfg: dict, sim: bool = False, need=None):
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
