# Run Trace

Create an append-only execution record that explains what ran, what changed, and why a decision was made.

## Required top-level fields

```json
{
  "schema_version": "eag-trace-0.1",
  "run_id": "run-001",
  "graph_id": "example-graph",
  "graph_hash": "sha256-of-canonical-graph",
  "status": "completed",
  "events": [],
  "artifacts": [],
  "evidence": [],
  "decisions": []
}
```

Allowed run status values:

- `pending`
- `running`
- `completed`
- `failed`
- `blocked`
- `cancelled`
- `partial`

## Events

Require `event_id`, ISO-8601 `timestamp`, `node_id`, and `event_type`. Use event types such as:

- `node_started`
- `node_completed`
- `node_failed`
- `artifact_produced`
- `evidence_produced`
- `decision_recorded`
- `feedback_routed`
- `budget_exhausted`
- `escalated`

## Artifacts

Require:

- `artifact_id`
- positive integer `version`
- `producer_node`
- `content_hash`

Refer to an artifact as `artifact_id@version`.

## Evidence

Require:

- `evidence_id`
- `criterion_id`
- `verifier_node`
- `artifact_ref`
- `result`: `pass`, `fail`, `inconclusive`, or `not_applicable`
- `summary`

## Decisions

Require:

- `decision_id`
- `gate_node`
- `artifact_ref`
- `outcome`
- `evidence_refs`
- `rule`

Evidence references must exist and evaluate the decision's exact artifact version. Every acceptance decision must cite passing evidence for every required criterion; cited contrary or inconclusive evidence prevents acceptance. A completed trace ends with acceptance citing only current passes. Cite replacements explicitly; earlier decisions remain as history. A run may not begin while task criteria or gate rules remain provisional. `eag-0.2` assumed implementation semantics are allowed under the graph contract.

The validator checks recorded relationships. It does not verify the accuracy of a verification file or prove that a tool ran. Final acceptance rejects unresolved fail/inconclusive findings for that artifact even if omitted from the decision's references. After an investigation resolves a finding, retain it with optional `superseded_by` (a current evidence ID for the same criterion/artifact) and `supersession_reason`; do not delete it to obtain acceptance. For file freshness, dependency invalidation, external-operation reconciliation, and batch counts use the companion checkpoint controller. Trace format remains `eag-trace-0.1` for either graph schema.
