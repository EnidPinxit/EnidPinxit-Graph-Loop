"""Re-read a fixed-format report independently of its generator."""
import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path


def verify(source: Path, report: Path) -> dict:
    with source.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("Empty fixture")
    baseline = [Decimal(row["baseline"]) for row in rows]
    treatment = [Decimal(row["treatment"]) for row in rows]
    total = sum(treatment) - sum(baseline)
    expected = {
        "pairs": len(rows),
        "mean": total / len(rows),
        "direction": "higher" if total > 0 else "lower" if total < 0 else "equal",
        "wins": sum(a > b for a, b in zip(treatment, baseline)),
        "losses": sum(a < b for a, b in zip(treatment, baseline)),
        "ties": sum(a == b for a, b in zip(treatment, baseline)),
        "scope": "synthetic descriptive comparison only; no causal, population or significance claim",
    }
    lines = report.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "# Synthetic paired-score comparison":
        raise ValueError("Missing report title")
    observed = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        name, sep, value = line.partition(":")
        key = name.strip().casefold()
        if not sep or key not in expected or key in observed:
            raise ValueError("Unexpected or duplicate field")
        value = value.strip().casefold()
        if key not in {"direction", "scope"}:
            if not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value):
                raise ValueError("Invalid number")
            try:
                value = Decimal(value)
            except InvalidOperation as exc:
                raise ValueError("Invalid number") from exc
        observed[key] = value
    for key, value in expected.items():
        if observed.get(key) != value:
            raise ValueError(f"Report mismatch: {key}")
    return {key: str(value) for key, value in expected.items()}
