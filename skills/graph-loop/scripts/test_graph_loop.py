#!/usr/bin/env python3
"""Behavioral tests for graph compilation, evidence decisions and local recovery."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compile_graph import compile_graph
from loop_state import digest, inspect_state, new_state, read_json, save_locked, stale_artifacts, transition
from validate_graph import validate_graph
from validate_trace import validate_trace


ROOT = Path(__file__).resolve().parent.parent


def ready_graph():
    graph = read_json(ROOT / "assets/graph-template.json")
    for criterion in graph["task_contract"]["success_criteria"]:
        criterion["status"] = "confirmed"
    for node in graph["nodes"]:
        for rule in node.get("decision_rules", []):
            rule["status"] = "confirmed"
    return graph


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        contract = read_json(ROOT / "assets/loop-contract.json")
        self.state = new_state(contract, self.root)

    def file(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return name

    def act(self, kind, **kw):
        self.state = transition(self.state, {"type": kind, "expected_revision": self.state["revision"], **kw})

    def start(self, id="b1", **kw):
        self.act("start_batch", id=id, question="Does A improve the measurement?", hypothesis="A improves it", prediction="A exceeds baseline", why_now="Select replication or a different approach", possible_outcomes=[{"observation": "A improves", "next_action": "replicate"}, {"observation": "A does not improve", "next_action": "replan"}], input_refs=kw.pop("input_refs", []), **kw)

    def report(self, ref="report@1", deps=None):
        self.act("register_artifact", ref=ref, path=self.file(ref.replace("@", "-") + ".txt", "Observed A=3 baseline=5. Hypothesis contradicted in this scope."), depends_on=deps or [])

    def evidence(self, id="e1", result="pass", ref="report@1"):
        self.act("record_evidence", id=id, artifact_ref=ref, criterion_id="C1", result=result, method="Compare report to experimental measurements", summary="Report faithfully states the negative finding", receipt_path=self.file(id + ".txt", "Measured A=3 baseline=5; report matches"))

    def assess(self, outcome="complete", refs=None, **kw):
        self.act("assess", outcome=outcome, artifact_ref=kw.pop("artifact_ref", "report@1"), evidence_refs=refs or ["e1"], observations="A scored below baseline", interpretation="The prediction was contradicted in this scope", recommendation="Investigate the alternative", limits="One controlled comparison; no general causal claim", change_summary="Original hypothesis loses support", progress=kw.pop("progress", {"kind": "hypothesis_ruled_out", "detail": "Measured opposite of prediction"}), **kw)

    def test_disproved_hypothesis_can_complete_research(self):
        self.start(); self.report(); self.evidence(); self.assess()
        self.assertEqual(self.state["status"], "complete")
        self.assertEqual(self.state["batches"]["b1"]["prediction"], "A exceeds baseline")

    def test_inspection_guidance_tracks_ready_running_and_complete(self):
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "choose_batch")
        self.start()
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "resume_batch")
        self.report(); self.evidence(); self.assess()
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "finished")

    def test_inspection_guidance_tracks_unsettled_and_terminal_handoff(self):
        self.start()
        self.act("effect_intent", id="job", operation="Synthetic job", idempotency_key="job-1")
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "reconcile_effects")
        self.act("stop", outcome="boundary", reason="Cannot resolve synthetic service state")
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "handoff_effects")

    def test_completed_result_drift_requires_new_verification(self):
        self.start(); self.report(); self.evidence(); self.assess()
        self.file("e1.txt", "changed receipt after completion")
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "reverify_result")

    def test_inspection_guidance_tracks_repair_and_replan(self):
        self.start(); self.report(); self.evidence()
        self.act("execution_failure", diagnosis="Broken measurement")
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "repair_or_stop")
        self.assess("replan")
        self.assertEqual(inspect_state(self.state)["next_action_kind"], "replan")

    def test_execution_failure_is_not_completion_and_retry_is_bounded(self):
        self.start(); self.report(); self.evidence()
        self.act("execution_failure", diagnosis="Measurement process crashed")
        with self.assertRaisesRegex(ValueError, "Execution failure"):
            self.assess()
        self.act("retry", repair="Fix input file path")
        self.act("execution_failure", diagnosis="Still failed")
        with self.assertRaisesRegex(ValueError, "Attempt budget"):
            self.act("retry", repair="Repeat")
        self.act("stop", outcome="exhausted", reason="Attempts consumed")
        self.assertEqual(self.state["status"], "exhausted")

    def test_pending_external_effect_blocks_replay_after_reload(self):
        self.start()
        self.act("effect_intent", id="job", operation="Submit authorized job", idempotency_key="job-1")
        path = self.root / "state.json"
        save_locked(path, lambda _: self.state)
        self.state = read_json(path)
        self.assertEqual(inspect_state(self.state)["pending_effects"], ["job"])
        self.act("execution_failure", diagnosis="Response lost")
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.act("retry", repair="Try again")
        with self.assertRaisesRegex(ValueError, "Uncertain"):
            self.act("reconcile_effect", id="job", result="unknown", receipt_path=self.file("receipt.txt", "unknown"))
        self.act("reconcile_effect", id="job", result="confirmed", receipt_path=self.file("receipt.txt", "Service confirms job-1 completed"))
        self.act("retry", repair="Recover existing completed result; do not submit again")
        with self.assertRaisesRegex(ValueError, "Idempotency"):
            self.act("effect_intent", id="other", operation="Submit again", idempotency_key="job-1")

    def test_changed_input_invalidates_transitive_evidence(self):
        self.act("register_artifact", ref="input@1", path=self.file("input.txt", "v1"), depends_on=[])
        self.start(input_refs=["input@1"])
        self.report(deps=["input@1"]); self.evidence()
        self.file("input.txt", "v2")
        self.assertEqual(stale_artifacts(self.state), {"input@1", "report@1"})
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.assess()

    def test_output_cannot_omit_batch_dependencies(self):
        self.act("register_artifact", ref="input@1", path=self.file("input.txt", "v1"), depends_on=[])
        self.start(input_refs=["input@1"])
        with self.assertRaisesRegex(ValueError, "all declared batch inputs"):
            self.report()

    def test_stale_evidence_can_explain_replan_without_proving_completion(self):
        self.act("register_artifact", ref="input@1", path=self.file("input.txt", "v1"), depends_on=[])
        self.start(input_refs=["input@1"])
        self.report(deps=["input@1"]); self.evidence()
        self.file("input.txt", "v2")
        self.assertEqual(inspect_state(self.state)["stale_evidence"], ["e1"])
        self.assess("replan")
        self.assertEqual(self.state["decisions"][-1]["historical_evidence_refs"], ["e1"])
        self.act("replan", reason="Input changed", plan="Repeat with new input version", invalidates=["input@1"])
        self.act("register_artifact", ref="input@2", path="input.txt", depends_on=[])
        self.start("b2", input_refs=["input@2"])

    def test_changed_effect_receipt_requires_new_readback(self):
        self.start()
        self.act("effect_intent", id="job", operation="Submit authorized job", idempotency_key="job-1")
        self.act("reconcile_effect", id="job", result="confirmed", receipt_path=self.file("job.txt", "confirmed"))
        self.file("job.txt", "edited")
        self.assertEqual(inspect_state(self.state)["unsettled_effects"], ["job"])
        self.report(); self.evidence()
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.assess()
        self.act("reconcile_effect", id="job", result="confirmed", receipt_path=self.file("new-job.txt", "fresh readback"))
        self.assess()

    def test_conflict_cannot_be_hidden_by_omitting_reference(self):
        self.start(); self.report(); self.evidence(); self.evidence("e2", "fail")
        with self.assertRaisesRegex(ValueError, "contrary"):
            self.assess(refs=["e1"])
        self.evidence("e3")
        self.act("supersede_evidence", old_id="e2", new_id="e3", reason="Independent rerun found e2's measurement transcription error; receipt documents correction")
        self.assess(refs=["e1", "e3"])
        self.assertIn("e2", self.state["evidence"])

    def test_changed_receipt_cannot_support_completion(self):
        self.start(); self.report(); self.evidence()
        self.file("e1.txt", "changed")
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.assess()

    def test_wrong_version_cannot_support_completion(self):
        self.start(); self.report(); self.evidence(); self.report("report@2")
        with self.assertRaisesRegex(ValueError, "lacks passing"):
            self.assess(artifact_ref="report@2")

    def test_replan_preserves_budget_and_invalidates_dependents(self):
        self.start(); self.report(); self.evidence(); self.assess("replan")
        with self.assertRaisesRegex(ValueError, "changed plan"):
            self.start("b2")
        self.act("replan", reason="Revise the premise", plan="Test B", invalidates=["report@1"])
        self.assertEqual(len(self.state["batches"]), 1)
        self.assertIn("report@1", stale_artifacts(self.state))
        self.assertEqual(self.state["plans"][-1]["version"], 2)
        self.start("b2")

    def test_changed_graph_requires_replan(self):
        self.file("graph.json", "v1"); self.start(graph_path="graph.json")
        self.report(); self.evidence(); self.file("graph.json", "v2")
        self.assertTrue(inspect_state(self.state)["active_graph_changed"])
        with self.assertRaisesRegex(ValueError, "Graph changed"):
            self.assess()
        self.assess("replan")

    def test_stall_budget_terminates(self):
        for index in (1, 2):
            self.start(f"b{index}"); self.report(f"report@{index}"); self.evidence(f"e{index}", ref=f"report@{index}")
            self.assess("continue", refs=[f"e{index}"], artifact_ref=f"report@{index}", progress={"kind": "none", "detail": "No supported change"})
        self.assertEqual(self.state["status"], "exhausted")

    def test_batch_budget_terminates_without_claiming_success(self):
        contract = copy.deepcopy(self.state["contract"])
        contract["limits"]["max_batches"] = 1
        self.state = new_state(contract, self.root)
        self.start(); self.report(); self.evidence(); self.assess("continue")
        self.assertEqual(self.state["status"], "exhausted")

    def test_contract_and_revision_changes_rejected(self):
        with self.assertRaisesRegex(ValueError, "Revision mismatch"):
            transition(self.state, {"type": "stop", "expected_revision": 10})
        self.state["contract"]["objective"] = "Easier objective"
        with self.assertRaisesRegex(ValueError, "Contract changed"):
            self.act("stop", outcome="inconclusive", reason="changed")

    def test_failed_update_preserves_atomic_checkpoint(self):
        path = self.root / "state.json"
        save_locked(path, lambda _: self.state)
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            save_locked(path, lambda old: transition(old, {"type": "bad", "expected_revision": 0}))
        self.assertEqual(before, path.read_bytes())
        self.assertFalse(path.with_suffix(".json.lock").exists())

    def test_live_lock_prevents_second_writer(self):
        path = self.root / "state.json"
        lock = path.with_suffix(".json.lock")
        lock.write_text("another owner", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            save_locked(path, lambda _: self.state)
        self.assertEqual(lock.read_text(), "another owner")

    def test_cli_init_and_reload_inspection(self):
        script = ROOT / "scripts/loop_state.py"
        contract = self.root / "contract.json"
        contract.write_text(json.dumps(self.state["contract"]), encoding="utf-8")
        path = self.root / "cli-state.json"
        initialized = subprocess.run([sys.executable, "-B", str(script), "init", str(path), "--contract", str(contract), "--workspace", str(self.root)], capture_output=True, text=True)
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        inspected = subprocess.run([sys.executable, "-B", str(script), "inspect", str(path)], capture_output=True, text=True)
        self.assertEqual(json.loads(inspected.stdout)["status"], "ready")


class GraphTests(unittest.TestCase):
    def test_new_template_provisional_until_adapted(self):
        template = read_json(ROOT / "assets/graph-template.json")
        self.assertFalse(validate_graph(template)[0])
        self.assertTrue(validate_graph(template, execution_ready=True)[0])

    def test_routine_assumption_allowed_only_in_new_schema(self):
        graph = ready_graph()
        item = graph["task_contract"]["success_criteria"][0]
        item.update(status="assumed", assumption={"scope": "implementation", "rationale": "Use local receipt comparison", "authorization_basis": "User requested this report"})
        self.assertFalse(validate_graph(graph, execution_ready=True)[0])
        graph["schema_version"] = "eag-0.1"
        self.assertTrue(validate_graph(graph, execution_ready=True)[0])

    def test_material_assumption_cannot_bypass_confirmation(self):
        graph = ready_graph()
        graph["task_contract"]["success_criteria"][0].update(status="assumed", assumption={"scope": "change-outcome", "rationale": "Easier", "authorization_basis": "None"})
        self.assertTrue(validate_graph(graph, execution_ready=True)[0])

    def test_compile_deterministic_and_legacy_supported(self):
        graph = ready_graph()
        self.assertEqual(compile_graph(graph), compile_graph(copy.deepcopy(graph)))
        graph["schema_version"] = "eag-0.1"
        self.assertEqual(compile_graph(graph)["schema_version"], "eag-compiled-0.1")

    def trace(self):
        graph = ready_graph()
        trace = {"schema_version": "eag-trace-0.1", "run_id": "r1", "graph_id": graph["graph_id"], "graph_hash": digest(graph), "status": "completed", "events": [{"event_id": "event1", "node_id": "execute", "event_type": "node_completed", "timestamp": "2026-10-18T12:00:00Z"}], "artifacts": [{"artifact_id": "report", "version": 1, "producer_node": "execute", "content_hash": "abc"}, {"artifact_id": "report", "version": 2, "producer_node": "execute", "content_hash": "def"}], "evidence": [{"evidence_id": "e1", "criterion_id": "C1", "verifier_node": "verify", "artifact_ref": "report@1", "result": "pass", "summary": "Checked"}], "decisions": [{"decision_id": "d1", "gate_node": "decide", "artifact_ref": "report@1", "outcome": "accept", "evidence_refs": ["e1"], "rule": "accept"}]}
        return graph, trace

    def test_trace_accepts_exact_artifact(self):
        graph, trace = self.trace()
        self.assertFalse(validate_trace(trace, graph)[0])

    def test_final_acceptance_requires_current_citations(self):
        graph, trace = self.trace()
        first = trace["evidence"][0]
        replacement = dict(first, evidence_id="e2", result="not_applicable")
        trace["evidence"].append(replacement)
        first.update(superseded_by="e2", supersession_reason="Wrong measurement")
        self.assertTrue(validate_trace(trace, graph)[0])
        self.assertTrue(validate_trace(trace)[0])
        replacement["result"] = "pass"
        self.assertTrue(validate_trace(trace, graph)[0])  # Fresh but uncited.
        trace["decisions"].append(dict(trace["decisions"][0], decision_id="d2", evidence_refs=["e2"]))
        self.assertFalse(validate_trace(trace, graph)[0])  # Prior decision stays in history.

    def test_notification_is_not_an_execution_route(self):
        graph = ready_graph()
        edge = next(e for e in graph["edges"] if e["id"] == "plan-execute")
        graph["edges"].append(dict(edge, id="early-stop", target="stop"))
        edge["kind"] = "event"
        with self.assertRaisesRegex(ValueError, "not reachable"):
            compile_graph(graph)

    def test_event_only_ledger_and_exhaustion_exit_are_valid(self):
        graph = ready_graph()
        graph["nodes"].append(dict(graph["nodes"][0], id="log", type="ledger"))
        graph["edges"].append(dict(graph["edges"][0], id="record", target="log", kind="event"))
        graph["edges"] = [e for e in graph["edges"] if e["id"] != "stop"]
        gate = next(n for n in graph["nodes"] if n["type"] == "gate")
        gate["decision_rules"] = [r for r in gate["decision_rules"] if r["outcome"] != "stop"]
        self.assertTrue(compile_graph(graph)["execution_ready"])

    def test_trace_rejects_wrong_version(self):
        graph, trace = self.trace()
        trace["decisions"][0]["artifact_ref"] = "report@2"
        self.assertTrue(validate_trace(trace, graph)[0])

    def test_trace_rejects_provisional_execution(self):
        graph, trace = self.trace()
        graph["task_contract"]["success_criteria"][0]["status"] = "provisional"
        trace["graph_hash"] = digest(graph)
        self.assertTrue(validate_trace(trace, graph)[0])

    def test_trace_rejects_uncited_conflicting_evidence(self):
        graph, trace = self.trace()
        contrary = copy.deepcopy(trace["evidence"][0])
        contrary.update(evidence_id="e2", result="fail")
        trace["evidence"].append(contrary)
        self.assertTrue(validate_trace(trace, graph)[0])
        contrary.update(superseded_by="e1", supersession_reason="Receipt investigation explains failed measurement")
        self.assertFalse(validate_trace(trace, graph)[0])

    def test_exhaustion_cannot_reenter_feedback_cycle(self):
        graph = ready_graph()
        for edge in graph["edges"]:
            if edge["id"] == "replan":
                edge["loop"]["on_exhaustion"] = "verify"
        self.assertTrue(any("re-enter" in e for e in validate_graph(graph)[0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
