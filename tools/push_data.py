"""Push run folders from data/ to the bench-data branch on GitHub, for processing later.

The code branch stays small: data goes to its own branch (no code on it), through a git worktree
next to the repo (../MicroFlow-data), so the Pi never leaves the code branch. CSV files over 1 MB
(the 200 Hz samples.csv) are gzipped; analysis.reduce reads samples.csv.gz directly.

Usage (on the Pi, from the repo folder):
  python -m tools.push_data --dry-run              # list what would be pushed
  python -m tools.push_data                        # every folder in data/
  python -m tools.push_data data/20261207_T3*      # only these
Folders already on the branch are copied again only if they changed. Raw data stays in data/.

Later, on any computer with the repo:
  git fetch origin bench-data
  git worktree add ../MicroFlow-data bench-data
  python -m analysis.t3_fit ../MicroFlow-data/data/<run1> ../MicroFlow-data/data/<run2> ... --save
"""
import argparse
import gzip
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from microflow import REPO_ROOT

BRANCH = "bench-data"
GZIP_OVER = 1_000_000          # bytes
GITHUB_MAX = 95_000_000        # GitHub refuses files over 100 MB

README = """# MicroFlow bench data

Raw run folders copied from the Pi's `data/` by `python -m tools.push_data` (code branch:
see the repo's README). CSV files over 1 MB are gzipped (`samples.csv.gz`); the analysis scripts
read them as they are. `data/run_log.csv` lists every run.
"""


def git(*args, cwd, check=True, capture=False):
    r = subprocess.run(["git", *args], cwd=cwd, check=False, text=True,
                       stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE if capture else None)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} failed{': ' + r.stderr.strip() if capture else ''}")
    return r


def open_worktree(repo: Path, wt: Path, branch: str, remote: str) -> None:
    """Worktree on the data branch: reuse it, else start from the remote branch, else a new empty branch."""
    if (wt / ".git").exists():
        git("checkout", "-q", branch, cwd=wt)
        if git("fetch", "-q", remote, branch, cwd=wt, check=False, capture=True).returncode == 0:
            git("merge", "-q", "--ff-only", "FETCH_HEAD", cwd=wt)
        return
    git("worktree", "prune", cwd=repo)
    if git("fetch", "-q", remote, branch, cwd=repo, check=False, capture=True).returncode == 0:
        git("worktree", "add", "-q", "-B", branch, str(wt), "FETCH_HEAD", cwd=repo)
        return
    print(f"{branch} is not on {remote} yet: starting it (data only, no code).")
    git("worktree", "add", "-q", "--detach", str(wt), cwd=repo)
    git("checkout", "-q", "--orphan", branch, cwd=wt)
    git("rm", "-rqf", "--ignore-unmatch", ".", cwd=wt)
    (wt / "README.md").write_text(README)


def copy_folder(src: Path, dst: Path) -> list:
    """Copy one run folder, gzipping big CSVs. Returns [(relative name, bytes written)]."""
    out = []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = f.relative_to(src)
        if f.suffix == ".csv" and f.stat().st_size > GZIP_OVER:
            target = dst / rel.with_name(rel.name + ".gz")
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "rb") as i, gzip.GzipFile(target, "wb", mtime=0) as o:   # mtime=0: same bytes each time
                shutil.copyfileobj(i, o)
        else:
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
        out.append((str(target.relative_to(dst)), target.stat().st_size))
    return out


def main(argv=None, repo=REPO_ROOT, worktree=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folders", nargs="*", help="run folders (default: every folder in data/)")
    p.add_argument("--branch", default=BRANCH)
    p.add_argument("--remote", default="origin")
    p.add_argument("--worktree", default=None, help="data checkout (default: ../MicroFlow-data)")
    p.add_argument("--message", default=None, help="commit message")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-push", action="store_true", help="commit only")
    a = p.parse_args(argv)
    repo = Path(repo)
    data = repo / "data"
    folders = [Path(f) for f in a.folders] or sorted(d for d in data.iterdir() if d.is_dir())
    folders = [f if f.is_absolute() else Path.cwd() / f for f in folders]
    missing = [str(f) for f in folders if not f.is_dir()]
    if missing:
        raise SystemExit(f"not a folder: {', '.join(missing)}")
    if not folders:
        raise SystemExit("nothing in data/ to push")

    total = sum(f.stat().st_size for d in folders for f in d.rglob("*") if f.is_file())
    print(f"{len(folders)} run folder(s), {total / 1e6:.1f} MB before compression:")
    for d in folders:
        print(f"  {d.name}")
    if a.dry_run:
        return {"folders": folders}

    wt = Path(worktree or a.worktree or repo.parent / f"{repo.name}-data")
    open_worktree(repo, wt, a.branch, a.remote)
    too_big = []
    for d in folders:
        for name, size in copy_folder(d, wt / "data" / d.name):
            if size > GITHUB_MAX:
                too_big.append(f"{d.name}/{name} ({size / 1e6:.0f} MB)")
    if (data / "run_log.csv").exists():
        shutil.copy2(data / "run_log.csv", wt / "data" / "run_log.csv")
    if too_big:
        raise SystemExit("GitHub refuses files over 100 MB even gzipped, nothing committed:\n  " +
                         "\n  ".join(too_big) + f"\nRemove them from {wt} and copy them to the shared folder.")

    git("add", "-A", "-f", ".", cwd=wt)
    if git("diff", "--cached", "--quiet", cwd=wt, check=False).returncode == 0:
        print(f"Nothing new: {a.branch} already has these folders.")
        return {"worktree": wt, "committed": False}
    msg = a.message or f"Bench data {datetime.now():%Y-%m-%d %H:%M}: " + ", ".join(d.name for d in folders[:6]) + \
        (f" and {len(folders) - 6} more" if len(folders) > 6 else "")
    git("commit", "-q", "-m", msg, cwd=wt)
    size = sum(f.stat().st_size for f in (wt / "data").rglob("*") if f.is_file())
    print(f"Committed on {a.branch} ({size / 1e6:.1f} MB on the branch after compression).")
    if a.no_push:
        return {"worktree": wt, "committed": True}
    for attempt in range(4):
        if git("push", "-u", a.remote, a.branch, cwd=wt, check=False).returncode == 0:
            print(f"Pushed to {a.remote}/{a.branch}.")
            return {"worktree": wt, "committed": True, "pushed": True}
        print(f"push failed, retry {attempt + 1}/3...")
    raise SystemExit(f"Push failed. The commit is safe in {wt}; rerun this script to push again.")


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
