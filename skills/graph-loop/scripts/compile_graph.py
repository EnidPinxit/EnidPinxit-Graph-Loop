#!/usr/bin/env python3
"""Compile validated EAG graph IR into a deterministic runtime manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from validate_graph import load_json, semantic_blockers, validate_graph


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def execution_layers(graph: dict[str, Any]) -> list[list[str]]:
    node_ids = sorted(
        node["id"] for node in graph["nodes"] if node.get("type") != "ledger"
    )
    node_id_set = set(node_ids)
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in node_ids}
    for edge in graph["edges"]:
        if edge["kind"] in {"feedback", "event"}:
            continue
        if edge["source"] not in node_id_set or edge["target"] not in node_id_set:
            continue
        adjacency[edge["source"]].append(edge["target"])
        indegree[edge["target"]] += 1

    current = sorted(node_id for node_id in node_ids if indegree[node_id] == 0)
    layers: list[list[str]] = []
    visited = 0
    while current:
        layers.append(current)
        next_nodes: list[str] = []
        for node_id in current:
            visited += 1
            for target in sorted(adjacency[node_id]):
                indegree[target] -= 1
                if indegree[target] == 0:
                    next_nodes.append(target)
        current = sorted(set(next_nodes))

    if visited != len(node_ids):
        raise ValueError("Primary flow is cyclic after excluding feedback and event edges.")
    return layers


def compile_graph(graph: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = validate_graph(graph)
    if errors:
        raise ValueError("\n".join(errors))

    routes_from: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in sorted(graph["edges"], key=lambda item: item["id"]):
        routes_from[edge["source"]].append(
            {
                "edge_id": edge["id"],
                "target": edge["target"],
                "kind": edge["kind"],
                "condition": edge["condition"],
                "payload": edge["payload"],
                **({"loop": edge["loop"]} if "loop" in edge else {}),
            }
        )

    blocking = [
        item["id"]
        for item in graph["unresolved"]
        if isinstance(item, dict) and item.get("blocking") is True
    ]
    blocking.extend(semantic_blockers(graph))
    graph_hash = hashlib.sha256(canonical_bytes(graph)).hexdigest()

    return {
        "schema_version": "eag-compiled-0.2" if graph["schema_version"] == "eag-0.2" else "eag-compiled-0.1",
        "source_schema_version": graph["schema_version"],
        "graph_id": graph["graph_id"],
        "graph_hash": graph_hash,
        "execution_ready": not blocking,
        "blocking_unresolved": blocking,
        "entry_node": graph["entry_node"],
        "terminal_nodes": sorted(graph["terminal_nodes"]),
        "task_contract": graph["task_contract"],
        "nodes_by_id": {
            node["id"]: node for node in sorted(graph["nodes"], key=lambda item: item["id"])
        },
        "routes_from": {
            node_id: routes_from.get(node_id, []) for node_id in sorted(routes_from)
        },
        "execution_layers": execution_layers(graph),
        "feedback_edges": sorted(
            edge["id"] for edge in graph["edges"] if edge["kind"] == "feedback"
        ),
        "event_edges": sorted(
            edge["id"] for edge in graph["edges"] if edge["kind"] == "event"
        ),
        "validation_warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path, help="Path to graph IR JSON")
    parser.add_argument("--output", type=Path, help="Compiled manifest path")
    args = parser.parse_args()

    try:
        graph = load_json(args.graph)
        manifest = compile_graph(graph)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    serialized = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(serialized, encoding="utf-8")
        print(
            f"Compiled {manifest['graph_id']} to {args.output} "
            f"(execution_ready={str(manifest['execution_ready']).lower()})."
        )
    else:
        print(serialized, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
