#!/usr/bin/env python3
"""Run one local research batch on synthetic paired scores, using the public CLI."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

from verify_report import verify


REPOSITORY = Path(__file__).resolve().parents[1]
CONTROLLER = REPOSITORY / "skills/graph-loop/scripts/loop_state.py"
FIXTURE = Path(__file__).with_name("paired_scores.csv")


def write_json(path: Path, value: dict | list) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=False)
    state_path = workspace / "state.json"
    commands = []

    def command(*parts: str) -> dict:
        argv = [sys.executable, "-B", str(CONTROLLER), *parts]
        result = subprocess.run(argv, capture_output=True, text=True)
        commands.append({"argv": argv, "exit_code": result.returncode,
                         "stdout": result.stdout, "stderr": result.stderr})
        write_json(workspace / "commands.json", {"commands": commands})
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Controller command failed")
        return json.loads(result.stdout)

    def action(kind: str, **fields) -> dict:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        payload = {"type": kind, "expected_revision": state["revision"], **fields}
        path = workspace / f"action-{len(commands):02d}-{kind}.json"
        write_json(path, payload)
        return command("apply", str(state_path), "--action", str(path))

    measures = ("pairs", "mean", "direction", "wins", "losses", "ties", "scope")
    contract = {
        "protocol": "graph-loop/2",
        "profile": json.loads((CONTROLLER.parents[1] / "assets/profiles/local.json").read_text()),
        "run_id": "synthetic-paired-comparison", "mode": "research",
        "objective": "Report paired differences, treatment minus baseline, in the supplied fixture.",
        "authorization_basis": "The operator invoked this local example.",
        "constraints": ["No population inference or external services."],
        "criteria": [{"id": "report", "statement": "All counts, mean, direction and limits match.",
                      "verification": "Re-read the file and recompute from the original columns."}],
        "claims": [{"id": key, "criterion_id": "report", "statement": f"Correct {key} for this fixture",
                    "requires": ["mean"] if key == "direction" else []} for key in measures],
        "limits": {"max_batches": 1, "max_attempts_per_batch": 1, "max_stalled_batches": 1},
    }
    write_json(workspace / "contract.json", contract)
    command("init", str(state_path), "--contract", str(workspace / "contract.json"), "--workspace", str(workspace))
    shutil.copyfile(FIXTURE, workspace / "scores.csv")
    action("register_artifact", ref="scores@1", path="scores.csv", depends_on=[])
    probes = [
        {"id": "size", "units": 1, "test": "Count observations",
         "predictions": {"improvement": "six", "no improvement": "six"}},
        {"id": "paired", "units": 2, "test": "Measure paired mean",
         "predictions": {"improvement": "positive", "no improvement": "nonpositive"}},
    ]
    write_json(workspace / "probes.json", probes)
    choice = command("recommend", str(state_path), "--probes", str(workspace / "probes.json"))
    if choice["id"] != "paired":
        raise ValueError("Example requires the paired comparison")
    action("start_batch", id="compare", question="Does treatment exceed baseline on average?",
           hypothesis="improvement", prediction="The paired mean is positive.",
           probes=probes, selected=choice["id"], why_now="Distinguish directional predictions.",
           input_refs=["scores@1"], possible_outcomes=[
               {"label": "positive", "observation": "Positive paired mean", "next_action": "Report improvement with limits."},
               {"label": "nonpositive", "observation": "Zero or negative paired mean", "next_action": "Report no improvement."},
               {"label": "unknown", "observation": "Unusable measurements", "next_action": "Stop."},
           ])

    with (workspace / "scores.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    differences = [float(row["treatment"]) - float(row["baseline"]) for row in rows]
    comparison = {"synthetic": True, "pairs": len(rows), "mean_difference": statistics.mean(differences),
                  "wins": sum(d > 0 for d in differences), "losses": sum(d < 0 for d in differences),
                  "ties": sum(d == 0 for d in differences), "paired_differences": differences}
    write_json(workspace / "comparison.json", comparison)
    direction = "higher" if comparison["mean_difference"] > 0 else "lower" if comparison["mean_difference"] < 0 else "equal"
    report = ("# Synthetic paired-score comparison\n\n"
              f"Pairs: {len(rows)}\nMean: {comparison['mean_difference']:.2f}\nDirection: {direction}\n"
              f"Wins: {comparison['wins']}\nLosses: {comparison['losses']}\nTies: {comparison['ties']}\n"
              "Scope: Synthetic descriptive comparison only; no causal, population or significance claim\n")
    report_path = workspace / "report.md"
    report_path.write_text(report, encoding="utf-8")
    action("register_artifact", ref="report@1", path="report.md", depends_on=["scores@1"])
    checked = verify(workspace / "scores.csv", report_path)
    write_json(workspace / "verification.json", {
        "checked": checked, "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
        "limits": "Local arithmetic and format checks, not independent scientific verification.",
    })
    for field in measures:
        action("record_evidence", id=field, artifact_ref="report@1", criterion_id="report", claim_id=field,
               method_id="recompute", source_ref="scores@1", locator=f"All fixture rows; report field {field}",
               result="pass", method="Compare parsed report with decimal recomputation and fixed scope.",
               summary=f"{field}: {checked[field]}", receipt_path="verification.json")
    positive = comparison["mean_difference"] > 0
    final = action("assess", outcome="complete", artifact_ref="report@1", evidence_refs=list(measures),
                   comparison={"observed": "positive" if positive else "nonpositive",
                               "difference": "As predicted" if positive else "Contradicts improvement",
                               "implications": "Report only the measured direction.",
                               "next_test": "Replicate on fresh data before generalizing."},
                   observations=f"The synthetic paired mean difference is {comparison['mean_difference']:.2f}.",
                   interpretation="The descriptive report is supported by the fixture; no population inference was tested.",
                   recommendation="Use fresh representative data before making a real-world treatment claim.",
                   limits="Six synthetic pairs, local self-check, no causal or inferential conclusion.",
                   change_summary="The report follows the observed direction even when it differs from the prediction.",
                   progress={"kind": "criterion_met", "detail": "The bounded descriptive report passed its arithmetic check."})
    print(json.dumps({"status": final["status"], "pairs": len(rows), "mean_difference": comparison["mean_difference"],
                      "next_action_kind": final["next_action_kind"], "report": str(workspace / "report.md")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
