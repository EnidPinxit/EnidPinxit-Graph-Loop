# Local batch checkpoints

For new runs start with [graph-loop/2](protocol.md), which extends these actions. The loop-contract template below is for legacy eag-loop-1 runs. Keep each run on its original version.

`scripts/loop_state.py` controls one agent-led sequence of work batches. It persists JSON state and an event history atomically. It never executes commands or calls an external service. Graph compilation is optional for a batch; when used, record its graph path. The agent must enforce graph routing, per-node timeouts, and external token/cost limits in the actual executor.

A receipt is a local verification file or saved service readback whose bytes are hashed. It records a claimed observation; its accuracy still requires checking. This definition applies to the `receipt_path` action field and the `receipt` object stored in the checkpoint.

## Start

Copy [../assets/loop-contract.json](../assets/loop-contract.json) into the run workspace and adapt the objective, criteria, constraints, and finite limits to the authorized task. The file paths below are examples inside that workspace; create parent directories first.

```text
python scripts/loop_state.py init state.json --contract contract.json --workspace /absolute/run/workspace
python scripts/loop_state.py inspect state.json
python scripts/loop_state.py apply state.json --action action.json
```

Commands return a compact recovery/status report. `apply` takes a JSON action with `type` and `expected_revision`; inspect the latest revision before preparing the next action. An unsuccessful transition leaves state unchanged. A terminal run cannot be reopened; start a linked run with a fresh explicit contract when continuing is justified.

Inspection includes state-dependent `next_action` guidance and a `next_action_kind` such as `finished`, `reconcile_effects`, `replan`, or `resume_batch`. A completed run with changed final evidence returns `reverify_result`; a terminated run with unsettled effects returns `handoff_effects`. These are guidance categories, not additional action types or automatic execution.

## Actions

| Type | Additional fields | Meaning |
|---|---|---|
| `start_batch` | `id`, `question`, `prediction`, `why_now`, `possible_outcomes`, `input_refs`; `hypothesis` for research/mixed; optional `graph_path` | Commit the experiment/work prediction before execution. Outcomes are at least two `{observation,next_action}` objects. |
| `execution_failure` | `diagnosis` | Record execution failure without interpreting it as evidence against a hypothesis. |
| `retry` | `repair` | Retry the same prediction after a diagnosed failure; count an attempt and recheck inputs. |
| `register_artifact` | `ref`, `path`, `depends_on` | Register `name@positive_version`, hash its bytes, and declare dependencies. Paths must resolve inside the run workspace. |
| `record_evidence` | `id`, `artifact_ref`, `criterion_id`, `result`, `method`, `summary`, `receipt_path` | Result is `pass`, `fail`, or `inconclusive`. Receipt is a real local file whose bytes are hashed. |
| `supersede_evidence` | `old_id`, `new_id`, `reason` | Preserve old evidence and identify fresh replacement for the same criterion/artifact. Use only after a documented investigation resolves the discrepancy. |
| `effect_intent` | `id`, `operation`, `idempotency_key` | Record intent for an authorized operation after checking input and graph versions. The executor performs the action. |
| `reconcile_effect` | `id`, `result`, `receipt_path` | Read back the service and record `confirmed` or `not_performed`. Unknown stays pending. |
| `assess` | `outcome`, `evidence_refs`, `observations`, `interpretation`, `recommendation`, `limits`, `change_summary`, `progress`; `artifact_ref` for completion | Close the active batch and choose the next route using evidence. |
| `replan` | `reason`, `plan`, `invalidates` | After assessment, version the plan; invalidate affected artifact refs and downstream evidence. Empty list is valid for a justified reorder. |
| `stop` | `outcome`, `reason` | End as `inconclusive`, `exhausted`, or `boundary`, preserving pending work/effects. Cannot claim completion. |

Progress is `{kind,detail}` with kind `none`, `criterion_met`, `uncertainty_reduced`, `hypothesis_ruled_out`, `failure_reproduced`, or `repair`. Cite supporting observations, not activity counts. The controller checks fields and references; an agent evaluates whether the progress claim is justified.

