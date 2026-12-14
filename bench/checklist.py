"""Score an investigation answer: fraction of required symbols it names (case-insensitive)."""
import sys
from pathlib import Path


def score_answer(symbols: list[str], answer: str) -> float:
    if not symbols:
        return 0.0
    text = answer.lower()
    return sum(1 for s in symbols if s.lower() in text) / len(symbols)


def load_symbols(path: Path) -> list[str]:
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]


if __name__ == "__main__":
    checklist, answer = Path(sys.argv[1]), Path(sys.argv[2])
    text = answer.read_text() if answer.exists() else ""
    print(f"SCORE={score_answer(load_symbols(checklist), text):.3f}")
