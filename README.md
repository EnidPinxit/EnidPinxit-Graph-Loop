# Enid Pinxit · Graph Loop

A model-agnostic framework for hypothesis-driven agent workflows, evidence-based verification, adaptive planning, and recoverable execution.

**Build independently:** [ARCHITECTURE.md](ARCHITECTURE.md) is a standalone, text-only specification with an agent brief, worked example and acceptance tests. It requires no project files or installation. Use only where sharing the design and implementing it are permitted.

Choose a test that separates competing explanations. Record the prediction before looking at results. Check each claim against its source, then decide whether to stop or change the plan.

This repository contains an agent skill and Python tools for research and software delivery. The tools check workflow definitions, track artifact versions, and save progress between work sessions. The agent performs the work and interprets the results.

![Workflow diagram: define the outcome, plan a batch, execute, verify, and decide. Repair returns to execution; replanning returns to the plan. Completion and unresolved limits end the run.](docs/graph-loop.svg)

## Pick a setting

Copy just [skills/graph-loop](skills/graph-loop/SKILL.md) into an approved agent setup, including its assets, references and scripts. Keep a separate run workspace for each project. Never transfer a working checkpoint, logs or private examples along with the skill.

| Setting | Starting point | Example |
| --- | --- | --- |
| Local | One agent, optional lesson summary | Compare two creative workflows on the same inputs. |
| Work | Two methods for each claim | Compare a release manifest to an approved inventory using grouped counts and a separate reconciliation. |
| Vault | No external intents or lesson summary | Review permitted copies in private scratch; report discrepancies without editing the originals. |
| Team | Up to three planned workers, one writer | Hand separate checks to authorized workers. Bring their findings back to the owner. |

See the [setup guide](docs/setup.md) for copyable requests and [protocol](skills/graph-loop/references/protocol.md) for the exact contract. Profiles are settings, not an access-control system. They never grant permission to send data, edit originals or delegate.

## Two feedback paths

**Repair execution** when the planned action failed: a command crashed, an input could not be read, or a measurement did not run. Diagnose the failure before using the result to evaluate a hypothesis.

**Replan** when a usable result changes the proposed approach: a hypothesis is unsupported, an input has changed, or the implementation cannot meet a requirement. Save a new plan version and invalidate results that depend on the changed input or assumption.

Research can finish with a negative or inconclusive finding if the requested output is an accurate report. Delivery finishes when the required artifact passes its checks. Completing a report does not prove its hypothesis.

## Run the example

Requires Python 3.10 or later. The tools and example use the Python standard library; no API key, model endpoint, or external service is required.

From the repository root:

```sh
python -B examples/paired_comparison.py --workspace .runs/paired-comparison
```

The example records a prediction before analyzing six synthetic score pairs. It compares treatment and baseline, writes a report, and checks that the report matches the supplied data. The treatment performs worse in this fixture, so the report records that result rather than retrying until the prediction appears correct.

The run creates a checkpoint, versioned file records, action files, and verification records under `.runs/paired-comparison`. That directory is ignored by Git. Reuse a completed directory only for inspection; choose a new directory for another run.

```sh
python -B skills/graph-loop/scripts/loop_state.py inspect .runs/paired-comparison/state.json
python -B skills/graph-loop/scripts/loop_state.py audit .runs/paired-comparison/state.json
python -B skills/graph-loop/scripts/loop_state.py lesson .runs/paired-comparison/state.json
```

## Use with an agent

Install the directory `skills/graph-loop` using your agent's skill installation mechanism. The skill name is `graph-loop`.

For an agent that supports named skill invocation:

```text
Use $graph-loop to investigate this result.
State the question, prediction, inputs, checks, and stopping condition.
Run one batch, inspect the evidence, and report what it supports.
```

Start with the skill's [instructions](skills/graph-loop/SKILL.md). Use a graph when the task has dependencies or conditional branches. Use a checkpoint when work must resume after interruption. A small edit usually needs neither.

## What each tool does

| Tool | Checks or output |
| --- | --- |
| `validate_graph.py` | Checks node and edge contracts, references, decision rules, and feedback limits. |
| `compile_graph.py` | Converts a valid graph into a deterministic JSON manifest. |
| `loop_state.py` | Records batch transitions, artifact hashes, evidence, decisions, and recovery state. |
| `protocol.py` | Ranks proposed tests, charges estimated units per attempt, reconciles predictions and checks claim coverage through the controller. |
| `validate_trace.py` | Checks that recorded decisions cite evidence for the correct artifact versions. |

The compiler does not schedule work. Dependency layers include possible branches; the executing agent must evaluate their conditions.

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
