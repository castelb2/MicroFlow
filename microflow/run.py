"""Run folders, timestamped CSV files, events and the run log.

Every test writes the same kind of folder:
    data/YYYYMMDD_T#_label_rN/
        metadata.json   who/what/when, config snapshot, git commit
        events.csv      time-stamped notes (step changes, faults, operator marks)
        <name>.csv      data streams
and appends one line to data/run_log.csv.
"""
import csv
import json
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from microflow import REPO_ROOT

DATA_ROOT = REPO_ROOT / "data"


class RealClock:
    """Monotonic seconds since the clock was created."""

    def __init__(self):
        self._t0 = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self._t0

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class SimClock:
    """Virtual clock: sleep() advances time instantly (laptop runs, unit tests)."""

    def __init__(self):
        self._t = 0.0

    def now(self) -> float:
        return self._t

    def sleep(self, seconds: float) -> None:
        self._t += max(seconds, 0.0)


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True, timeout=5)
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO_ROOT,
                               capture_output=True, text=True, timeout=5).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


class CsvStream:
    def __init__(self, path: Path, header: list, flush_every: int = 200):
        self._f = open(path, "w", newline="")
        self._w = csv.writer(self._f)
        self._w.writerow(header)
        self._n = 0
        self._flush_every = flush_every

    def write(self, row) -> None:
        self._w.writerow(row)
        self._n += 1
        if self._n % self._flush_every == 0:
            self._f.flush()

    def close(self) -> None:
        self._f.flush()
        try:
            import os
            os.fsync(self._f.fileno())
        except OSError:
            pass
        self._f.close()


class Run:
    def __init__(self, test: str, label: str, system: str, clock, meta: dict = None,
                 data_root: Path = DATA_ROOT):
        self.data_root = Path(data_root)
        self.data_root.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.test, self.label, self.system = test, label, system
        self.start_utc = datetime.now(timezone.utc)
        prefix = f"{self.start_utc:%Y%m%d}_{test}_{label}_r"
        n = 1 + sum(1 for p in self.data_root.glob(prefix + "*") if p.is_dir())
        self.name = f"{prefix}{n}"
        self.run_number = n
        self.folder = self.data_root / self.name
        self.folder.mkdir()
        self.meta = {
            "run": self.name, "test": test, "label": label, "system": system,
            "start_utc": self.start_utc.isoformat(), "host": socket.gethostname(),
            "git_commit": _git_commit(), **(meta or {}),
        }
        self._streams = []
        self._events = self.csv("events.csv", ["t_s", "event"])
        self._write_meta()
        self.event("run start")

    def _write_meta(self) -> None:
        with open(self.folder / "metadata.json", "w") as f:
            json.dump(self.meta, f, indent=2, default=str)

    def csv(self, name: str, header: list) -> CsvStream:
        s = CsvStream(self.folder / name, header)
        self._streams.append(s)
        return s

    def event(self, text: str) -> None:
        self._events.write([f"{self.clock.now():.4f}", text])

    def close(self, status: str = "ok", notes: str = "") -> None:
        self.event(f"run end: {status}")
        self.meta.update({"end_utc": datetime.now(timezone.utc).isoformat(),
                          "status": status, "notes": notes})
        self._write_meta()
        for s in self._streams:
            s.close()
        log = self.data_root / "run_log.csv"
        new = not log.exists()
        with open(log, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["date", "start", "test", "run", "label", "system", "folder",
                            "status", "notes"])
            w.writerow([f"{self.start_utc:%Y-%m-%d}", f"{self.start_utc:%H:%M:%S}", self.test,
                        self.run_number, self.label, self.system, self.name, status, notes])
