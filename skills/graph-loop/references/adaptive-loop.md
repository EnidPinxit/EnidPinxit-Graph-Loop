# Execution checks and hypothesis updates

## Two loops

Execution checks establish whether the planned intervention or implementation was performed correctly. Hypothesis evaluation compares valid observations with the recorded prediction. Repair a failed measurement before interpreting it. Replan when observations contradict an assumption used by the approach.

## Research contract

State a question, the cases or population the conclusion may apply to, competing explanations, and the observations needed to distinguish them. Declare predictions before inspecting results. Specify controlled variables, treatments, observations, and evaluation criteria. Changing one input can change several underlying properties; identify variables that changed together and could explain the result.

For human evaluation, state the dimensions and rating procedure. Depending on the question, use blinded conditions, multiple random seeds or inputs, different measurement methods, or a held-out evaluation set. An initial observation supports only the tested conditions; replication is needed before extending the conclusion. Report uncertainty without inventing numerical confidence.

Define completion around resolving the question, not making a favored hypothesis true. A report can pass its evidence criteria while stating that a hypothesis was contradicted. `inconclusive` and `exhausted` end a run without claiming the research question was answered.

## Progressive planning and change control

Maintain milestones and the next batch's inputs, outputs, checks, and limits. Leave unspecified future branches outside the executable graph. At each decision record observations with evidence references, interpretation and limits, what changed or why replication is justified, and which observation would change the next action.

The objective and constraints remain unchanged across plan versions. If the user changes the completion requirements, start a new linked run contract and retain the earlier record. Do not edit criteria to relabel a failed check as success.

When a premise changes, identify affected artifacts and dependent results, mark them invalid, and retain results whose dependencies did not change. Register assumptions that affect a result as versioned input files so hashes and dependency links can detect changes. Reordering tasks need not invalidate evidence when its inputs are unchanged; record that rationale.

## Progress and stopping

A progress claim must name a criterion met, uncertainty reduced, explanation ruled out, failure reproduced, or execution repaired. Cite evidence for that change. Agent completion or report length alone does not establish progress.

A bounded replication may help without improving a headline metric. Record its purpose in advance. Count consecutive batches with no supported change; after the declared limit stop as exhausted and explain the unresolved uncertainty. Never reset counters by replanning.

## Execution and delegation

Select work by which uncertainty it resolves, how its outcomes would change the next action, cost, and dependencies. Use qualitative reasoning when information gain cannot be measured. Use one agent for a short task or a sequence where each step needs the previous result. Where authorized, parallelize tasks with separate inputs or output ownership, explicit interfaces, and finite limits. Include integration and verification in the budget.

Different reviewers can produce correlated errors. Use verification methods that address different failure causes. Preserve failures and disagreement until an investigation resolves the discrepancy. A vote cannot override a failed required check.

## Behavioral evaluation

Exercise a contradicted hypothesis, inconclusive result, execution failure, stale downstream evidence after an input change, conflicting evidence, budget exhaustion, uncertain external-effect receipt after interruption, and a trivial task that should bypass the graph. Supply realistic raw tasks without telling an evaluator which defect to find.
