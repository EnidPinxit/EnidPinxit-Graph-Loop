---
name: graph-loop
description: Plan experiments, compare competing predictions, audit claims against versioned evidence, or resume bounded research and delivery workflows. Use for graph-loop, conditional agent workflows, and decisions that require verification or recovery. Skip routine one-step work.
---

# graph-loop

Keep the requested outcome and constraints unchanged when updating the plan. Use an inline plan for simple work, a graph for dependencies or conditional branches, and a checkpoint when work must resume after interruption. A batch is one planned unit of execution. An artifact is a registered file version. Evidence records evaluate a named criterion against that version. A receipt is a hashed verification file or a saved readback of an external operation.

## Choose the requested scope

- **Analyze:** critique a workflow; do not implement or execute it.
- **Design/normalize:** turn intent or a diagram into a task contract and graph.
- **Compile:** validate graph IR and produce a deterministic manifest.
- **Run:** execute authorized work in bounded batches, record evidence, and choose the next action.
- **Inspect/resume:** inspect evidence and actual state before continuing a prior run.

A request to discuss an approach is not a request to run it. Existing task authorization covers routine implementation choices. Use agents only when delegation is authorized and independent work justifies its context, integration, and verification costs; nodes are responsibilities, not mandatory agent identities.

## Frame the task

For new checkpointed work use [graph-loop/2](references/protocol.md). Choose the local, work, vault or team profile for the authorized setting, then adapt its scope and checks. If unsure, stay local to the approved task, single writer, no sharing, no external effects or retained lessons. Respect stricter host rules. Without Python use the manual procedure in that reference. For existing runs keep their original protocol.

Use direct execution for a clear single action. For alternatives with a reliable cheap check, sample candidates under one shared limit. For competing explanations, compare experiments by the predictions they distinguish. For consequential conclusions, check each claim against its source and test the verifier with both an incorrect result and a differently presented correct result. Parallelize only authorized, separable work. Reassess this choice after each batch.

Establish the outcome, constraints, observable finish line, current evidence, important unknowns, and practical limits. Distinguish:

- **Research:** resolve a question to the agreed evidence standard. A disproved hypothesis can be a successful result; an underpowered experiment remains inconclusive.
- **Delivery:** produce an artifact that meets the requirements.

For mixed work, give research and delivery separate criteria. Keep observations, explanations, and practical recommendations distinct. A workflow graph describes the process; it does not prove a causal model of the subject being studied.

Record the origin of inferred criteria and rules. New `eag-0.2` graphs allow implementation assumptions to be `assumed` with a rationale and existing authorization basis. Uncertainty that would change the outcome, permitted effects, or task scope stays unresolved. Do not record user confirmation that was not given or reduce completion requirements to obtain a passing result. Legacy `eag-0.1` retains its confirmation rules.

## Plan at two levels

Record the outcome and milestones. Specify inputs, outputs, checks, and limits for the next batch; leave unspecified later milestones outside the executable graph. Before each batch, record:

> This action will resolve ___; these possible observations would lead to these next actions: ___.

For research, record a hypothesis, a prediction, and relevant competing explanations before inspecting results. Choose tests whose possible observations distinguish those explanations. Changing the amount of input text can change meaning as well as length; record such confounds. A comparison under one fixed random seed does not establish performance across seeds or a causal mechanism. Read [references/adaptive-loop.md](references/adaptive-loop.md) for experiment design, progress, and replanning.

## Execute, then learn

1. Check input versions, dependencies, authority, and remaining budget.
2. Execute the bounded batch. If execution failed, diagnose and repair within its attempt limit; an execution defect is not evidence against the hypothesis.
3. Evaluate artifacts using methods suited to the actual failure classes. Read [references/assurance-patterns.md](references/assurance-patterns.md) when choosing checks. Preserve disagreement; several model opinions are not independent proof.
4. Record observations and evidence, then distinguish artifact repair from changing the plan or hypothesis.
5. Choose `continue`, `revise`, `replan`, `complete`, `inconclusive`, `exhausted`, or `boundary` with evidence and a reason. Replication and uncertainty reduction are valid reasons for another batch.

Replanning versions the plan and invalidates affected results and their dependents. It does not reset cumulative budgets or silently change the outcome. Complete only when current evidence supports every required criterion; retain limitations and contrary results.

## Use local support at its actual level

Read [references/graph-ir.md](references/graph-ir.md) when producing graph JSON. Adapt [assets/graph-template.json](assets/graph-template.json), deleting unnecessary branches. Validate and compile with Python 3 (`python3` where appropriate):

```text
python scripts/validate_graph.py graph.json --execution-ready
python scripts/compile_graph.py graph.json --output compiled-graph.json
```

The compiler produces a manifest, not a scheduler. Its layers show possible dependency ordering, not permission to run every conditional branch. The executing agent evaluates routes and respects joins, tools, node timeouts, and feedback budgets.

For resumable batches read [references/checkpoints.md](references/checkpoints.md). `scripts/loop_state.py` records batch transitions, artifact hashes, dependency invalidation, verification records, and recovery status in a local single-writer checkpoint. It does not execute tools, start agents, enforce external token/cost/time limits, or evaluate the scientific validity of a conclusion. Configure external limits in the executor and report measured usage when available.

For full graph traces read [references/run-trace.md](references/run-trace.md), then run `scripts/validate_trace.py trace.json --graph graph.json`. Batch checkpoints and graph traces are distinct formats; do not relabel one as the other.

After interruption inspect the checkpoint and actual artifact files. Reconcile pending external effects against the service before retrying. Never claim persistence, completion, or independent verification the selected tools did not provide.

## Report and improve

Return the outcome or next decision, supporting evidence, limitations, and artifact locations. State which observation changed the hypothesis or plan. Record the conditions tested; replicate findings before adopting a general rule.

Changes to this skill should pass `python -B -m unittest discover -s scripts` and realistic forward use. Test failure and recovery behavior, not wording alone. Keep ordinary tasks lightweight.
