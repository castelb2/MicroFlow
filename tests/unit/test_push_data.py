"""tools.push_data: run folders go to an orphan data branch, big CSVs gzipped and still readable."""
import subprocess

from analysis.reduce import read_csv
from tools import push_data


def sh(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def test_push_to_data_branch(tmp_path, monkeypatch):
    remote, repo = tmp_path / "remote.git", tmp_path / "MicroFlow"
    sh("init", "-q", "--bare", str(remote), cwd=tmp_path)
    sh("init", "-q", "-b", "code", str(repo), cwd=tmp_path)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        sh("config", k, v, cwd=repo)
    (repo / "README.md").write_text("code\n")
    (repo / ".gitignore").write_text("data/\n")
    sh("add", ".", cwd=repo); sh("commit", "-qm", "code", cwd=repo)
    sh("remote", "add", "origin", str(remote), cwd=repo)
    run = repo / "data" / "20261207_T3_sweep_r1"
    run.mkdir(parents=True)
    (run / "samples.csv").write_text("t,flow\n" + "".join(f"{i},{i * 0.5}\n" for i in range(150_000)))
    (run / "steps.csv").write_text("step\n1\n")
    (repo / "data" / "run_log.csv").write_text("run\n")
    monkeypatch.chdir(repo)

    out = push_data.main([], repo=repo)
    assert out["pushed"]
    files = sh("ls-tree", "-r", "--name-only", "bench-data", cwd=remote).split()
    assert "data/20261207_T3_sweep_r1/samples.csv.gz" in files and "data/20261207_T3_sweep_r1/steps.csv" in files
    assert "README.md" in files and "data/run_log.csv" in files
    assert not any(f == ".gitignore" for f in files)               # no code on the data branch
    assert sh("branch", "--show-current", cwd=repo).strip() == "code"
    cols = read_csv(out["worktree"] / "data/20261207_T3_sweep_r1/samples.csv")
    assert len(cols["flow"]) == 150_000 and cols["flow"][2] == "1.0"
    assert push_data.main([], repo=repo)["committed"] is False      # second run: nothing new
