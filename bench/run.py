"""Run the benchmark matrix: every (repo, task, arm) once per repeat, headless Claude Code.

Usage: uv run --no-project python -m bench.run --repeat 1 [--arms a,b] [--repos r] [--tasks t] [--parallel 3]
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench.metrics import parse_stream

ROOT = Path(__file__).resolve().parent.parent
WS = ROOT / "workspace"
ARMS = ["baseline", "caveman-skill", "caveman-proxy", "graphify", "serena"]
MODEL = os.environ.get("BENCH_MODEL", "sonnet")
MAX_TURNS = os.environ.get("BENCH_MAX_TURNS", "80")
RUN_TIMEOUT_S = int(os.environ.get("BENCH_TIMEOUT_S", "1800"))
PG = os.environ.get("BENCH_PG", "postgres://saleor:saleor@localhost:55432")
_locks: dict[str, threading.Lock] = {}
STOP = threading.Event()  # set when the subscription quota is exhausted


def sh(cmd, cwd=None, env=None, check=True, **kw):
    return subprocess.run(cmd, cwd=cwd, env=env, check=check, text=True, capture_output=True, **kw)


def repo_ids() -> list[str]:
    return [l.split()[0] for l in (ROOT / "repos.lock").read_text().splitlines() if l.strip() and not l.startswith("#")]


def arm_env(repo: str, arm: str, cfg: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC_MODEL"))}
    env.update(CLAUDE_CONFIG_DIR=str(cfg), DO_NOT_TRACK="1", MCP_TIMEOUT="120000", DISABLE_AUTOUPDATER="1")
    if repo == "python-django":
        venv = WS / repo / "venv"
        env.update(VENV=str(venv), PATH=f"{venv}/bin:{env['PATH']}",
                   DATABASE_URL=f"{PG}/saleor_{arm.replace('-', '_')}", SECRET_KEY="benchmark",
                   # one pre-migrated test DB per arm (cloned from a template), no xdist worker DBs
                   PYTEST_ADDOPTS="-n 0 --reuse-db")
    return env


def config_dir(arm: str) -> Path:
    cfg = ROOT / ".arm-config" / arm
    if not cfg.exists():
        cfg.mkdir(parents=True)
        # symlink, not copy: OAuth refreshes then stay in sync with the user's main login
        (cfg / ".credentials.json").symlink_to(Path.home() / ".claude" / ".credentials.json")
    return cfg


def prepare(repo: str, arm: str) -> Path:
    """Create workspace/<repo>/arms/<arm>: a copy of base + the arm's artifacts, committed as 'arm-setup'."""
    wd = WS / repo / "arms" / arm
    if (wd / ".arm-ready").exists():
        return wd
    if wd.exists():
        shutil.rmtree(wd)
    wd.parent.mkdir(parents=True, exist_ok=True)
    sh(["cp", "-a", str(WS / repo / "base"), str(wd)])
    hidden = {f.name for f in (ROOT / "tasks" / repo).glob("*/acceptance/*")}
    for leftover in wd.rglob("*"):  # never ship a grader's hidden test to the agent
        if leftover.name in hidden and "node_modules" not in leftover.parts:
            leftover.unlink()
    with open(wd / ".git" / "info" / "exclude", "a") as f:
        f.write("\n.arm-ready\n.arm-prepare.log\n.grade.log\n.serena/\ngraphify-out/\n")
    cfg = config_dir(arm)
    t0 = time.time()
    p = sh(["bash", str(ROOT / "arms" / arm / "prepare.sh"), repo, str(wd), str(cfg)], cwd=wd,
           env=arm_env(repo, arm, cfg), check=False)
    (wd / ".arm-prepare.log").write_text(p.stdout + p.stderr)
    if p.returncode != 0:
        raise RuntimeError(f"prepare {repo}/{arm} failed, see {wd}/.arm-prepare.log")
    git = ["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost"]
    sh(git + ["add", "-A"], cwd=wd)
    sh(git + ["commit", "-q", "--no-verify", "--allow-empty", "-m", "arm-setup"], cwd=wd)
    (wd / ".arm-ready").write_text(json.dumps({"prepare_seconds": round(time.time() - t0, 1)}))
    return wd


def reset(wd: Path) -> None:
    sh(["git", "reset", "-q", "--hard", "HEAD"], cwd=wd)
    sh(["git", "clean", "-q", "-fd"], cwd=wd)  # keeps ignored files: deps, build output, indexes


def versions() -> dict:
    def v(cmd):
        try:
            return sh(cmd, check=False).stdout.strip().splitlines()[0]
        except Exception:
            return None
    return {"claude": v(["claude", "--version"]), "caveman": v(["npm", "ls", "-g", "@caveman-ai/cli", "--depth=0"]) and "5.1.0",
            "graphify": v(["graphify", "--version"]), "serena": v(["serena", "--version"])}


