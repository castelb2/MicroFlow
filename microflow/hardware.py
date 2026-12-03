"""Build the clock + pump + sensors for a system, real or simulated."""
from microflow.run import RealClock, SimClock


def open_hardware(cfg: dict, sim: bool = False, need=("pump", "flow", "dp")):
    """Return (clock, devices) where devices has keys from `need`; all are opened."""
    s = cfg["system"]
    devices = {}
    if sim:
        from microflow.drivers import sim as simdrv
        clock = SimClock()
        pump = simdrv.SimPump(clock, supply_v=s["pump"]["supply_v"])
        devices = {"pump": pump, "flow": simdrv.SimFlowSensor(pump), "dp": simdrv.SimDpSensor(pump)}
        devices = {k: v for k, v in devices.items() if k in need}
    else:
        clock = RealClock()
        if "pump" in need:
            from microflow.drivers.pump_tb6612 import TB6612Pump
            devices["pump"] = TB6612Pump(**s["pump"])
        if "flow" in need:
            from microflow.drivers.flow_slf3s import SLF3S
            devices["flow"] = SLF3S(bus=s["i2c_bus"], **s["flow_sensor"])
        if "dp" in need:
            from microflow.drivers.dp_ams5915 import AMS5915
            devices["dp"] = AMS5915(bus=s["i2c_bus"], **s["dp_sensor"])
    opened = []
    try:
        for d in devices.values():
            d.open()
            opened.append(d)
    except Exception:
        for d in opened:
            d.close()
        raise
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