Assessment outcomes are `continue`, `revise`, `replan`, `complete`, `inconclusive`, `exhausted`, and `boundary`. `replan` requires a plan revision before more work. A request to continue after the batch or consecutive-stall budget is consumed becomes `exhausted`. Completion remains possible on the final allowed batch when its evidence actually passes.

## A minimal first action

```json
{
  "type": "start_batch",
  "expected_revision": 0,
  "id": "batch-1",
  "question": "Does this intervention improve the declared outcome?",
  "hypothesis": "The intervention improves the measured outcome in this test scope.",
  "prediction": "The intervention will beat the baseline under the declared comparison.",
  "why_now": "This comparison determines whether to replicate or change the approach.",
  "input_refs": [],
  "possible_outcomes": [
    {"observation": "Improvement with usable measurements", "next_action": "Replicate on fresh cases"},
    {"observation": "No improvement or uncertain measurements", "next_action": "Inspect uncertainty and competing explanations"}
  ]
}
```

Register actual input files before starting when they affect results; supply their references. Every output registered during a batch must depend on all declared batch inputs. Register additional intermediate dependencies explicitly. Hashes cannot discover undeclared dependencies. Treat a changed assumption as a changed input artifact, or explicitly invalidate affected outputs during replanning.

## Evidence and completion

Research criteria specify what the requested report or experiment must establish. Create a report artifact and evaluate it against those criteria. Completion requires cited passing evidence for every criterion on that exact artifact, with no unresolved fail/inconclusive evidence for it. An inconclusive experiment can be reported accurately in a completed report. The controller checks record structure and file freshness; the agent or operator must check whether the verification file supports its claim.

Register a new version after editing a file. Physical changes propagate staleness through declared dependency links. Explicit plan invalidation also propagates. Evidence receipt changes make that evidence unusable. Supersession preserves the old receipt and rationale; it is not permission to discard inconvenient results.

For `replan`, `inconclusive`, `exhausted`, or `boundary`, an assessment may reference stale evidence as historical context. The controller explicitly lists these as `historical_evidence_refs`; they cannot support continuing under the same plan or completion. If inputs or the graph change before any checks exist, use `outcome: replan`, `evidence_refs: []` and progress kind `none` with the usual assessment fields. For graph-loop/2, include a comparison with the declared unknown label. The controller verifies drift, records the affected input references or graph change, and counts a stalled batch. Existing budget limits still apply. Record the drift in observations and invalidate affected results in the new plan.

## Recovery and limits

On restart, inspect the checkpoint and read its active batch, prediction, decisions, and events. Inspect real output files. For each pending effect, query the external service using its operation/idempotency identity; save a readback receipt, then reconcile. A lost response leaves the operation pending until readback resolves it. After proof of `not_performed`, a new attempt needs a new recorded intent; use the service's own idempotency semantics where available.

Pending effects and changed/missing reconciliation receipts block retries, new batches, replans, and assessments. A changed receipt requires fresh readback via `reconcile_effect`. Inspection reports stale evidence and unsettled effects. `stop` remains possible and preserves uncertainty for handoff. Interrupted work is never automatically replayed. If execution was interrupted, establish whether it completed; register results or record a diagnosed failure before retrying.

Writes use an exclusive `.lock` file and atomic replace of the checkpoint, which includes the growing event history. A revision check rejects stale updates. After a process crash, a lock can remain: verify the recorded PID no longer owns this run before removing that exact lock. Never remove a live owner's lock. This is local single-writer coordination, not a distributed transaction system or tamper-proof audit log. Retain receipts and backups for long runs; checkpoint rewrites grow with history.

Enforced limits are batch count, attempts per batch, and consecutive batches without reported progress. External cost, tokens, elapsed time, tool permissions, graph joins, and scientific validity remain the executing agent/runtime's responsibility.
