"""Fixed-rate polling of the flow sensor and every dP sensor into one CSV stream.

Loop: pump -> SLF3S -> PDMS chip 1 -> pump. Each AMS5915 sits across one chip
(port 1 inlet, port 2 outlet) and reads that chip's dP directly. All sensors are read
in the same sample row, one after another, so the channels share one timestamp;
read_ms is how long the whole row took (flow + every dP sensor).
dp_chip = the primary chip's dP (config primary_dp), used by the T3 analysis.
"""
import math

MAX_CONSECUTIVE_ERRORS = 50


def sample_header(dp_names) -> list:
    cols = ["t_s", "step", "duty_pct", "phase", "flow_ul_min", "flow_temp_c", "air_in_line", "high_flow"]
    for n in dp_names:
        cols += [f"{n}_pa", f"{n}_floor"]
    return cols + ["dp_chip_pa", "read_ms", "i2c_error"]


class SensorHub:
    def __init__(self, clock, devices: dict, stream, target_hz: float = 200, primary=None):
        self.clock = clock
        self.flow = devices.get("flow")
        self.dps = {n: d for n, d in devices.items() if n not in ("pump", "flow")}
        self.primary = primary if primary in self.dps else next(iter(self.dps), None)
        self.pump = devices.get("pump")
        self.stream = stream
        self.period = 1.0 / target_hz
        self.overruns = 0
        self.errors = 0
        self._consecutive_errors = 0

    @property
    def header(self) -> list:
        return sample_header(self.dps)

    def sample_once(self, step, phase) -> dict:
        t = self.clock.now()
        row = {"flow": math.nan, "temp": math.nan, "air": 0, "high": 0}
        errs = []
        if self.flow is not None:
            try:
                r = self.flow.read()
                row.update(flow=r.flow_ul_min, temp=r.temp_c, air=int(r.air_in_line),
                           high=int(r.high_flow))
            except OSError as e:
                errs.append(f"flow:{e}")
        for name, dev in self.dps.items():
            row[name], row[f"{name}_floor"] = math.nan, 0
            try:
                r = dev.read()
                row[name] = r.dp_pa
                row[f"{name}_floor"] = int(r.at_floor)
            except OSError as e:
                errs.append(f"{name}:{e}")
        row["dp_chip"] = row[self.primary] if self.primary else math.nan
        row["read_ms"] = (self.clock.now() - t) * 1000.0
        if errs:
            self.errors += 1
            self._consecutive_errors += 1
            if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                raise IOError(f"{MAX_CONSECUTIVE_ERRORS} I2C errors in a row: {';'.join(errs)}")
        else:
            self._consecutive_errors = 0
        row["err"] = ";".join(errs)
        duty = self.pump.duty_pct if self.pump is not None else math.nan
        out = [f"{t:.4f}", step, f"{duty:.2f}", phase,
               f"{row['flow']:.3f}", f"{row['temp']:.3f}", row["air"], row["high"]]
        for name in self.dps:
            out += [f"{row[name]:.3f}", row[f"{name}_floor"]]
        self.stream.write(out + [f"{row['dp_chip']:.3f}", f"{row['read_ms']:.2f}", row["err"]])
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
    """Mean/SD per numeric channel (any float in the row), floor counts, air, errors."""

    def __init__(self):
        self.n = 0
        self.errors = 0
        self.sums = {}
        self.air = 0
        self.floor = {}
        self.max = {}

    def add(self, row: dict) -> None:
        self.n += 1
        self.errors += bool(row.get("err"))
        self.air += row.get("air", 0)
        for k, v in row.items():
            if k.endswith("_floor"):
                self.floor[k[:-6]] = self.floor.get(k[:-6], 0) + v
            elif isinstance(v, float) and not math.isnan(v):
                s = self.sums.setdefault(k, [0.0, 0.0, 0])
                s[0] += v
                s[1] += v * v
                s[2] += 1
                if v > self.max.get(k, -math.inf):
                    self.max[k] = v

    def mean_sd(self, k: str):
        s, ss, n = self.sums.get(k, (0.0, 0.0, 0))
        if n < 2:
            return math.nan, math.nan
        m = s / n
        return m, math.sqrt(max(ss / n - m * m, 0.0) * n / (n - 1))

    def valid_fraction(self, k: str) -> float:
        """Share of sample rows with a good reading on channel k."""
        return self.sums.get(k, (0, 0, 0))[2] / self.n if self.n else math.nan

    def floor_fraction(self, name: str) -> float:
        return self.floor.get(name, 0) / self.n if self.n else math.nan
