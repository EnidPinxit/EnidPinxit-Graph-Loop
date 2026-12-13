# graph-loop/2 · working with claims

Use this protocol for new resumable work. Python 3.10+, no services. Work in a new private directory per run. Keep state, receipts, actions and data out of the skill folder. Paths in commands below assume the skill root and an existing run directory named run. If you cannot run Python, follow the manual procedure below; report which checks were manual.

## Set up

Copy [contract.json](../assets/contract.json) and [start.json](../assets/start.json) into run and adapt them. Replace profile with the **contents** of one JSON preset, not a filename. Give scope a project-specific local identifier. Each workspace keeps its own records.

| Preset | Attempt units | Concurrent roles per probe | Methods per claim | Candidate summary |
| --- | ---: | ---: | ---: | --- |
| [local](../assets/profiles/local.json) | 12 | 1 | 1 | allowed |
| [work](../assets/profiles/work.json) | 16 | 1 | 2 | off |
| [vault](../assets/profiles/vault.json) | 6 | 1 | 1 | off |
| [team](../assets/profiles/team.json) | 18 | 3 | 2 | off |

Each preset starts with external operations off. The host controls storage, network access, tools and delegation. Use read-only source copies. For vault work, use offline private scratch outside the vault, or review in-session if scratch is unavailable. For work, keep records in project storage and choose two methods that catch different errors. For example, compare counts and also match individual entries. For teams, see the handoff below.

Keep the core unchanged when customizing: copy a preset into the contract, set finite integer ceilings and choose your criteria, claims and checks. Each claim has a unique id, statement, criterion_id and optional requires list of earlier claim IDs. All are required on the final artifact; make a claim about accurate reporting, not about a preferred outcome. Each criterion needs a claim. Multiple unrelated deliverables can share a versioned manifest that depends on them.

## Run

Use [checkpoint actions](checkpoints.md) with the following extensions. Increment expected_revision only after a successful apply; inspect after interruption.

~~~sh
python -B scripts/loop_state.py init run/state.json --contract run/contract.json --workspace run
python -B scripts/loop_state.py apply run/state.json --action run/input.json
python -B scripts/loop_state.py apply run/state.json --action run/start.json
python -B scripts/loop_state.py inspect run/state.json
python -B scripts/loop_state.py audit run/state.json
~~~

For the template, input.json registers an existing inventory.json containing both lists:

~~~json
{"type":"register_artifact","expected_revision":0,"ref":"inventory@1","path":"inventory.json","depends_on":[]}
~~~

1. Register inputs before analysis. For research/mixed add hypothesis to start, exactly one of the explanation keys. Probes are tests: each assigns one possible outcome label to each of the same candidate explanations. Give each branch a unique label. Use `unknown` for missing readings. Predicted labels default to usable; other labels default to unresolved. Add `"usable": true` to a branch for a valid surprise that no explanation predicts, or `"usable": false` for a custom unavailable branch. The reserved `unknown` is always unresolved. Use identical labels for indistinguishable outcomes. Record the primary prediction before observing results.
2. To choose, put the probes array alone into probes.json. Run `python -B scripts/loop_state.py recommend run/state.json --probes run/probes.json`. Put the returned id in selected. The controller checks the choice again at start. It maximizes pairs of explanations predicting different labels per unit, then prefers lower units, then earlier order. This is a heuristic, not information gain. A single explanation is valid for delivery. Compare only feasible tests that meet the minimum quality standard. Include controls and replication when necessary. If none fits, stop or replan. Reassess after each batch.
3. Units are operator estimates, charged on every start and retry. Declare workers (default 1) as planned concurrency. Neither is live metering. For real tool, time or token caps use the host. Replication, sampling, parallel or audit work need not be separate agents.
4. Register the output with depends_on including every input and verification source. Record evidence during the active attempt. Each check needs a claim_id, source_ref (direct dependency), locator (where to look) and method_id (stable method name), in addition to the normal fields. Keep actual verification records separate from reports.

~~~json
{"type":"record_evidence","expected_revision":3,"id":"e1","artifact_ref":"report@1","criterion_id":"coverage","claim_id":"missing","source_ref":"inventory@1","locator":"expected and actual identifier lists","method_id":"set-diff","method":"Compare missing IDs against the set difference","summary":"No omitted missing identifiers","result":"pass","receipt_path":"missing.json"}
~~~

5. Check duplicates separately. For multiple methods use distinct method identifiers and distinct receipt contents for each claim. A second name alone does not count. Investigate disagreements before superseding; replacement must evaluate the same claim and artifact. Supply actual findings, including contrary evidence. Use a new version for an edited file.
6. Assess with the standard fields plus comparison. Example after two checks:

~~~json
{"type":"assess","expected_revision":5,"outcome":"complete","artifact_ref":"report@1","observations":"One duplicate displaced a missing ID.","interpretation":"Totals concealed a replacement.","recommendation":"Review the source before changing it.","limits":"One inventory snapshot.","change_summary":"Coverage was not complete.","progress":{"kind":"criterion_met","detail":"Report matches the actual inventory."},"comparison":{"observed":"different","difference":"Equal totals but different IDs.","implications":"The complete explanation predicted the wrong observation.","next_test":"Reconcile IDs again after a source change."},"evidence_refs":["e1","e2"]}
~~~

The comparison records whether the reading was usable and which predictions matched or differed. A missing reading leaves both lists empty. A report can accurately describe a missing measurement.

Use `audit` to see each check’s batch, attempt, status and eligibility. During work, eligible passes are candidates for citation. After completion, they are the cited passes from the final attempt. A retry starts with zero qualifying passes. History stays visible: outstanding failures, inconclusive checks and stale support for that version still block acceptance. Audit text may contain private details.

## Prior findings

For a fresh completed local run, `python -B scripts/loop_state.py lesson run/state.json` prints a candidate finding, not a rule. No automatic storage, loading or promotion. Only retain when authorized, inside the original scope. Before reusing it, verify the source run and scope, record it as a versioned input, seek counterexamples and replicate on new cases. Preserve superseded explanations with reasons. No profile grants permission to export data.

## Manual procedure or worker handoff

One owner records the objective, limits and versioned inputs. For delegated work, give each authorized worker the inputs needed for one question, a method, scope and a stopping point. Each returns the claim ID, version, observation, method, source location, contrary findings and limits. The owner alone writes the checkpoint, compares predictions with observations and chooses the next step. For manual work, label which checks, counters and recovery steps you tracked by hand.
