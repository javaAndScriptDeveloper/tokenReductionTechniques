"""Turn a `claude -p --output-format stream-json` transcript into one metrics dict."""
import json
from collections import Counter
from pathlib import Path


def parse_stream(path: Path) -> dict:
    tools: Counter = Counter()
    model = None
    result = None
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
            result = ev
    usage = (result or {}).get("usage") or {}
    inp = usage.get("input_tokens", 0)
    cread = usage.get("cache_read_input_tokens", 0)
    ccreate = usage.get("cache_creation_input_tokens", 0)
    return {
        "model": model,
        "answer": (result or {}).get("result") or "",
        "is_error": result is None or bool(result.get("is_error")),
        "cost_usd": (result or {}).get("total_cost_usd"),
        "num_turns": (result or {}).get("num_turns"),
        "duration_ms": (result or {}).get("duration_ms"),
        "input_tokens": inp,
        "output_tokens": usage.get("output_tokens", 0),
        "cache_read_tokens": cread,
        "cache_creation_tokens": ccreate,
        "total_input_tokens": inp + cread + ccreate,
        "tool_calls": dict(tools),
        # no result at all, or the API refused for quota: not a measurement, must be re-run
        "rate_limited": result is None or result.get("api_error_status") == 429
        or result.get("api_error") in ("usage_limit_reached", "rate_limit_error"),
    }
