# Graph IR

Use JSON as the canonical interchange format. A drawing or Mermaid diagram is an input representation, not the runtime contract.

## Top-level fields

| Field | Required | Meaning |
|---|---:|---|
| `schema_version` | yes | `eag-0.2` for new graphs; `eag-0.1` remains supported |
| `graph_id` | yes | Stable identifier for the workflow definition |
| `title` | yes | Human-readable title |
| `task_contract` | yes | Objective, success criteria, constraints, and run budget |
| `entry_node` | yes | First control node |
| `terminal_nodes` | yes | Allowed terminal node identifiers |
| `nodes` | yes | Typed node definitions |
| `edges` | yes | Typed routes between nodes |
| `unresolved` | yes | Questions that were not directly specified |

## Task contract

Require:

- `objective`: one concrete outcome;
- `success_criteria`: objects with unique `id`, `statement`, `verification`, `origin`, and `status`;
- `constraints`: explicit task or execution restrictions;
- `budget.max_iterations`: positive integer bounding graph-level revision;
- optional call, token, time, or cost limits when applicable.

## Node contract

Each node requires:

```json
{
  "id": "verify-tests",
  "label": "Tests and invariants",
  "type": "verifier",
  "contract": {
    "inputs": ["artifact"],
    "outputs": ["evidence"],
    "state_access": "run-read",
    "tools": [],
    "success_criteria": ["Produce evidence for criterion SC-1"],
    "budget": {
      "max_attempts": 1,
      "timeout_seconds": 300
    }
  },
  "verification_method": "Execute declared tests and check invariants"
}
```

Supported core node types:

- `input`
- `compiler`
- `planner`
- `executor`
- `transformer`
- `router`
- `verifier`
- `evidence_join`
- `gate`
- `feedback`
- `output`
- `escalation`
- `ledger`
- `custom`

Use `custom` only when no core type is accurate, and add `custom_type`.

Allowed `state_access` values:

- `none`
- `run-read`
- `run-write`
- `persistent-read`
- `persistent-write`

State declarations describe actual runtime capability, not agent identity or desired behavior.

## Semantic provenance

Task success criteria and gate decision rules carry:

- `origin`: `explicit`, `derived`, or `default`;
- `status`: `confirmed` or `provisional`; `eag-0.2` additionally supports `assumed` for the implementation choices described below.

`explicit` means the meaning is directly stated in the supplied user request or source artifact. Do not label a criterion explicit because it is conventional, strongly implied, or easy to infer.

Legacy `eag-0.1` retains its user-confirmation requirement for derived/default semantics. Do not migrate old graphs silently.

For `eag-0.2`, an implementation choice within existing authorization may have `status: assumed`, with `assumption: {scope: implementation, rationale: ..., authorization_basis: ...}`. Retain its derived/default origin. An assumption does not constitute user confirmation. Uncertainty that changes the outcome, task scope, or permitted effects remains provisional. The validator checks these fields; the executing agent checks whether the choice is within authorized scope. Any provisional criterion or rule still blocks that graph's execution. Keep unspecified future milestones outside the current executable batch.

Represent gate rules as structured objects:

```json
{
  "id": "DR-1",
  "condition": "all required criteria have sufficient passing evidence",
  "outcome": "accept",
  "origin": "derived",
  "status": "provisional"
}
```

Additional node requirements:

- `verifier`: include `verification_method`.
- `evidence_join`: include `join_policy.strategy` as `all`, `any`, or `quorum`; include `quorum` when selected.
- `gate`: include at least one structured `decision_rule`.
- `custom`: include `custom_type`.

## Edge contract

Each edge requires:

```json
{
  "id": "artifact-to-tests",
  "source": "artifact",
  "target": "verify-tests",
  "kind": "evidence",
  "condition": "artifact_ready",
  "payload": ["artifact"]
}
```

Allowed edge kinds:

- `control`: activation or ordering;
- `data`: artifact or structured-data transport;
- `evidence`: evidence request or delivery;
- `feedback`: bounded revision or replanning;
- `escalation`: transfer to a user or authorized authority;
- `event`: append-only trace emission.

Every edge condition must be explicit. Use `always` only when unconditional routing is intended.

Every `feedback` edge requires:

```json
{
  "loop": {
    "max_iterations": 2,
    "on_exhaustion": "user-decision"
  }
}
```

`on_exhaustion` must identify a node outside the feedback cycle.

## Graph invariants

- Node and edge identifiers are unique.
- Every edge endpoint exists.
- The entry and terminal nodes exist.
- Every non-ledger node is reachable from the entry through execution routes, including bounded feedback and exhaustion exits. Event edges only emit notifications.
- Every reachable non-terminal node has an outgoing non-event route.
- Terminal nodes have no outgoing execution route.
- Primary control flow is acyclic after removing bounded `feedback` and append-only `event` edges.
- Gates declare decision rules and label every outgoing execution condition.
- Task criteria and gate rules declare origin and confirmation status.
- No provisional task criterion or gate rule may remain before execution.
- Evidence joins declare their join policy.
- Every feedback cycle is bounded and has an exhaustion route.
- No blocking unresolved item may remain before execution.
- Assurance evaluates versioned artifacts and produces criterion-linked evidence.

Warnings may identify weak assurance without making a structurally valid graph invalid. Execution should still respect task risk and authorization.

## Compiler boundary

Compilation normalizes a graph; it is not a scheduler or proof that prose conditions are satisfiable. Layers include mutually exclusive branches; the executing agent evaluates route conditions and joins. Hashes identify exact definitions. Replanning creates a new graph and trace, retaining prior evidence only after freshness and dependency checks. The batch controller is a companion checkpoint tool, not a general executor of graph IR.
