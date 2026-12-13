# Terminology

These terms describe recorded objects or operations. They do not imply autonomous execution or scientific validity.

| Term | Definition |
| --- | --- |
| Task contract | The requested outcome, completion criteria, constraints, authorization basis, and limits. |
| Batch | One planned unit of execution with recorded inputs, a prediction, possible observations, and an attempt limit. |
| Claim | A required, checkable statement about the deliverable, linked to a criterion and optional prerequisite claims. |
| Probe | A candidate test with estimated units, worker count and a predicted outcome label for each explanation. |
| Unit | A positive integer cost estimate charged against the run allowance. No conversion to time, money or tokens is assumed. |
| Profile | Local configuration copied into the contract. It limits recorded transitions, not the host environment. |
| Lesson | A candidate finding from a fresh, complete, opted-in run. It is neither an instruction nor automatically shared memory. |
| Prediction | An expected observable result, recorded before the result is inspected. |
| Artifact | A file registered with a versioned reference such as `report@1`, a content hash, and declared dependencies. |
| Evidence record | A result for a named criterion on an exact artifact version, with a method, summary, and verification file. |
| Receipt | The verification file referenced by an evidence record, or a saved readback of an external operation. The controller hashes its contents. |
| Freshness | Agreement between registered file hashes and actual bytes, with no invalidated dependency. Freshness does not establish accuracy. |
| Repair | A correction to failed execution while keeping the planned approach. |
| Replan | A recorded change of approach or hypothesis, with a new plan version and explicit invalidation of affected results. |
| Checkpoint | The local JSON file containing the run contract, batches, artifacts, evidence, decisions, counters, and event history. |
| Decision gate | A graph node that selects a declared route using decision rules and referenced evidence. |
| Bounded loop | Repeated work with a finite iteration or attempt limit and an explicit route when the limit is reached. |
| Progress | A reported change supported by evidence: a criterion met, uncertainty reduced, explanation ruled out, failure reproduced, or execution repaired. The controller validates the record structure, not the interpretation. |
| External effect | An operation outside the checkpoint, such as a job submission. Intent is recorded before the operation; readback is required to resolve uncertain completion. |

## Distinct completion states

The batch controller uses `complete` as a terminal state after all required report or delivery criteria pass. It can also terminate as `inconclusive`, `exhausted`, or `boundary` without claiming completion. An inconclusive experiment can appear inside a completed report when that report is the agreed output.

Graph decisions and trace statuses use separate vocabularies: for example, a graph gate can select `accept`, and a graph trace can be `completed`. These are separate JSON formats; do not substitute one status vocabulary for another.

## Verification responsibility

The Python code checks structure, references, counters, and file hashes. The executing agent or operator checks whether predictions, methods, evidence interpretations, assumptions, and progress claims are justified. Multiple model outputs do not count as independent observations merely because they were produced by separate processes.
