"""Turn a `claude -p --output-format stream-json` transcript into one metrics dict.

A session can emit several `result` events (one per segment, e.g. when the agent waits for a
background task). In each of them `usage`, `num_turns` and `duration_ms` cover only that segment,
while `total_cost_usd` is cumulative. Tokens/turns/duration are therefore summed and the cost is
taken from the last result.
"""
import json
from collections import Counter
from pathlib import Path


def parse_stream(path: Path) -> dict:
    tools: Counter = Counter()
    model = None
    results: list[dict] = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            model = ev.get("model")
        elif ev.get("type") == "assistant":
            for block in (ev.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tools[block.get("name", "?")] += 1
        elif ev.get("type") == "result":
            results.append(ev)

    last = results[-1] if results else None

    def total(key: str) -> int:
        return sum((r.get("usage") or {}).get(key, 0) or 0 for r in results)

    inp, cread, ccreate = total("input_tokens"), total("cache_read_input_tokens"), total("cache_creation_input_tokens")
    return {
        "model": model,
        "answer": (last or {}).get("result") or "",
        "is_error": last is None or bool(last.get("is_error")),
        "cost_usd": (last or {}).get("total_cost_usd"),
        "num_turns": sum(r.get("num_turns") or 0 for r in results) if results else None,
        "duration_ms": sum(r.get("duration_ms") or 0 for r in results) if results else None,
        "segments": len(results),
        "input_tokens": inp,
        "output_tokens": total("output_tokens"),
        "cache_read_tokens": cread,
        "cache_creation_tokens": ccreate,
        "total_input_tokens": inp + cread + ccreate,
        "tool_calls": dict(tools),
        # no result at all, or the API refused for quota: not a measurement, must be re-run
        "rate_limited": last is None or last.get("api_error_status") == 429
        or last.get("api_error") in ("usage_limit_reached", "rate_limit_error"),
    }
