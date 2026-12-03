"""Shared pump-off logging for C02/C03: record N seconds, print mean/SD, save a run folder."""
import math

from microflow import config
from microflow.hardware import close_all, open_hardware
from microflow.run import DATA_ROOT, Run
from microflow.sensor_hub import SAMPLE_HEADER, RunningStats, SensorHub


def zero_test(test_id: str, key: str, seconds: float, system: str, sim: bool, data_root=DATA_ROOT):
    """key: 'flow' or 'dp'. The pump is opened only to hold it off. Returns (stats, run folder)."""
    cfg = config.load(system)
    clock, dev = open_hardware(cfg, sim=sim, need=("pump", key))
    dev["pump"].stop()
    meta = {"sim": sim, "sensor": cfg["system"]["flow_sensor" if key == "flow" else "dp_sensor"],
            "info": getattr(dev[key], "info", {})}
    run = Run(test_id, f"{key}_zero", cfg["system"]["system"], clock, meta=meta, data_root=data_root)
    hub = SensorHub(clock, {key: dev[key], "pump": dev["pump"]}, run.csv("samples.csv", SAMPLE_HEADER),
                    cfg["system"]["sampling"]["target_hz"])
    stats = RunningStats()
    status = "ok"
    print(f"{test_id}: pump off, loop full and still; logging {seconds:.0f} s ...")
    try:
        hub.run_for(seconds, 0, "log", stats)
    except Exception as e:
        status = f"error: {e}"
    finally:
        close_all(dev)
        run.close(status)
    m, sd = stats.mean_sd(key)
    rate = stats.n / seconds if seconds else math.nan
    print(f"  samples {stats.n} ({rate:.0f} Hz), mean {m:.3f}, SD {sd:.3f}, "
          f"air-in-line {stats.air}, dP at floor {stats.floor}, i2c errors {hub.errors}")
    print(f"  saved {run.folder}")
    return stats, status, run.folder
