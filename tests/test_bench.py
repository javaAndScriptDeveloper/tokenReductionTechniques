import json
from pathlib import Path

from bench.checklist import score_answer
from bench.metrics import parse_stream
from bench.analyze import summarize


def test_checklist_scores_fraction_of_symbols_case_insensitive():
    assert score_answer(["FooService", "barMethod"], "calls fooservice then x") == 0.5
    assert score_answer(["A", "B"], "a b") == 1.0
    assert score_answer([], "anything") == 0.0


def test_parse_stream_extracts_usage_cost_and_tool_counts(tmp_path: Path):
    events = [
        {"type": "system", "subtype": "init", "model": "claude-sonnet-5-5"},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read"},
            {"type": "tool_use", "name": "mcp__serena__find_symbol"},
        ]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read"}, {"type": "text", "text": "hi"}]}},
        {"type": "result", "result": "final answer", "total_cost_usd": 0.5, "num_turns": 3,
         "duration_ms": 1000, "is_error": False,
         "usage": {"input_tokens": 10, "output_tokens": 20,
                   "cache_read_input_tokens": 300, "cache_creation_input_tokens": 40}},
    ]
    stream = tmp_path / "s.jsonl"
    stream.write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
    m = parse_stream(stream)
    assert m["answer"] == "final answer"
    assert m["cost_usd"] == 0.5
    assert m["input_tokens"] == 10 and m["output_tokens"] == 20
    assert m["cache_read_tokens"] == 300 and m["cache_creation_tokens"] == 40
    assert m["total_input_tokens"] == 350
    assert m["tool_calls"] == {"Read": 2, "mcp__serena__find_symbol": 1}
    assert m["model"] == "claude-sonnet-5-5"
    assert m["num_turns"] == 3 and m["is_error"] is False


def test_parse_stream_without_result_marks_error(tmp_path: Path):
    stream = tmp_path / "s.jsonl"
    stream.write_text(json.dumps({"type": "system"}) + "\n")
    m = parse_stream(stream)
    assert m["is_error"] is True and m["cost_usd"] is None


def test_summarize_groups_by_repo_task_arm_with_median():
    rows = [
        {"repo": "r", "task": "t", "arm": "a", "cost_usd": 1.0, "total_input_tokens": 100, "output_tokens": 10, "score": 1.0, "duration_ms": 10, "num_turns": 1},
        {"repo": "r", "task": "t", "arm": "a", "cost_usd": 3.0, "total_input_tokens": 300, "output_tokens": 30, "score": 0.0, "duration_ms": 30, "num_turns": 3},
        {"repo": "r", "task": "t", "arm": "a", "cost_usd": 2.0, "total_input_tokens": 200, "output_tokens": 20, "score": 1.0, "duration_ms": 20, "num_turns": 2},
        {"repo": "r", "task": "t", "arm": "baseline", "cost_usd": 4.0, "total_input_tokens": 400, "output_tokens": 40, "score": 1.0, "duration_ms": 40, "num_turns": 4},
    ]
    s = {(x["repo"], x["task"], x["arm"]): x for x in summarize(rows)}
    a = s[("r", "t", "a")]
    assert a["runs"] == 3
    assert a["median_cost_usd"] == 2.0
    assert a["median_total_input_tokens"] == 200
    assert a["mean_score"] == 2 / 3
    assert a["cost_vs_baseline_pct"] == -50.0
    assert s[("r", "t", "baseline")]["cost_vs_baseline_pct"] == 0.0


def test_parse_stream_flags_usage_limit(tmp_path: Path):
    stream = tmp_path / "s.jsonl"
    stream.write_text(json.dumps({"type": "result", "is_error": True, "api_error_status": 429,
                                  "api_error": "usage_limit_reached", "result": "limit"}) + "\n")
    assert parse_stream(stream)["rate_limited"] is True


def test_parse_stream_normal_run_not_rate_limited(tmp_path: Path):
    stream = tmp_path / "s.jsonl"
    stream.write_text(json.dumps({"type": "result", "is_error": False, "result": "ok"}) + "\n")
    assert parse_stream(stream)["rate_limited"] is False


def test_parse_stream_empty_stream_counts_as_rate_limited(tmp_path: Path):
    # a run killed before any output (e.g. quota) must not be stored as a real 0-score result
    stream = tmp_path / "s.jsonl"
    stream.write_text("")
    assert parse_stream(stream)["rate_limited"] is True


def test_parse_stream_sums_segments_when_session_has_several_results(tmp_path: Path):
    # A background task (e.g. a long test run) makes Claude Code emit one result per segment:
    # usage/num_turns/duration are per segment, total_cost_usd is cumulative.
    def res(turns, cost, cread, out, text):
        return {"type": "result", "is_error": False, "num_turns": turns, "total_cost_usd": cost,
                "duration_ms": 100, "result": text,
                "usage": {"input_tokens": 1, "output_tokens": out, "cache_read_input_tokens": cread,
                          "cache_creation_input_tokens": 10}}
    stream = tmp_path / "s.jsonl"
    stream.write_text("\n".join(json.dumps(e) for e in [res(17, 0.24, 1000, 50, "waiting"),
                                                         res(2, 0.27, 300, 9, "final")]))
    m = parse_stream(stream)
    assert m["answer"] == "final"
    assert m["cost_usd"] == 0.27
    assert m["num_turns"] == 19
    assert m["output_tokens"] == 59
    assert m["cache_read_tokens"] == 1300
    assert m["total_input_tokens"] == 1300 + 20 + 2
    assert m["duration_ms"] == 200
    assert m["segments"] == 2
