#!/usr/bin/env python3
"""Validate an EAG run trace and optionally cross-check its source graph."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from validate_graph import validate_graph


RUN_STATUSES = {
    "pending",
    "running",
    "completed",
    "failed",
    "blocked",
    "cancelled",
    "partial",
}
EVIDENCE_RESULTS = {"pass", "fail", "inconclusive", "not_applicable"}


def _nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _valid_timestamp(value: Any) -> bool:
    if not _nonempty_string(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def validate_trace(
    trace: Any, graph: dict[str, Any] | None = None
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(trace, dict):
        return ["Trace root must be a JSON object."], warnings

    if trace.get("schema_version") != "eag-trace-0.1":
        errors.append("schema_version must be 'eag-trace-0.1'.")
    for field in ("run_id", "graph_id", "graph_hash"):
        if not _nonempty_string(trace.get(field)):
            errors.append(f"{field} must be a non-empty string.")
    if trace.get("status") not in RUN_STATUSES:
        errors.append(f"status must be one of {sorted(RUN_STATUSES)}.")

    graph_nodes: dict[str, dict[str, Any]] = {}
    criterion_ids: set[str] = set()
    if graph is not None:
        graph_errors, _ = validate_graph(graph, execution_ready=bool(trace.get("events")))
        if graph_errors:
            return [f"Source graph: {error}" for error in graph_errors], warnings
        graph_nodes = {
            node["id"]: node
            for node in graph.get("nodes", [])
            if isinstance(node, dict) and _nonempty_string(node.get("id"))
        }
        criterion_ids = {
            item["id"]
            for item in graph.get("task_contract", {}).get("success_criteria", [])
            if isinstance(item, dict) and _nonempty_string(item.get("id"))
        }
        if trace.get("graph_id") != graph.get("graph_id"):
            errors.append("trace.graph_id does not match the supplied graph.")
        if trace.get("graph_hash") != _canonical_hash(graph):
            errors.append("trace.graph_hash does not match the supplied graph.")

    events = trace.get("events")
    event_ids: set[str] = set()
    if not isinstance(events, list):
        errors.append("events must be a list.")
        events = []
    for index, event in enumerate(events):
        location = f"events[{index}]"
        if not isinstance(event, dict):
            errors.append(f"{location} must be an object.")
            continue
        for field in ("event_id", "node_id", "event_type"):
            if not _nonempty_string(event.get(field)):
                errors.append(f"{location}.{field} must be a non-empty string.")
        event_id = event.get("event_id")
        if event_id in event_ids:
            errors.append(f"Duplicate event_id: {event_id}")
        elif _nonempty_string(event_id):
            event_ids.add(event_id)
        if not _valid_timestamp(event.get("timestamp")):
            errors.append(f"{location}.timestamp must be ISO-8601.")
        if graph_nodes and event.get("node_id") not in graph_nodes:
            errors.append(f"{location}.node_id is not present in the supplied graph.")

    artifacts = trace.get("artifacts")
    artifact_refs: set[str] = set()
    if not isinstance(artifacts, list):
        errors.append("artifacts must be a list.")
        artifacts = []
    for index, artifact in enumerate(artifacts):
        location = f"artifacts[{index}]"
        if not isinstance(artifact, dict):
            errors.append(f"{location} must be an object.")
            continue
        artifact_id = artifact.get("artifact_id")
        version = artifact.get("version")
        if not _nonempty_string(artifact_id):
            errors.append(f"{location}.artifact_id must be a non-empty string.")
        if not isinstance(version, int) or isinstance(version, bool) or version <= 0:
            errors.append(f"{location}.version must be a positive integer.")
        if _nonempty_string(artifact_id) and isinstance(version, int):
            reference = f"{artifact_id}@{version}"
            if reference in artifact_refs:
                errors.append(f"Duplicate artifact reference: {reference}")
            artifact_refs.add(reference)
        for field in ("producer_node", "content_hash"):
            if not _nonempty_string(artifact.get(field)):
                errors.append(f"{location}.{field} must be a non-empty string.")
        if graph_nodes and artifact.get("producer_node") not in graph_nodes:
            errors.append(f"{location}.producer_node is not present in the supplied graph.")

    evidence_items = trace.get("evidence")
    evidence_ids: set[str] = set()
    evidence_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(evidence_items, list):
        errors.append("evidence must be a list.")
        evidence_items = []
    for index, item in enumerate(evidence_items):
        location = f"evidence[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{location} must be an object.")
            continue
        evidence_id = item.get("evidence_id")
        for field in (
            "evidence_id",
            "criterion_id",
            "verifier_node",
            "artifact_ref",
            "summary",
        ):
            if not _nonempty_string(item.get(field)):
                errors.append(f"{location}.{field} must be a non-empty string.")
        if evidence_id in evidence_ids:
            errors.append(f"Duplicate evidence_id: {evidence_id}")
        elif _nonempty_string(evidence_id):
            evidence_ids.add(evidence_id)
            evidence_by_id[evidence_id] = item
        if item.get("result") not in EVIDENCE_RESULTS:
            errors.append(
                f"{location}.result must be one of {sorted(EVIDENCE_RESULTS)}."
            )
        if item.get("artifact_ref") not in artifact_refs:
            errors.append(f"{location}.artifact_ref does not exist.")
        if criterion_ids and item.get("criterion_id") not in criterion_ids:
            errors.append(f"{location}.criterion_id does not exist in the graph.")
        if graph_nodes:
            verifier = graph_nodes.get(item.get("verifier_node"))
            if verifier is None:
                errors.append(f"{location}.verifier_node does not exist in the graph.")
            elif verifier.get("type") != "verifier":
                errors.append(f"{location}.verifier_node is not a verifier node.")

    decisions = trace.get("decisions")
    for item in evidence_by_id.values():
        replacement_id = item.get("superseded_by")
        if replacement_id is not None:
            replacement = evidence_by_id.get(replacement_id)
            if (replacement is None or replacement is item or replacement.get("superseded_by") is not None
                    or replacement.get("artifact_ref") != item.get("artifact_ref")
                    or replacement.get("criterion_id") != item.get("criterion_id")
                    or not _nonempty_string(item.get("supersession_reason"))):
                errors.append(f"Invalid evidence supersession: {item.get('evidence_id')}")
    decision_ids: set[str] = set()
    accepted: list[dict[str, Any]] = []
    if not isinstance(decisions, list):
        errors.append("decisions must be a list.")
        decisions = []
    for index, decision in enumerate(decisions):
        location = f"decisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{location} must be an object.")
            continue
        decision_id = decision.get("decision_id")
        for field in ("decision_id", "gate_node", "artifact_ref", "outcome", "rule"):
            if not _nonempty_string(decision.get(field)):
                errors.append(f"{location}.{field} must be a non-empty string.")
        if decision_id in decision_ids:
            errors.append(f"Duplicate decision_id: {decision_id}")
        elif _nonempty_string(decision_id):
            decision_ids.add(decision_id)
        if decision.get("artifact_ref") not in artifact_refs:
            errors.append(f"{location}.artifact_ref does not exist.")
        refs = decision.get("evidence_refs")
        if not isinstance(refs, list):
            errors.append(f"{location}.evidence_refs must be a list.")
            refs = []
        for reference in refs:
            if reference not in evidence_ids:
                errors.append(f"{location} references unknown evidence: {reference}")
            elif evidence_by_id[reference].get("artifact_ref") != decision.get("artifact_ref"):
                errors.append(f"{location} cites evidence for a different artifact version: {reference}")
        if graph_nodes:
            gate = graph_nodes.get(decision.get("gate_node"))
            if gate is None:
                errors.append(f"{location}.gate_node does not exist in the graph.")
            elif gate.get("type") != "gate":
                errors.append(f"{location}.gate_node is not a gate node.")
            elif decision.get("outcome") not in {r.get("outcome") for r in gate.get("decision_rules", [])}:
                errors.append(f"{location}.outcome has no declared gate rule.")
        if decision.get("outcome") == "accept":
            accepted.append(decision)
            covered = {
                evidence_by_id[ref]["criterion_id"] for ref in refs
                if ref in evidence_by_id and evidence_by_id[ref].get("result") == "pass"
                and evidence_by_id[ref].get("artifact_ref") == decision.get("artifact_ref")
            }
            if criterion_ids - covered:
                errors.append(f"{location}: acceptance lacks passing evidence for {sorted(criterion_ids - covered)}")
            if any(evidence_by_id[ref].get("result") != "pass" for ref in refs if ref in evidence_by_id):
                errors.append(f"{location}: acceptance contains unresolved contrary/inconclusive evidence")

    if trace.get("status") == "completed":
        if not events:
            errors.append("A completed trace must contain execution events.")
        if not accepted:
            errors.append("A completed trace must contain an accept decision.")
        if not decisions or not isinstance(decisions[-1], dict) or decisions[-1].get("outcome") != "accept":
            errors.append("A completed trace must end with an accept decision.")
        elif any(item.get("artifact_ref") == decisions[-1].get("artifact_ref")
                 and item.get("result") in {"fail", "inconclusive"} and item.get("superseded_by") is None
                 for item in evidence_by_id.values()):
            errors.append("Final acceptance has unresolved contrary/inconclusive evidence, including uncited findings.")
        elif criterion_ids:
            covered: set[str] = set()
            for decision in accepted:
                for reference in decision.get("evidence_refs", []):
                    item = evidence_by_id.get(reference)
                    if item and item.get("result") == "pass":
                        covered.add(item.get("criterion_id"))
            missing = sorted(criterion_ids - covered)
            if missing:
                errors.append(
                    "Accepted completion lacks passing evidence for criteria: "
                    + ", ".join(missing)
                )

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="Path to run trace JSON")
    parser.add_argument("--graph", type=Path, help="Optional source graph IR")
    parser.add_argument("--json", action="store_true", help="Emit report as JSON")
    args = parser.parse_args()

    try:
        trace = _load(args.trace)
        graph = _load(args.graph) if args.graph else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_trace(trace, graph)
    if args.json:
        print(
            json.dumps(
                {"valid": not errors, "errors": errors, "warnings": warnings},
                indent=2,
                sort_keys=True,
            )
        )
    else:
        for warning in warnings:
            print(f"WARNING: {warning}")
        for error in errors:
            print(f"ERROR: {error}")
        print(
            f"Trace validation {'passed' if not errors else 'failed'}: "
            f"{len(errors)} error(s), {len(warnings)} warning(s)."
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
