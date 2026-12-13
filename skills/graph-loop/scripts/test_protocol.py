"""Behavioral tests for graph-loop/2. No services or model required."""
import json
import tempfile
import unittest
from pathlib import Path

import protocol
from loop_state import inspect_state, new_state, read_json, transition


ASSETS = Path(__file__).resolve().parents[1] / "assets"


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.contract = read_json(ASSETS / "contract.json")
        self.start = read_json(ASSETS / "start.json")
        self.setup_run()

    def setup_run(self, name="local", **settings):
        self.contract["profile"] = dict(read_json(ASSETS / "profiles" / (name + ".json")), **settings)
        self.state = new_state(self.contract, self.root)
        self.register("inventory")

    def act(self, kind, **args):
        self.state = transition(self.state, dict(args, type=kind, expected_revision=self.state["revision"]))

    def register(self, name, deps=None):
        path = self.root / (name + ".json")
        path.write_text('{"expected":["A","B"],"actual":["B","B"]}' if not deps else
                        '{"missing":["A"],"duplicates":["B"]}', encoding="utf-8")
        self.act("register_artifact", ref=name + "@1", path=path.name, depends_on=deps or [])

    def run_batch(self):
        self.state = transition(self.state, self.start)
        self.register("report", ["inventory@1"])

    def evidence(self, claim="missing", method="counts", result="pass", **overrides):
        name = claim + method
        path = self.root / (name + ".txt")
        path.write_text(f"{claim} {method} {result}", encoding="utf-8")
        params = dict(id=name, artifact_ref="report@1", criterion_id="coverage", claim_id=claim,
                      method=method, source_ref="inventory@1", locator="expected and actual IDs",
                      method_id=method, summary="Catalog comparison", result=result, receipt_path=path.name)
        self.act("record_evidence", **dict(params, **overrides))

    def finish(self, **overrides):
        params = dict(outcome="complete", artifact_ref="report@1", observations="Missing A, duplicate B",
                      interpretation="Replacement", limits="One snapshot", recommendation="Check upstream",
                      change_summary="Totals matched but IDs differed", progress=dict(kind="criterion_met", detail="Both checked"),
                      evidence_refs=list(self.state["evidence"]),
                      comparison=dict(observed="different", difference="B displaced A", implications="Incomplete",
                                      next_test="Repeat after upstream fix"))
        self.act("assess", **dict(params, **overrides))

    def checked(self):
        self.run_batch()
        self.evidence()
        self.evidence("duplicates")

    def test_delivery_no_hypothesis(self):
        self.checked()
        self.finish()
        self.assertEqual(self.state["status"], "complete")
        audit = protocol.audit(self.state, inspect_state(self.state))
        self.assertEqual(audit["probes"][0]["comparison"]["differs_from"], ["complete"])
        self.assertEqual(len(audit["checks"]), 2)

    def test_research_hypothesis_required(self):
        self.contract["mode"] = "research"
        self.setup_run()
        with self.assertRaises(ValueError):
            self.run_batch()
        self.start.update(hypothesis="complete")
        self.checked()
        self.finish()
        self.assertEqual(self.state["status"], "complete")

    def test_prerequisite_order(self):
        self.contract["claims"][0]["requires"] = ["duplicates"]
        with self.assertRaises(ValueError):
            self.setup_run()

    def test_wrong_choice(self):
        self.start["selected"] = "count"
        with self.assertRaises(ValueError):
            self.run_batch()

    def test_cost_and_concurrency(self):
        probes = self.start["probes"]
        probes[1]["workers"] = 2
        self.assertEqual(protocol.select(self.state, probes)["id"], "count")
        self.setup_run("team")
        self.assertEqual(protocol.select(self.state, probes)["id"], "compare")
        self.setup_run("team", units=1)
        self.assertEqual(protocol.select(self.state, probes)["id"], "count")

    def test_missing_explanation(self):
        del self.start["probes"][1]["predictions"]["replacement"]
        with self.assertRaises(ValueError):
            self.run_batch()

    def test_mislabelled_outcome(self):
        self.checked()
        with self.assertRaises(ValueError):
            self.finish(comparison=dict(observed="other", difference="?", implications="?", next_test="?"))

    def test_downgrade_blocked(self):
        self.state["schema_version"] = "eag-loop-1"
        with self.assertRaises(ValueError):
            inspect_state(self.state)

    def test_claim_omission(self):
        self.run_batch()
        self.evidence()
        with self.assertRaisesRegex(ValueError, "Missing current check"):
            self.finish()

    def test_unknown_source(self):
        self.run_batch()
        with self.assertRaises(ValueError):
            self.evidence(source_ref="elsewhere@1")

    def test_cross_claim_replacement(self):
        self.checked()
        with self.assertRaises(ValueError):
            self.act("supersede_evidence", old_id="missingcounts", new_id="duplicatescounts", reason="Unrelated")

    def test_two_methods(self):
        self.setup_run("work")
        self.checked()
        with self.assertRaises(ValueError):
            self.finish()
        self.evidence("missing", "sort")
        self.evidence("duplicates", "sort")
        self.finish()
        self.assertEqual(self.state["status"], "complete")

    def test_renaming_method_is_not_enough(self):
        self.setup_run("work")
        self.checked()
        for name in ("missing", "duplicates"):
            self.evidence(name, "sort", receipt_path=name + "counts.txt")
        with self.assertRaises(ValueError):
            self.finish()

    def test_retry_spends_units(self):
        self.setup_run(units=4)
        self.checked()
        self.act("execution_failure", diagnosis="Incomplete read")
        self.act("retry", repair="Read all inputs")
        self.assertEqual(inspect_state(self.state)["units_left"], 0)
        self.evidence(method="recount")
        with self.assertRaises(ValueError):
            self.finish()

    def test_no_overdraft(self):
        self.setup_run(units=3)
        self.run_batch()
        self.act("execution_failure", diagnosis="Missing data")
        with self.assertRaises(ValueError):
            self.act("retry", repair="Reload")
        self.assertEqual(inspect_state(self.state)["units_left"], 1)

    def test_units_survive_replan(self):
        self.checked()
        self.finish(outcome="replan")
        self.act("replan", reason="Reconcile a fresh source", plan="Reload", invalidates=["report@1"])
        self.assertEqual(inspect_state(self.state)["units_left"], 10)
        self.assertEqual(protocol.audit(self.state, inspect_state(self.state))["checks"][0]["status"], "stale")

    def test_last_unit_can_finish(self):
        self.setup_run(units=2)
        self.checked()
        self.finish()
        self.assertEqual(self.state["status"], "complete")

    def test_limits_override_continue(self):
        self.setup_run(units=2)
        self.checked()
        self.finish(outcome="continue")
        self.assertEqual(self.state["status"], "exhausted")

    def test_vault_no_effect_or_summary(self):
        self.setup_run("vault")
        self.checked()
        with self.assertRaises(ValueError):
            self.act("effect_intent", id="x", operation="submit", idempotency_key="one")
        self.finish()
        with self.assertRaises(ValueError):
            protocol.lessons(self.state, inspect_state(self.state))

    def test_stale_result_cannot_be_lesson(self):
        self.checked()
        self.finish()
        lesson = protocol.lessons(self.state, inspect_state(self.state))
        self.assertEqual(lesson["kind"], "candidate-only")
        self.assertNotIn(str(self.root), json.dumps(lesson))
        (self.root / "inventory.json").write_text("changed")
        with self.assertRaises(ValueError):
            protocol.lessons(self.state, inspect_state(self.state))

    def test_profile_typo(self):
        with self.assertRaises(ValueError):
            self.setup_run(historyy=True)

    def test_dependency_audit(self):
        self.contract["claims"][1]["requires"] = ["missing"]
        self.setup_run()
        self.checked()
        self.evidence(method="manual", result="fail")
        blocked = protocol.audit(self.state, inspect_state(self.state))["blocked_claims"]
        self.assertIn("missing", blocked["report@1"]["duplicates"])
        with self.assertRaises(ValueError):
            self.finish(evidence_refs=["missingcounts", "duplicatescounts"])

    def test_unknown_is_not_counterevidence(self):
        self.checked()
        self.finish(outcome="inconclusive", comparison=dict(observed="unknown", difference="Missing",
                    implications="Cannot interpret", next_test="Collect missing measurements"))
        self.assertEqual(self.state["decisions"][-1]["comparison"]["differs_from"], [])

    def test_failed_attempt_cannot_supply_second_method(self):
        self.setup_run("work")
        self.checked()
        self.act("execution_failure", diagnosis="Partial read")
        self.act("retry", repair="Reload")
        for claim in ("duplicates", "missing"):
            self.evidence(claim, "sort")
        with self.assertRaises(ValueError):
            self.finish()


if __name__ == "__main__":
    unittest.main()
