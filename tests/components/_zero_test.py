"""Shared pump-off logging for C02/C03: record N seconds, print mean/SD, save a run folder."""
from microflow import config
from microflow.hardware import close_all, open_hardware
from microflow.run import DATA_ROOT, Run
from microflow.hardware import dp_names
from microflow.sensor_hub import RunningStats, SensorHub, sample_header


def zero_test(test_id: str, keys, seconds: float, system: str, sim: bool, data_root=DATA_ROOT):
    """keys: devices to log, e.g. ("flow",) or ("chip1", "chip2"). The pump is opened only to
    hold it off. Returns (stats, status, run folder)."""
    cfg = config.load(system)
    clock, dev = open_hardware(cfg, sim=sim, need=("pump", *keys))
    dev["pump"].stop()
    sys_cfg = cfg["system"]
    meta = {"sim": sim, "sensors": {k: (sys_cfg["flow_sensor"] if k == "flow" else sys_cfg["dp_sensors"][k])
                                    for k in keys},
            "info": {k: getattr(dev[k], "info", {}) for k in keys}}
    run = Run(test_id, "zero", sys_cfg["system"], clock, meta=meta, data_root=data_root)
    names = dp_names(dev)
    hub = SensorHub(clock, dev, run.csv("samples.csv", sample_header(names)), sys_cfg["sampling"]["target_hz"],
                    primary=sys_cfg.get("primary_dp"))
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
    print(f"  samples {stats.n} ({stats.n / seconds:.0f} Hz), i2c errors {hub.errors}, air-in-line {stats.air}")
    for k in keys:
        m, sd = stats.mean_sd(k)
        extra = f", at sensor zero {stats.floor_fraction(k):.0%}" if k in stats.floor else ""
        print(f"  {k:7s} mean {m:9.3f}  SD {sd:7.3f}{extra}")
    if names:
        print(f"  rows with every dP sensor read: "
              + ", ".join(f"{n} {stats.valid_fraction(n):.1%}" for n in names)
              + f"; row read time {stats.mean_sd('read_ms')[0]:.2f} ms")
    print(f"  saved {run.folder}")
    return stats, status, run.folder
