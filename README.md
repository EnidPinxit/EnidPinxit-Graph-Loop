# Enid Pinxit · Graph Loop

Graph Loop is a model-agnostic protocol for planning, verifying and resuming multi-step agent workflows. It includes a portable agent skill and Python tools for graph validation, evidence tracking and local recovery. The agent executes the work and interprets the results.

## What it does

- **Feedback paths:** Retry after an execution failure. Replan when evidence or input changes invalidate the approach.
- **Pre-registered predictions:** Record expected observations and decision rules before running a test.
- **Versioned evidence:** Link each claim to the exact input, output, verification method and saved result (receipt).
- **Acceptance:** Require cited passes from the current successful attempt for every claim and prerequisite on the final version. Multiple checks require distinct methods and receipt contents. Unresolved failures and inconclusive checks on that version block acceptance, even if omitted from the final decision.
- **Recovery:** Check the saved state against actual files, remaining limits and pending operations before resuming.

[Run the example](#run-the-example) · [Agent setup](docs/setup.md) · [Standalone implementation specification](ARCHITECTURE.md)

![Workflow diagram: define the outcome, plan a batch, execute, verify, and decide. Repair returns to execution; replanning returns to the plan. Completion and unresolved limits end the run.](docs/graph-loop.svg)

## Run the example

Requires Python 3.10 or later. The tools and example use the Python standard library; no API key, model endpoint, or external service is required.

From the repository root:

```sh
python -B examples/paired_comparison.py --workspace .runs/paired-comparison
```

The example predicts that the treatment will outperform the baseline, then computes the paired differences in [six synthetic observations](examples/paired_scores.csv). The verifier recomputes the results from the source and checks seven report fields.

**Expected result:** mean difference (treatment − baseline) **−1.00**; 0 wins, 5 losses, 1 tie. The run returns `complete` because the report is accurate, even though the observation contradicts the prediction.

The run creates a checkpoint, versioned file records, action files, and verification records under `.runs/paired-comparison`. That directory is ignored by Git. Reuse a completed directory only for inspection; choose a new directory for another run.

```sh
python -B skills/graph-loop/scripts/loop_state.py inspect .runs/paired-comparison/state.json
python -B skills/graph-loop/scripts/loop_state.py audit .runs/paired-comparison/state.json
python -B skills/graph-loop/scripts/loop_state.py lesson .runs/paired-comparison/state.json
```

## Two feedback paths

**Repair execution** when the planned action failed: a command crashed, an input could not be read, or a measurement did not run. Diagnose the failure before using the result to evaluate a hypothesis.

**Replan** when a usable result changes the proposed approach: a hypothesis is unsupported, an input has changed, or the implementation cannot meet a requirement. Save a new plan version and invalidate results that depend on the changed input or assumption.

Research can finish with a negative or inconclusive finding if the requested output is an accurate report. Delivery finishes when the required artifact passes its checks. Completing a report does not prove its hypothesis.

## Execution profiles

Copy [skills/graph-loop](skills/graph-loop/SKILL.md) with its assets, references and scripts into your agent setup. Give each project its own workspace. Share the skill by itself; working checkpoints, logs and private examples stay in their original workspace.

| Setting | Starting point | Example |
| --- | --- | --- |
| Local | One agent, optional lesson summary | Compare paired scores against a baseline. |
| Work | Two methods for each claim | Compare a release manifest to an approved inventory using grouped counts and a separate reconciliation. |
| Vault | No external intents or lesson summary | Review permitted copies in private scratch; report discrepancies without editing the originals. |
| Team | Up to three planned workers, one writer | Split independent checks across workers. One owner brings the findings together. |

The [protocol](skills/graph-loop/references/protocol.md) describes each preset. Your host controls access, sharing and delegation.

## Use with an agent

For an agent that supports named skill invocation:

```text
Use $graph-loop to compare the source inventory with the migration export.
Check for missing, unexpected and duplicate IDs using frequency counts
and a separate one-to-one reconciliation. Report discrepancies with
the source rows and the checks supporting each finding.
```

Use an inline plan for a short comparison, a graph for complex dependencies or branching, and a checkpoint when work needs to resume across sessions.

## What each tool does

| Tool | Checks or output |
| --- | --- |
| `validate_graph.py` | Checks node and edge contracts, references, decision rules, and feedback limits. |
| `compile_graph.py` | Converts a valid graph into a deterministic JSON manifest. |
| `loop_state.py` | Records batch transitions, artifact hashes, evidence, decisions, and recovery state. |
| `protocol.py` | Ranks proposed tests, charges estimated units per attempt, reconciles predictions and checks claim coverage through the controller. |
| `validate_trace.py` | Checks that recorded decisions cite evidence for the correct artifact versions. |

The compiler lists possible branches in dependency order. The executing agent evaluates their conditions and schedules the work.

The checkpoint controller enforces batch, attempt, and consecutive-stall counts. It detects changed files through hashes and declared dependencies. Pending external operations require a verification record before retry. See the [checkpoint action reference](skills/graph-loop/references/checkpoints.md) for exact fields.

Definitions of *batch*, *artifact*, *evidence*, *checkpoint*, and *replan* are in the [terminology reference](docs/terminology.md).

## Verify the code

```sh
python -B -m unittest discover -s skills/graph-loop/scripts
python -B examples/test_example.py
```

The tests cover checkpoint recovery, graph validation, evidence conflicts, profile limits, prediction reconciliation and verification of the sample report. [Testing notes](docs/testing.md) distinguish automated checks from agent-use evaluation.

## Scope and limits

This is an experimental, local, single-writer toolset. It does not launch agents, execute graph nodes, enforce external token or monetary budgets, or determine whether a scientific explanation is correct. It can detect only dependencies that were declared.

Verification records can contain errors. A recorded `pass` is a claim that must be checked against its source. File hashes detect changed bytes; they do not establish that those bytes are accurate. Checkpoints are ordinary local files, not tamper-resistant audit records.

An interrupted external operation needs service-specific readback and idempotency handling. The repository's example and recovery tests use synthetic local records. They do not establish reliability under real service failures, forced termination during a write, or distributed execution.

Graph schemas `eag-0.1` and `eag-0.2` remain distinct. The newer schema allows documented assumptions about implementation choices within the authorized task; it does not authorize changing the outcome or permissions. See the [graph format](skills/graph-loop/references/graph-ir.md).

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 EnidPinxit.
