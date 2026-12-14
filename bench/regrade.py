"""Re-grade saved runs from their .diff, e.g. after fixing a grader.

Usage: uv run --no-project python -m bench.regrade results/raw/r1/node-nest__t1-user-sessions__*.json
Copies the arm working copy to a scratch dir, resets it to the arm-setup commit, applies the run's
diff, runs the task's grade.sh and rewrites score in the result JSON (marking it regraded).
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from bench.run import ROOT, WS, arm_env, config_dir


def regrade(result: Path) -> float:
    row = json.loads(result.read_text())
    repo, task, arm = row["repo"], row["task"], row["arm"]
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp) / "wd"
        subprocess.run(["cp", "-a", str(WS / repo / "arms" / arm), str(wd)], check=True)
        subprocess.run(["git", "reset", "-q", "--hard", "HEAD"], cwd=wd, check=True)
        subprocess.run(["git", "clean", "-q", "-fd"], cwd=wd, check=True)
        diff = result.with_suffix(".diff")
        if diff.read_text().strip():
            subprocess.run(["git", "apply", "--whitespace=nowarn", str(diff)], cwd=wd, check=True)
        answer = result.with_name(result.name.replace(".json", ".answer.md"))
        g = subprocess.run(["bash", str(ROOT / "tasks" / repo / task / "grade.sh"), str(wd), str(answer)],
                           env=arm_env(repo, arm, config_dir(arm)), text=True, capture_output=True)
        score = next((float(l.split("=", 1)[1]) for l in g.stdout.splitlines() if l.startswith("SCORE=")), 0.0)
        if (wd / ".grade.log").exists():
            shutil.copy(wd / ".grade.log", result.with_name(result.name.replace(".json", ".grade.log")))
    row.update(score=score, regraded=True)
    result.write_text(json.dumps(row, indent=2))
    return score


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, regrade(Path(p).resolve()), flush=True)
