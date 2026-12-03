"""Load the YAML configuration (single source of truth for every number)."""
from pathlib import Path

import yaml

from microflow import REPO_ROOT

CONFIG_DIR = REPO_ROOT / "config"


def load(system: str = "A", config_dir: Path = CONFIG_DIR) -> dict:
    """Return {'system': <system_X.yaml>, 'bench': <bench.yaml>}."""
    system_file = Path(config_dir) / f"system_{system}.yaml"
    bench_file = Path(config_dir) / "bench.yaml"
    if not system_file.exists():
        raise FileNotFoundError(f"No config for system {system!r}: {system_file}")
    with open(system_file) as f:
        sys_cfg = yaml.safe_load(f)
    with open(bench_file) as f:
        bench_cfg = yaml.safe_load(f)
    return {"system": sys_cfg, "bench": bench_cfg}
