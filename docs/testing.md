# Testing scope

Run the automated checks from the repository root:

```sh
python -B -m unittest discover -s skills/graph-loop/scripts
python -B examples/test_example.py
python -B examples/paired_comparison.py --workspace .runs/example-check
```

Use a new example directory for each run. Tests create their own temporary directories.

## Automated checks

Core regression tests cover:

- Research report completion when its prediction was contradicted.
- Rejection of stale artifacts, altered receipts, unresolved conflicting evidence, and evidence for another artifact version.
- Dependency invalidation and plan versioning.
- Execution retry limits, batch limits, and consecutive batches without reported progress.
- Reconciliation of pending synthetic operations before retry.
- Revision conflicts, exclusive locks, and preservation of a checkpoint after a rejected update.
- Inspection guidance for ready, running, completed, interrupted, and changed-result states.
- Graph compilation, legacy schema support, provisional semantics, and feedback exhaustion routes.

New protocol tests cover hypothesis selection, delivery without a research hypothesis, units across attempts and replans, missing or contrary claim evidence, prerequisite propagation, method diversity, scope settings and lesson freshness. Example tests run the real CLI, change each reported field, insert duplicates and try a reordered equivalent report. The fixed-format example accepts equivalent decimal spellings; it does not evaluate arbitrary text or other datasets.

Additional regressions cover withdrawn trace citations, notification-only paths, audit eligibility across retries, input changes before the first check, custom measurement labels, and input or graph changes before synthetic operation intents. A small fixture checks that one inspection opens each registered artifact once with twelve checks and detects later edits. This measures file access counts, not elapsed time or throughput.

## Agent-use evaluation

In a synthetic work-profile trial an agent reviewed two four-row catalogs. A frequency count and SQL aggregation identified one missing name, one duplicate and no unexpected names. This exposed a delivery-only start failure when no hypothesis was supplied. After correction the agent replayed the run from initialization, recording six checks for three claims. Both methods used the same source.

### Earlier controller

Development evaluation exercised research reporting, delivery after an input change, process stop/start with a synthetic lost acknowledgement, a single typo, and an already-current notes index. The latter two cases checked that the agent could skip graph machinery and avoid unnecessary edits.

The research/recovery evaluation used 33 controller invocations, including two expected rejections. A subsequent four-case inspection evaluation reproduced and then checked a correction to terminal guidance. These counts describe the development runs, not a benchmark against ordinary agent work.

One research-evaluation deviation was retained: score files were registered after the batch began, although the final report declared their dependencies. The runnable example in this repository registers the actual input file before starting the batch, without inspecting its numeric values until the prediction is recorded.

## Limits of the evidence

Development checks ran on Windows with Python 3.12. Synthetic recovery records tested controller behavior around an orderly evaluator-process restart. Real external service failures, forced termination during checkpoint writing, distributed idempotency, and cross-platform installation were not established by those runs.

No measured claim is made about reduced token use, lower cost, faster completion, or higher overall accuracy. A comparison against a baseline workflow is needed for those claims. Private evaluation logs and machine-specific paths are intentionally excluded from this repository.
