"""Fixed-rate polling of the flow and dP sensors into one CSV stream."""
import math

SAMPLE_HEADER = ["t_s", "step", "duty_pct", "phase", "flow_ul_min", "flow_temp_c",
                 "air_in_line", "high_flow", "dp_pa", "dp_temp_c", "dp_at_floor", "i2c_error"]

MAX_CONSECUTIVE_ERRORS = 50


class SensorHub:
    def __init__(self, clock, devices: dict, stream, target_hz: float = 200):
        self.clock = clock
        self.flow = devices.get("flow")
        self.dp = devices.get("dp")
        self.pump = devices.get("pump")
        self.stream = stream
        self.period = 1.0 / target_hz
        self.overruns = 0
        self.errors = 0
        self._consecutive_errors = 0

    def sample_once(self, step, phase) -> dict:
        t = self.clock.now()
        row = {"flow": math.nan, "ftemp": math.nan, "air": 0, "high": 0,
               "dp": math.nan, "dtemp": math.nan, "floor": 0, "err": ""}
        errs = []
        if self.flow is not None:
            try:
                r = self.flow.read()
                row.update(flow=r.flow_ul_min, ftemp=r.temp_c, air=int(r.air_in_line),
                           high=int(r.high_flow))
            except OSError as e:
                errs.append(f"flow:{e}")
        if self.dp is not None:
            try:
                r = self.dp.read()
                row.update(dp=r.dp_pa, dtemp=r.temp_c, floor=int(r.at_floor))
            except OSError as e:
                errs.append(f"dp:{e}")
        if errs:
            self.errors += 1
            self._consecutive_errors += 1
            row["err"] = ";".join(errs)
            if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                raise IOError(f"{MAX_CONSECUTIVE_ERRORS} I2C errors in a row: {row['err']}")
        else:
            self._consecutive_errors = 0
        duty = self.pump.duty_pct if self.pump is not None else math.nan
        self.stream.write([f"{t:.4f}", step, f"{duty:.2f}", phase,
                           f"{row['flow']:.3f}", f"{row['ftemp']:.3f}", row["air"], row["high"],
                           f"{row['dp']:.3f}", f"{row['dtemp']:.2f}", row["floor"], row["err"]])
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
    """Mean/SD of flow and dP for live console output (final numbers come from analysis/)."""

    def __init__(self):
        self.n = 0
        self.sums = {"flow": [0.0, 0.0, 0], "dp": [0.0, 0.0, 0]}
        self.air = 0
        self.floor = 0

    def add(self, row: dict) -> None:
        self.n += 1
        for k in ("flow", "dp"):
            v = row[k]
            if not math.isnan(v):
                s = self.sums[k]
                s[0] += v
                s[1] += v * v
                s[2] += 1
        self.air += row["air"]
        self.floor += row["floor"]

    def mean_sd(self, k: str):
        s, ss, n = self.sums[k]
        if n < 2:
            return math.nan, math.nan
        m = s / n
        return m, math.sqrt(max(ss / n - m * m, 0.0) * n / (n - 1))