def run_one(repo: str, task: str, arm: str, repeat: int, out_dir: Path, vers: dict) -> None:
    name = f"{repo}__{task}__{arm}"
    if (out_dir / f"{name}.json").exists() or STOP.is_set():
        return
    with _locks.setdefault(f"{repo}/{arm}", threading.Lock()):
        if STOP.is_set():
            return
        wd = prepare(repo, arm)
        reset(wd)
        cfg = config_dir(arm)
        tdir = ROOT / "tasks" / repo / task
        prompt = (tdir / "prompt.md").read_text()
        launcher = (ROOT / "arms" / arm / "launcher")
        cmd = launcher.read_text().split() if launcher.exists() else ["claude"]
        cmd += ["-p", prompt, "--output-format", "stream-json", "--verbose", "--model", MODEL,
                "--permission-mode", "bypassPermissions", "--max-turns", MAX_TURNS, "--strict-mcp-config"]
        mcp = ROOT / "arms" / arm / "mcp.json"
        if mcp.exists():
            cmd += ["--mcp-config", mcp.read_text().replace("{WD}", str(wd))]
        stream = out_dir / f"{name}.stream.jsonl"
        t0 = time.time()
        with open(stream, "w") as f:
            try:
                subprocess.run(cmd, cwd=wd, env=arm_env(repo, arm, cfg), stdout=f, stderr=subprocess.DEVNULL,
                               stdin=subprocess.DEVNULL, timeout=RUN_TIMEOUT_S)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
        wall = time.time() - t0
        m = parse_stream(stream)
        if m["rate_limited"]:  # don't store quota failures as results; resume re-runs them
            STOP.set()
            stream.unlink(missing_ok=True)
            reset(wd)
            print(f"[r{repeat}] {name}: usage limit / no result, stopping. Re-run the same command later.", flush=True)
            return
        answer = out_dir / f"{name}.answer.md"
        answer.write_text(m["answer"])
        diff = sh(["git", "diff", "HEAD"], cwd=wd, check=False).stdout
        sh(["git", "add", "-A", "-N"], cwd=wd, check=False)
        diff = sh(["git", "diff", "HEAD"], cwd=wd, check=False).stdout
        (out_dir / f"{name}.diff").write_text(diff)
        g = sh(["bash", str(tdir / "grade.sh"), str(wd), str(answer)], env=arm_env(repo, arm, cfg), check=False)
        score = next((float(l.split("=", 1)[1]) for l in g.stdout.splitlines() if l.startswith("SCORE=")), 0.0)
        if (wd / ".grade.log").exists():
            shutil.copy(wd / ".grade.log", out_dir / f"{name}.grade.log")
        m.pop("answer")
        row = {"repo": repo, "task": task, "arm": arm, "repeat": repeat, "score": score, "timed_out": timed_out,
               "wall_seconds": round(wall, 1), "diff_lines": diff.count("\n"), "versions": vers,
               "started_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)), **m}
        (out_dir / f"{name}.json").write_text(json.dumps(row, indent=2))
        print(f"[r{repeat}] {name}: score={score} cost=${m['cost_usd']} in={m['total_input_tokens']} "
              f"out={m['output_tokens']} turns={m['num_turns']} {wall:.0f}s", flush=True)
        reset(wd)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, required=True)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--repos", default=",".join(repo_ids()))
    ap.add_argument("--tasks", default="")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--prepare-only", action="store_true")
    a = ap.parse_args()
    arms, repos = a.arms.split(","), a.repos.split(",")
    if a.prepare_only:
        with ThreadPoolExecutor(a.parallel) as ex:
            for f in [ex.submit(prepare, r, arm) for r in repos for arm in arms]:
                f.result()
        return
    jobs = [(r, t.name, arm) for r in repos for t in sorted((ROOT / "tasks" / r).iterdir())
            if t.is_dir() and (not a.tasks or t.name in a.tasks.split(",")) for arm in arms]
    random.Random(a.repeat).shuffle(jobs)  # order differs per repeat but is reproducible
    out = ROOT / "results" / "raw" / f"r{a.repeat}"
    out.mkdir(parents=True, exist_ok=True)
    vers = versions()
    with ThreadPoolExecutor(a.parallel) as ex:
        futs = [ex.submit(run_one, r, t, arm, a.repeat, out, vers) for r, t, arm in jobs]
        for f in futs:
            try:
                f.result()
            except Exception as e:  # keep the matrix going; the missing result is re-run next time
                print("ERROR", e, flush=True)


if __name__ == "__main__":
    main()
