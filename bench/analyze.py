"""Aggregate results/raw/**/*.json into results/summary.csv and results/summary.md."""
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
METRICS = ["cost_usd", "total_input_tokens", "output_tokens", "duration_ms", "num_turns"]


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((r["repo"], r["task"], r["arm"]), []).append(r)
    out = []
    for (repo, task, arm), rs in sorted(groups.items()):
        s = {"repo": repo, "task": task, "arm": arm, "runs": len(rs)}
        for m in METRICS:
            vals = [r[m] for r in rs if r.get(m) is not None]
            s[f"median_{m}"] = statistics.median(vals) if vals else None
            s[f"min_{m}"] = min(vals) if vals else None
            s[f"max_{m}"] = max(vals) if vals else None
        scores = [r["score"] for r in rs if r.get("score") is not None]
        s["mean_score"] = sum(scores) / len(scores) if scores else None
        out.append(s)
    base = {(s["repo"], s["task"]): s["median_cost_usd"] for s in out if s["arm"] == "baseline"}
    for s in out:
        b = base.get((s["repo"], s["task"]))
        c = s["median_cost_usd"]
        s["cost_vs_baseline_pct"] = round((c - b) / b * 100, 1) if b and c is not None else None
    return out


def load_rows(raw_dir: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(raw_dir.glob("*/*.json"))]


def to_markdown(summary: list[dict]) -> str:
    head = "| repo | task | arm | runs | median $ | vs baseline | median input tok | median output tok | median turns | score |\n"
    head += "|---|---|---|---|---|---|---|---|---|---|\n"
    lines = []
    for s in summary:
        pct = "" if s["cost_vs_baseline_pct"] is None else f"{s['cost_vs_baseline_pct']:+.1f}%"
        cost = "" if s["median_cost_usd"] is None else f"{s['median_cost_usd']:.3f}"
        score = "" if s["mean_score"] is None else f"{s['mean_score']:.2f}"
        lines.append(f"| {s['repo']} | {s['task']} | {s['arm']} | {s['runs']} | {cost} | {pct} | "
                     f"{s['median_total_input_tokens']} | {s['median_output_tokens']} | {s['median_num_turns']} | {score} |")
    return head + "\n".join(lines) + "\n"


def main() -> None:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "raw"
    summary = summarize(load_rows(raw))
    out = ROOT / "results"
    with open(out / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()) if summary else ["repo"])
        w.writeheader()
        w.writerows(summary)
    (out / "summary.md").write_text(to_markdown(summary))
    print(to_markdown(summary))


if __name__ == "__main__":
    main()
