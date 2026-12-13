#!/usr/bin/env python3
"""Validate Executable Assurance Graph JSON without third-party dependencies."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


NODE_TYPES = {
    "input",
    "compiler",
    "planner",
    "executor",
    "transformer",
    "router",
    "verifier",
    "evidence_join",
    "gate",
    "feedback",
    "output",
    "escalation",
    "ledger",
    "custom",
}
EDGE_KINDS = {"control", "data", "evidence", "feedback", "escalation", "event"}
STATE_ACCESS = {
    "none",
    "run-read",
    "run-write",
    "persistent-read",
    "persistent-write",
}
JOIN_STRATEGIES = {"all", "any", "quorum"}
SEMANTIC_ORIGINS = {"explicit", "derived", "default"}
SEMANTIC_STATUSES = {"confirmed", "provisional"}


def validate_semantic(item: dict[str, Any], location: str, version: str) -> list[str]:
    errors = []
    statuses = SEMANTIC_STATUSES | ({"assumed"} if version == "eag-0.2" else set())
    if item.get("status") not in statuses:
        errors.append(f"{location}.status must be one of {sorted(statuses)}.")
    if item.get("status") == "assumed" and version == "eag-0.2":
        assumption = item.get("assumption", {})
        if not isinstance(assumption, dict):
            return errors + [f"{location}.assumption must be an object."]
        if item.get("origin") not in {"derived", "default"}:
            errors.append(f"{location}: assumed semantics must retain derived/default origin.")
        if assumption.get("scope") != "implementation":
            errors.append(f"{location}: only implementation assumptions may execute without confirmation.")
        for field in ("rationale", "authorization_basis"):
            if not _nonempty_string(assumption.get(field)):
                errors.append(f"{location}.assumption.{field} is required.")
    return errors


def _nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _duplicates(values: list[str]) -> set[str]:
    seen: set[str] = set()
    repeated: set[str] = set()
    for value in values:
        if value in seen:
            repeated.add(value)
        seen.add(value)
    return repeated


def _find_primary_cycle(node_ids: set[str], edges: list[dict[str, Any]]) -> list[str]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in node_ids}
    for edge in edges:
        if edge.get("kind") in {"feedback", "event"}:
            continue
        source = edge.get("source")
        target = edge.get("target")
        if source in node_ids and target in node_ids:
            adjacency[source].append(target)
            indegree[target] += 1

    queue = deque(sorted(node_id for node_id, degree in indegree.items() if degree == 0))
    visited: list[str] = []
    while queue:
        node_id = queue.popleft()
        visited.append(node_id)
        for target in sorted(adjacency[node_id]):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    if len(visited) == len(node_ids):
        return []
    return sorted(node_id for node_id, degree in indegree.items() if degree > 0)


def semantic_blockers(graph: dict[str, Any]) -> list[str]:
    """Return stable locations for provisional decision semantics."""
    blockers: list[str] = []
    criteria = graph.get("task_contract", {}).get("success_criteria", [])
    if isinstance(criteria, list):
        for index, criterion in enumerate(criteria):
            if isinstance(criterion, dict) and criterion.get("status") == "provisional":
                blockers.append(
                    f"task_contract.success_criteria:{criterion.get('id', index)}"
                )
    nodes = graph.get("nodes", [])
    if isinstance(nodes, list):
        for node_index, node in enumerate(nodes):
            if not isinstance(node, dict) or node.get("type") != "gate":
                continue
            rules = node.get("decision_rules", [])
            if not isinstance(rules, list):
                continue
            for rule_index, rule in enumerate(rules):
                if isinstance(rule, dict) and rule.get("status") == "provisional":
                    blockers.append(
                        f"nodes:{node.get('id', node_index)}.decision_rules:"
                        f"{rule.get('id', rule_index)}"
                    )
    return blockers


def validate_graph(
    graph: Any, *, execution_ready: bool = False
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(graph, dict):
        return ["Graph root must be a JSON object."], warnings

    version = graph.get("schema_version")
    if version not in {"eag-0.1", "eag-0.2"}:
        errors.append("schema_version must be 'eag-0.1' or 'eag-0.2'.")
    for field in ("graph_id", "title"):
        if not _nonempty_string(graph.get(field)):
            errors.append(f"{field} must be a non-empty string.")

    task = graph.get("task_contract")
    criterion_ids: list[str] = []
    if not isinstance(task, dict):
        errors.append("task_contract must be an object.")
    else:
        if not _nonempty_string(task.get("objective")):
            errors.append("task_contract.objective must be a non-empty string.")
        criteria = task.get("success_criteria")
        if not isinstance(criteria, list) or not criteria:
            errors.append("task_contract.success_criteria must be a non-empty list.")
        else:
            for index, criterion in enumerate(criteria):
                location = f"task_contract.success_criteria[{index}]"
                if not isinstance(criterion, dict):
                    errors.append(f"{location} must be an object.")
                    continue
                criterion_id = criterion.get("id")
                if not _nonempty_string(criterion_id):
                    errors.append(f"{location}.id must be a non-empty string.")
                else:
                    criterion_ids.append(criterion_id)
                for field in ("statement", "verification"):
                    if not _nonempty_string(criterion.get(field)):
                        errors.append(f"{location}.{field} must be a non-empty string.")
                if criterion.get("origin") not in SEMANTIC_ORIGINS:
                    errors.append(
                        f"{location}.origin must be one of {sorted(SEMANTIC_ORIGINS)}."
                    )
                errors.extend(validate_semantic(criterion, location, version))
            for duplicate in sorted(_duplicates(criterion_ids)):
                errors.append(f"Duplicate success criterion id: {duplicate}")
        if not isinstance(task.get("constraints"), list):
            errors.append("task_contract.constraints must be a list.")
        budget = task.get("budget")
        if not isinstance(budget, dict):
            errors.append("task_contract.budget must be an object.")
        elif not _positive_int(budget.get("max_iterations")):
            errors.append("task_contract.budget.max_iterations must be a positive integer.")

    nodes = graph.get("nodes")
    node_ids: list[str] = []
    node_by_id: dict[str, dict[str, Any]] = {}
    gate_outcomes: dict[str, set[str]] = {}
    if not isinstance(nodes, list) or not nodes:
        errors.append("nodes must be a non-empty list.")
        nodes = []
    for index, node in enumerate(nodes):
        location = f"nodes[{index}]"
        if not isinstance(node, dict):
            errors.append(f"{location} must be an object.")
            continue
        node_id = node.get("id")
        if not _nonempty_string(node_id):
            errors.append(f"{location}.id must be a non-empty string.")
            continue
        node_ids.append(node_id)
        node_by_id[node_id] = node
        if not _nonempty_string(node.get("label")):
            errors.append(f"{location}.label must be a non-empty string.")
        node_type = node.get("type")
        if node_type not in NODE_TYPES:
            errors.append(f"{location}.type must be one of {sorted(NODE_TYPES)}.")
        if node_type == "custom" and not _nonempty_string(node.get("custom_type")):
            errors.append(f"{location}.custom_type is required for custom nodes.")

        contract = node.get("contract")
        if not isinstance(contract, dict):
            errors.append(f"{location}.contract must be an object.")
            continue
        for field in ("inputs", "outputs", "tools", "success_criteria"):
            if not isinstance(contract.get(field), list):
                errors.append(f"{location}.contract.{field} must be a list.")
        if contract.get("state_access") not in STATE_ACCESS:
            errors.append(
                f"{location}.contract.state_access must be one of {sorted(STATE_ACCESS)}."
            )
        budget = contract.get("budget")
        if not isinstance(budget, dict):
            errors.append(f"{location}.contract.budget must be an object.")
        else:
            if not _positive_int(budget.get("max_attempts")):
                errors.append(
                    f"{location}.contract.budget.max_attempts must be a positive integer."
                )
            if not _positive_int(budget.get("timeout_seconds")):
                errors.append(
                    f"{location}.contract.budget.timeout_seconds must be a positive integer."
                )

        if node_type == "verifier" and not _nonempty_string(
            node.get("verification_method")
        ):
            errors.append(f"{location}.verification_method is required for verifier nodes.")
        if node_type == "evidence_join":
            policy = node.get("join_policy")
            if not isinstance(policy, dict) or policy.get("strategy") not in JOIN_STRATEGIES:
                errors.append(
                    f"{location}.join_policy.strategy must be one of {sorted(JOIN_STRATEGIES)}."
                )
            elif policy.get("strategy") == "quorum" and not _positive_int(
                policy.get("quorum")
            ):
                errors.append(f"{location}.join_policy.quorum must be a positive integer.")
        if node_type == "gate":
            rules = node.get("decision_rules")
            if not isinstance(rules, list) or not rules:
                errors.append(f"{location}.decision_rules must be a non-empty list.")
            else:
                rule_ids: list[str] = []
                outcomes: set[str] = set()
                for rule_index, rule in enumerate(rules):
                    rule_location = f"{location}.decision_rules[{rule_index}]"
                    if not isinstance(rule, dict):
                        errors.append(f"{rule_location} must be an object.")
                        continue
                    rule_id = rule.get("id")
                    if not _nonempty_string(rule_id):
                        errors.append(f"{rule_location}.id must be a non-empty string.")
                    else:
                        rule_ids.append(rule_id)
                    for field in ("condition", "outcome"):
                        if not _nonempty_string(rule.get(field)):
                            errors.append(
                                f"{rule_location}.{field} must be a non-empty string."
                            )
                    if _nonempty_string(rule.get("outcome")):
                        outcomes.add(rule["outcome"])
                    if rule.get("origin") not in SEMANTIC_ORIGINS:
                        errors.append(
                            f"{rule_location}.origin must be one of "
                            f"{sorted(SEMANTIC_ORIGINS)}."
                        )
                    errors.extend(validate_semantic(rule, rule_location, version))
                for duplicate in sorted(_duplicates(rule_ids)):
                    errors.append(f"Duplicate decision rule id in '{node_id}': {duplicate}")
                gate_outcomes[node_id] = outcomes

    for duplicate in sorted(_duplicates(node_ids)):
        errors.append(f"Duplicate node id: {duplicate}")
    node_id_set = set(node_ids)

    entry_node = graph.get("entry_node")
    if entry_node not in node_id_set:
        errors.append("entry_node must reference an existing node.")
    terminal_nodes = graph.get("terminal_nodes")
    if not isinstance(terminal_nodes, list) or not terminal_nodes:
        errors.append("terminal_nodes must be a non-empty list.")
        terminal_nodes = []
    for terminal in terminal_nodes:
        if terminal not in node_id_set:
            errors.append(f"Unknown terminal node: {terminal}")
    terminal_set = set(terminal_nodes)

    edges = graph.get("edges")
    edge_ids: list[str] = []
    outgoing_execution: dict[str, list[dict[str, Any]]] = defaultdict(list)
    execution_targets: dict[str, list[str]] = defaultdict(list)
    if not isinstance(edges, list):
        errors.append("edges must be a list.")
        edges = []
    for index, edge in enumerate(edges):
        location = f"edges[{index}]"
        if not isinstance(edge, dict):
            errors.append(f"{location} must be an object.")
            continue
        edge_id = edge.get("id")
        if not _nonempty_string(edge_id):
            errors.append(f"{location}.id must be a non-empty string.")
        else:
            edge_ids.append(edge_id)
        source = edge.get("source")
        target = edge.get("target")
        if source not in node_id_set:
            errors.append(f"{location}.source references unknown node: {source}")
        if target not in node_id_set:
            errors.append(f"{location}.target references unknown node: {target}")
        kind = edge.get("kind")
        if kind not in EDGE_KINDS:
            errors.append(f"{location}.kind must be one of {sorted(EDGE_KINDS)}.")
        if not _nonempty_string(edge.get("condition")):
            errors.append(f"{location}.condition must be a non-empty string.")
        if not isinstance(edge.get("payload"), list):
            errors.append(f"{location}.payload must be a list.")
        if source in node_id_set and target in node_id_set:
            if kind != "event":
                execution_targets[source].append(target)
                outgoing_execution[source].append(edge)

        if kind == "feedback":
            loop = edge.get("loop")
            if not isinstance(loop, dict):
                errors.append(f"{location}.loop is required for feedback edges.")
            else:
                if not _positive_int(loop.get("max_iterations")):
                    errors.append(
                        f"{location}.loop.max_iterations must be a positive integer."
                    )
                exhaustion = loop.get("on_exhaustion")
                if exhaustion not in node_id_set:
                    errors.append(
                        f"{location}.loop.on_exhaustion must reference an existing node."
                    )
                elif exhaustion in {source, target}:
                    errors.append(
                        f"{location}.loop.on_exhaustion must leave the immediate feedback cycle."
                    )
                elif source in node_id_set:
                    execution_targets[source].append(exhaustion)

    for duplicate in sorted(_duplicates(edge_ids)):
        errors.append(f"Duplicate edge id: {duplicate}")

    for edge in edges:
        if not isinstance(edge, dict) or edge.get("kind") != "feedback":
            continue
        loop = edge.get("loop")
        if not isinstance(loop, dict):
            continue
        exhaustion = loop.get("on_exhaustion")
        if exhaustion not in node_id_set:
            continue
        visited = {exhaustion}
        queue = deque([exhaustion])
        while queue:
            current = queue.popleft()
            for target in execution_targets[current]:
                if target not in visited:
                    visited.add(target)
                    queue.append(target)
        if edge.get("source") in visited or edge.get("target") in visited:
            errors.append(f"Feedback edge '{edge.get('id')}' exhaustion route can re-enter its loop.")

    for terminal in terminal_set:
        if outgoing_execution.get(terminal):
            errors.append(f"Terminal node '{terminal}' has an outgoing execution edge.")

    if entry_node in node_id_set:
        reachable = {entry_node}
        queue = deque([entry_node])
        while queue:
            source = queue.popleft()
            for target in execution_targets[source]:
                if target not in reachable:
                    reachable.add(target)
                    queue.append(target)
        for node_id in sorted(node_id_set - reachable):
            if node_by_id.get(node_id, {}).get("type") != "ledger":
                errors.append(f"Node '{node_id}' is not reachable from entry_node.")

    for node_id, node in node_by_id.items():
        if (
            node_id not in terminal_set
            and node.get("type") != "ledger"
            and not outgoing_execution.get(node_id)
        ):
            errors.append(f"Non-terminal node '{node_id}' has no outgoing execution edge.")

    cycle_nodes = _find_primary_cycle(node_id_set, edges)
    if cycle_nodes:
        errors.append(
            "Primary flow contains a cycle not expressed as bounded feedback: "
            + ", ".join(cycle_nodes)
        )

    for node_id, node in node_by_id.items():
        if node.get("type") == "gate":
            routes = outgoing_execution.get(node_id, [])
            if len(routes) < 2:
                warnings.append(f"Gate '{node_id}' has fewer than two execution outcomes.")
            conditions = [edge.get("condition") for edge in routes if edge.get("condition")]
            for duplicate in sorted(_duplicates(conditions)):
                warnings.append(
                    f"Gate '{node_id}' repeats outgoing condition '{duplicate}'."
                )
            outcomes = gate_outcomes.get(node_id, set())
            route_conditions = set(conditions)
            for condition in sorted(route_conditions - outcomes):
                errors.append(
                    f"Gate '{node_id}' route '{condition}' has no decision rule outcome."
                )
            for outcome in sorted(outcomes - route_conditions):
                errors.append(
                    f"Gate '{node_id}' decision outcome '{outcome}' has no route."
                )

    unresolved = graph.get("unresolved")
    if not isinstance(unresolved, list):
        errors.append("unresolved must be a list.")
    else:
        for index, item in enumerate(unresolved):
            location = f"unresolved[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{location} must be an object.")
                continue
            for field in ("id", "location", "question"):
                if not _nonempty_string(item.get(field)):
                    errors.append(f"{location}.{field} must be a non-empty string.")
            if not isinstance(item.get("blocking"), bool):
                errors.append(f"{location}.blocking must be a boolean.")
            elif item["blocking"]:
                message = f"Blocking unresolved item remains: {item.get('id', index)}"
                if execution_ready:
                    errors.append(message)
                else:
                    warnings.append(message)

    node_types = {node.get("type") for node in node_by_id.values()}
    for expected, message in (
        ("verifier", "No verifier node is declared."),
        ("evidence_join", "No evidence_join node is declared."),
        ("gate", "No evidence-based decision gate is declared."),
        ("ledger", "No ledger node is declared for run-trace events."),
    ):
        if expected not in node_types:
            warnings.append(message)

    for blocker in semantic_blockers(graph):
        message = f"Provisional decision semantic remains: {blocker}"
        if execution_ready:
            errors.append(message)
        else:
            warnings.append(message)

    return errors, warnings


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path, help="Path to graph IR JSON")
    parser.add_argument(
        "--execution-ready",
        action="store_true",
        help="Treat blocking unresolved items as errors",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the validation report as JSON",
    )
    args = parser.parse_args()

    try:
        graph = load_json(args.graph)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_graph(graph, execution_ready=args.execution_ready)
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
            f"Validation {'passed' if not errors else 'failed'}: "
            f"{len(errors)} error(s), {len(warnings)} warning(s)."
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
