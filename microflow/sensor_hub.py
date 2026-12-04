"""Fixed-rate polling of the flow sensor and both dP sensors into one CSV stream.

Loop: pump -> SLF3S -> dp_in -> PDMS chip -> dp_out -> pump.  dp_chip = dp_in - dp_out.
"""
import math

DP_NAMES = ("dp_in", "dp_out")

SAMPLE_HEADER = ["t_s", "step", "duty_pct", "phase", "flow_ul_min", "flow_temp_c",
                 "air_in_line", "high_flow", "dp_in_pa", "dp_in_floor", "dp_out_pa",
                 "dp_out_floor", "dp_chip_pa", "i2c_error"]

STAT_KEYS = ("flow", "temp", "dp_in", "dp_out", "dp_chip")

MAX_CONSECUTIVE_ERRORS = 50


class SensorHub:
    def __init__(self, clock, devices: dict, stream, target_hz: float = 200):
        self.clock = clock
        self.flow = devices.get("flow")
        self.dps = {n: devices[n] for n in DP_NAMES if n in devices}
        self.pump = devices.get("pump")
        self.stream = stream
        self.period = 1.0 / target_hz
        self.overruns = 0
        self.errors = 0
        self._consecutive_errors = 0

    def sample_once(self, step, phase) -> dict:
        t = self.clock.now()
        row = {"flow": math.nan, "temp": math.nan, "air": 0, "high": 0,
               "dp_in": math.nan, "dp_in_floor": 0, "dp_out": math.nan, "dp_out_floor": 0}
        errs = []
        if self.flow is not None:
            try:
                r = self.flow.read()
                row.update(flow=r.flow_ul_min, temp=r.temp_c, air=int(r.air_in_line),
                           high=int(r.high_flow))
            except OSError as e:
                errs.append(f"flow:{e}")
        for name, dev in self.dps.items():
            try:
                r = dev.read()
                row[name] = r.dp_pa
                row[f"{name}_floor"] = int(r.at_floor)
            except OSError as e:
                errs.append(f"{name}:{e}")
        row["dp_chip"] = row["dp_in"] - row["dp_out"]
        if errs:
            self.errors += 1
            self._consecutive_errors += 1
            if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                raise IOError(f"{MAX_CONSECUTIVE_ERRORS} I2C errors in a row: {';'.join(errs)}")
        else:
            self._consecutive_errors = 0
        row["err"] = ";".join(errs)
        duty = self.pump.duty_pct if self.pump is not None else math.nan
        self.stream.write([f"{t:.4f}", step, f"{duty:.2f}", phase,
                           f"{row['flow']:.3f}", f"{row['temp']:.3f}", row["air"], row["high"],
                           f"{row['dp_in']:.3f}", row["dp_in_floor"], f"{row['dp_out']:.3f}",
                           row["dp_out_floor"], f"{row['dp_chip']:.3f}", row["err"]])
        return row

    def run_for(self, seconds: float, step, phase, stats=None) -> None:
        """Sample at the target rate for `seconds`; optionally accumulate into `stats`."""
        t_end = self.clock.now() + seconds
        next_t = self.clock.now()
        while self.clock.now() < t_end:
            row = self.sample_once(step, phase)
            if stats is not None:
                stats.add(row)
            next_t += self.period
            wait = next_t - self.clock.now()
            if wait > 0:
                self.clock.sleep(wait)
            else:
                self.overruns += 1
                next_t = self.clock.now()


class RunningStats:
    """Mean/SD per channel for live console output and pass/fail checks."""

    def __init__(self):
        self.n = 0
        self.errors = 0
        self.sums = {k: [0.0, 0.0, 0] for k in STAT_KEYS}
        self.air = 0
        self.floor = {n: 0 for n in DP_NAMES}

    def add(self, row: dict) -> None:
        self.n += 1
        self.errors += bool(row.get("err"))
        for k in STAT_KEYS:
            v = row.get(k, math.nan)
            if not math.isnan(v):
                s = self.sums[k]
                s[0] += v
                s[1] += v * v
                s[2] += 1
        self.air += row["air"]
        for n in DP_NAMES:
            self.floor[n] += row.get(f"{n}_floor", 0)

    def mean_sd(self, k: str):
        s, ss, n = self.sums[k]
        if n < 2:
            return math.nan, math.nan
        m = s / n
        return m, math.sqrt(max(ss / n - m * m, 0.0) * n / (n - 1))

    def floor_fraction(self, name: str) -> float:
        return self.floor[name] / self.n if self.n else math.nan
