"""Recompute the metric fields of saved results from their transcripts (no re-run, no re-grade).

Usage: uv run --no-project python -m bench.remeasure [results/raw]
Run after changing bench/metrics.py; the stream.jsonl transcripts are the source of truth.
"""
import json
import sys
from pathlib import Path

from bench.metrics import parse_stream

if __name__ == "__main__":
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "results" / "raw"
    changed = 0
    for res in sorted(raw.glob("*/*.json")):
        stream = res.with_name(res.name.replace(".json", ".stream.jsonl"))
        if not stream.exists():
            continue
        row = json.loads(res.read_text())
        m = parse_stream(stream)
        m.pop("answer")
        new = {**row, **m}
        if new != row:
            res.write_text(json.dumps(new, indent=2))
            changed += 1
    print(f"remeasured {changed} result(s)")
