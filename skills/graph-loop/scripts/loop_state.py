#!/usr/bin/env python3
"""Local batch/checkpoint controller. Never executes tools or external effects."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import protocol


TERMINAL = {"complete", "inconclusive", "exhausted", "boundary"}
OUTCOMES = TERMINAL | {"continue", "revise", "replan"}
PROGRESS = {"none", "criterion_met", "uncertainty_reduced", "hypothesis_ruled_out", "failure_reproduced", "repair"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def fields(value, names):
    require(isinstance(value, dict), "Expected an object")
    for name in names:
        require(nonempty(value.get(name)), f"Missing non-empty field: {name}")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot(state, filename):
    require(nonempty(filename), "File path must be a non-empty string")
    root = Path(state["workspace"]).resolve()
    path = (root / filename).resolve()
    require(path.is_relative_to(root), "Receipt/artifact path must stay inside the run workspace")
    require(path.is_file(), f"File does not exist: {path}")
    return {"path": str(path), "sha256": file_digest(path)}


def fresh_file(record):
    path = Path(record["path"])
    return path.is_file() and file_digest(path) == record["sha256"]


def stale_artifacts(state):
    stale = set(state["invalidated"])
    stale.update(ref for ref, item in state["artifacts"].items() if not fresh_file(item))
    while True:
        added = {ref for ref, item in state["artifacts"].items() if set(item["depends_on"]) & stale}
        if added <= stale:
            return stale
        stale.update(added)


def check_refs(state, refs, *, allow_empty=True, stale=None):
    require(isinstance(refs, list) and all(nonempty(r) for r in refs), "References must be a list of strings")
    require(len(refs) == len(set(refs)), "Duplicate reference")
    require(allow_empty or bool(refs), "At least one reference is required")
    if stale is None:
        stale = stale_artifacts(state)
    for ref in refs:
        require(ref in state["artifacts"], f"Unknown artifact: {ref}")
        require(ref not in stale, f"Stale or invalidated artifact: {ref}")


def check_batch_files(state, batch, stale=None):
    check_refs(state, batch["input_refs"], stale=stale)
    if "graph" in batch:
        require(fresh_file(batch["graph"]), "Graph changed; assess a replan")


def usable_evidence(state, evidence_id, stale=None):
    require(evidence_id in state["evidence"], f"Unknown evidence: {evidence_id}")
    item = state["evidence"][evidence_id]
    require(evidence_id not in state["superseded"], f"Superseded evidence: {evidence_id}")
    check_refs(state, [item["artifact_ref"]], stale=stale)
    require(fresh_file(item["receipt"]), f"Changed or missing evidence receipt: {evidence_id}")
    return item


def pending_effects(state):
    return [key for key, value in state["effects"].items() if value["status"] == "pending"]


def unsettled_effects(state):
    return [key for key, value in state["effects"].items()
            if value["status"] == "pending" or not fresh_file(value["receipt"])]


def active(state):
    require(state["active_batch"] is not None, "No active batch")
    return state["batches"][state["active_batch"]]


def new_state(contract, workspace):
    fields(contract, ["run_id", "mode", "objective", "authorization_basis"])
    require(contract["mode"] in {"research", "delivery", "mixed"}, "Invalid mode")
    require(isinstance(contract.get("constraints"), list), "constraints must be a list")
    criteria = contract.get("criteria")
    require(isinstance(criteria, list) and criteria, "At least one completion criterion required")
    for criterion in criteria:
        fields(criterion, ["id", "statement", "verification"])
    require(len({c["id"] for c in criteria}) == len(criteria), "Duplicate criterion id")
    limits = contract.get("limits", {})
    require(isinstance(limits, dict), "limits must be an object")
    for name in ("max_batches", "max_attempts_per_batch", "max_stalled_batches"):
        require(type(limits.get(name)) is int and limits[name] > 0, f"{name} must be a positive integer")
    require(Path(workspace).is_dir(), "Workspace must already exist")
    version = contract.get("protocol", "eag-loop-1")
    require(version in {"eag-loop-1", "graph-loop/2"}, "Unknown protocol")
    if version == "graph-loop/2":
        protocol.validate(contract)
    else:
        require("profile" not in contract and "claims" not in contract, "Specify protocol graph-loop/2")
    return {
        "schema_version": version, "revision": 0,
        **({"units_used": 0} if version == "graph-loop/2" else {}),
        "workspace": str(Path(workspace).resolve()), "contract": copy.deepcopy(contract),
        "contract_hash": digest(contract), "status": "ready", "active_batch": None,
        "batches": {}, "artifacts": {}, "invalidated": {}, "evidence": {},
        "superseded": {}, "effects": {}, "decisions": [], "events": [],
        "plans": [{"version": 1, "reason": "Initial contract", "invalidates": []}],
        "stalled_batches": 0, "needs_replan": False,
    }


def is_v2(state):
    version = state.get("schema_version")
    require(version in {"eag-loop-1", "graph-loop/2"} and
            version == state["contract"].get("protocol", "eag-loop-1"), "Unsupported checkpoint version")
    return version == "graph-loop/2"


def transition(original, action):
    require(isinstance(action, dict), "Action must be an object")
    v2 = is_v2(original)
    require(original["contract_hash"] == digest(original["contract"]), "Contract changed; start a linked run for a changed finish line")
    require(type(action.get("expected_revision")) is int and action["expected_revision"] == original["revision"], "Revision mismatch; inspect current state before retrying")
    state = copy.deepcopy(original)
    kind = action.get("type")
    require(state["status"] not in TERMINAL, "Run has terminated; start a linked run to continue")
    limits = state["contract"]["limits"]
    if v2:
        profile = state["contract"]["profile"]

    if kind == "start_batch":
        require(state["active_batch"] is None, "Finish or stop the active batch first")
        require(not state["needs_replan"], "Record the changed plan before starting another batch")
        require(not unsettled_effects(state), "Reconcile pending effects or changed receipts before new work")
        require(len(state["batches"]) < limits["max_batches"], "Batch budget exhausted")
        require(state["stalled_batches"] < limits["max_stalled_batches"], "Progress budget exhausted")
        fields(action, ["id", "question", "prediction", "why_now"])
        require(action["id"] not in state["batches"], "Batch id already exists")
        if state["contract"]["mode"] in {"research", "mixed"}:
            fields(action, ["hypothesis"])
        branches = action.get("possible_outcomes")
        require(isinstance(branches, list) and len(branches) >= 2, "Declare at least two possible outcomes before work")
        for branch in branches:
            fields(branch, ["observation", "next_action"])
        inputs = action.get("input_refs", [])
        check_refs(state, inputs)
        batch = {key: copy.deepcopy(action[key]) for key in ("id", "question", "prediction", "why_now", "possible_outcomes")}
        batch.update(hypothesis=action.get("hypothesis"), input_refs=inputs, attempts=1, status="running", plan_version=state["plans"][-1]["version"])
        if action.get("graph_path"):
            batch["graph"] = snapshot(state, action["graph_path"])
        if v2:
            protocol.plan(state, copy.deepcopy(action), batch)
        state["batches"][action["id"]] = batch
        state.update(active_batch=action["id"], status="running")

    elif kind == "execution_failure":
        batch = active(state)
        require(batch["status"] == "running", "Batch is not running")
        fields(action, ["diagnosis"])
        batch.update(status="repair_needed", diagnosis=action["diagnosis"])

    elif kind == "retry":
        batch = active(state)
        require(batch["status"] == "repair_needed", "Retry requires a diagnosed execution failure")
        require(not unsettled_effects(state), "Reconcile pending effects or changed receipts before retry")
        require(batch["attempts"] < limits["max_attempts_per_batch"], "Attempt budget exhausted; stop or assess a replan")
        fields(action, ["repair"])
        check_batch_files(state, batch)
        if v2:
            protocol.reserve(state, batch["probe"])
            batch["checks"] = []
        batch.update(status="running", attempts=batch["attempts"] + 1, repair=action["repair"])

    elif kind == "register_artifact":
        fields(action, ["ref", "path"])
        ref = action["ref"]
        parts = ref.rsplit("@", 1)
        require(len(parts) == 2 and bool(parts[0]) and parts[1].isdigit() and int(parts[1]) > 0, "Use artifact_id@positive_version")
        require(ref not in state["artifacts"], "Artifact reference is immutable; register a new version")
        deps = action.get("depends_on", [])
        check_refs(state, deps)
        if state["active_batch"] is not None:
            batch = active(state)
            require(set(batch["input_refs"]) <= set(deps), "Batch outputs must depend on all declared batch inputs")
        state["artifacts"][ref] = {**snapshot(state, action["path"]), "depends_on": deps, "batch_id": state["active_batch"]}

    elif kind == "record_evidence":
        fields(action, ["id", "artifact_ref", "criterion_id", "method", "summary", "receipt_path"])
        require(action["id"] not in state["evidence"], "Evidence id already exists")
        require(action["criterion_id"] in {c["id"] for c in state["contract"]["criteria"]}, "Unknown criterion")
        require(action.get("result") in {"pass", "fail", "inconclusive"}, "Invalid evidence result")
        check_refs(state, [action["artifact_ref"]])
        state["evidence"][action["id"]] = {key: action[key] for key in ("artifact_ref", "criterion_id", "method", "summary", "result")}
        state["evidence"][action["id"]]["receipt"] = snapshot(state, action["receipt_path"])
        if v2:
            batch = active(state)
            require(batch["status"] == "running", "Repair execution before checking results")
            protocol.link(state, batch, action, state["evidence"][action["id"]])

    elif kind == "supersede_evidence":
        fields(action, ["old_id", "new_id", "reason"])
        require(action["old_id"] != action["new_id"], "Cannot supersede evidence with itself")
        old = state["evidence"].get(action["old_id"])
        require(old is not None and action["old_id"] not in state["superseded"], "Unknown or already superseded evidence")
        new = usable_evidence(state, action["new_id"])
        if v2:
            require(old["claim_id"] == new["claim_id"], "Replacement must check the same claim")
        require((old["criterion_id"], old["artifact_ref"]) == (new["criterion_id"], new["artifact_ref"]), "Replacement must evaluate the same criterion and artifact")
        state["superseded"][action["old_id"]] = {"replacement": action["new_id"], "reason": action["reason"]}

    elif kind == "effect_intent":
        if v2:
            require(profile["effects"], "Profile forbids external effects")
            require(not unsettled_effects(state), "Reconcile outstanding effects first")
        batch = active(state)
        require(batch["status"] == "running", "Batch is not running")
        check_batch_files(state, batch)
        fields(action, ["id", "operation", "idempotency_key"])
        require(action["id"] not in state["effects"], "Effect id already exists")
        require(not any(e["idempotency_key"] == action["idempotency_key"] for e in state["effects"].values()), "Idempotency key already recorded; reconcile instead of repeating")
        state["effects"][action["id"]] = {key: action[key] for key in ("operation", "idempotency_key")}
        state["effects"][action["id"]].update(status="pending", batch_id=state["active_batch"])

    elif kind == "reconcile_effect":
        fields(action, ["id", "receipt_path"])
        effect = state["effects"].get(action["id"])
        require(effect is not None and (effect["status"] == "pending" or not fresh_file(effect["receipt"])), "Only pending effects or changed receipts can be reconciled")
        require(action.get("result") in {"confirmed", "not_performed"}, "Uncertain effects must remain pending")
        effect.update(status=action["result"], receipt=snapshot(state, action["receipt_path"]))

    elif kind == "replan":
        require(state["active_batch"] is None, "Assess the batch before replanning")
        fields(action, ["reason", "plan"])
        invalidates = action.get("invalidates")
        require(isinstance(invalidates, list) and all(isinstance(r, str) and r in state["artifacts"] for r in invalidates), "invalidates must list known artifacts (may be empty for a reorder)")
        require(not unsettled_effects(state), "Reconcile effects before replanning")
        for ref in invalidates:
            state["invalidated"][ref] = action["reason"]
        state["plans"].append({"version": state["plans"][-1]["version"] + 1, "reason": action["reason"], "plan": action["plan"], "invalidates": invalidates})
        state["needs_replan"] = False

    elif kind == "assess":
        batch = active(state)
        fields(action, ["observations", "interpretation", "recommendation", "limits", "change_summary"])
        outcome = action.get("outcome")
        require(outcome in OUTCOMES, "Unknown decision outcome")
        require(not unsettled_effects(state), "Reconcile pending effects or changed receipts before assessment (or stop with unresolved effects)")
        refs = action.get("evidence_refs")
        require(isinstance(refs, list) and all(nonempty(r) for r in refs), "Assessment requires evidence references")
        require(len(refs) == len(set(refs)), "Duplicate evidence reference")
        stale = stale_artifacts(state)
        drift = None
        if not refs:
            changed_inputs = sorted(set(batch["input_refs"]) & stale)
            changed_graph = "graph" in batch and not fresh_file(batch["graph"])
            require(outcome == "replan" and (changed_inputs or changed_graph),
                    "Assessment requires evidence references unless replanning after verified drift")
            drift = {"inputs": changed_inputs, "graph_changed": changed_graph}
        evidence = []
        historical = []
        for ref in refs:
            if outcome in {"replan", "inconclusive", "exhausted", "boundary"}:
                require(ref in state["evidence"], f"Unknown evidence: {ref}")
                try:
                    item = usable_evidence(state, ref, stale)
                except ValueError:
                    item = state["evidence"][ref]
                    historical.append(ref)
            else:
                item = usable_evidence(state, ref, stale)
            evidence.append(item)
        if outcome in {"continue", "revise", "complete"}:
            check_batch_files(state, batch, stale)
        progress = action.get("progress", {})
        fields(progress, ["kind", "detail"])
        require(progress["kind"] in PROGRESS, "Unknown progress kind")
        require(not drift or progress["kind"] == "none", "Drift alone does not demonstrate progress")
        if outcome == "complete":
            require(batch["status"] == "running", "Execution failure cannot count as completion")
            fields(action, ["artifact_ref"])
            check_refs(state, [action["artifact_ref"]], stale=stale)
            artifact = action["artifact_ref"]
            needed = {c["id"] for c in state["contract"]["criteria"]}
            covered = {e["criterion_id"] for e in evidence if e["artifact_ref"] == artifact and e["result"] == "pass"}
            require(needed <= covered, f"Completion lacks passing evidence: {sorted(needed - covered)}")
            for eid, item in state["evidence"].items():
                if item["artifact_ref"] == artifact and eid not in state["superseded"]:
                    if eid not in refs:
                        usable_evidence(state, eid, stale)
                    require(item["result"] == "pass", "Unresolved contrary or inconclusive evidence prevents completion")
        if v2:
            protocol.reconcile(state, batch, action, historical)
        state["stalled_batches"] = state["stalled_batches"] + 1 if progress["kind"] == "none" else 0
        effective = outcome
        if outcome not in TERMINAL and (len(state["batches"]) >= limits["max_batches"] or state["stalled_batches"] >= limits["max_stalled_batches"]):
            effective = "exhausted"
        decision = {key: copy.deepcopy(action[key]) for key in ("observations", "interpretation", "recommendation", "limits", "change_summary", "evidence_refs", "progress")}
        decision.update(requested_outcome=outcome, outcome=effective, batch_id=state["active_batch"], historical_evidence_refs=historical)
        if drift:
            decision["drift"] = drift
        if "artifact_ref" in action:
            decision["artifact_ref"] = action["artifact_ref"]
        if v2:
            if effective not in TERMINAL and state["units_used"] >= profile["units"]:
                effective = decision["outcome"] = "exhausted"
            decision["comparison"] = batch["comparison"]
        state["decisions"].append(decision)
        batch["status"] = "assessed"
        state.update(active_batch=None, status=effective if effective in TERMINAL else "ready", needs_replan=effective == "replan")

    elif kind == "stop":
        require(action.get("outcome") in TERMINAL - {"complete"}, "Use assessment with evidence to complete")
        fields(action, ["reason"])
        state["status"] = action["outcome"]
        state["decisions"].append({"outcome": action["outcome"], "reason": action["reason"], "unsettled_effects": unsettled_effects(state)})
    else:
        raise ValueError(f"Unknown action type: {kind}")

    state["revision"] += 1
    state["events"].append({"revision": state["revision"], "timestamp": datetime.now(timezone.utc).isoformat(), "action": copy.deepcopy(action)})
    return state


def inspect_state(state):
    v2 = is_v2(state)
    require(state["contract_hash"] == digest(state["contract"]), "Contract changed")
    stale = stale_artifacts(state)
    graph_changed = state["active_batch"] is not None and "graph" in active(state) and not fresh_file(active(state)["graph"])
    stale_evidence = []
    for ref in state["evidence"]:
        if ref in state["superseded"]:
            continue
        try:
            usable_evidence(state, ref, stale)
        except ValueError:
            stale_evidence.append(ref)
    unsettled = unsettled_effects(state)
    if state["status"] in TERMINAL:
        last = state["decisions"][-1] if state["decisions"] else {}
        if unsettled:
            next_kind = "handoff_effects"
            next_action = "Run ended with unsettled effects. Preserve this checkpoint and reconcile actual service state in a linked handoff; do not replay uncertain operations or reopen this run."
        elif state["status"] == "complete" and (last.get("artifact_ref") in stale or set(last.get("evidence_refs", [])) & set(stale_evidence)):
            next_kind = "reverify_result"
            next_action = "Run completed, but its accepted result or supporting evidence changed. Report the drift and use a new linked run for re-verification; this run cannot be reopened."
        else:
            next_kind = "finished"
            next_action = "Run has ended. Report the recorded outcome and limitations; no further transition is allowed. Start a linked run only if new work is justified."
    elif unsettled:
        next_kind = "reconcile_effects"
        next_action = "Read back actual service state and reconcile pending effects or changed receipts before retrying work. No external action is replayed automatically."
    elif state["needs_replan"]:
        next_kind = "replan"
        next_action = "Record the changed plan and invalidate affected artifacts before starting the next batch."
    elif state["active_batch"] is not None:
        batch = active(state)
        if graph_changed or set(batch["input_refs"]) & stale:
            next_kind = "assess_replan"
            next_action = "Inputs or graph changed. Assess a replan with historical checks, or use empty evidence_refs and progress kind none for verified drift. You can also stop."
        elif batch["status"] == "repair_needed":
            next_kind = "repair_or_stop"
            next_action = "Diagnose the recorded execution failure and retry within the attempt budget, assess a replan, or stop with the unresolved failure."
        else:
            next_kind = "resume_batch"
            next_action = "Inspect actual work against the active batch's committed prediction and inputs, then record usable results or a diagnosed execution failure."
    elif len(state["batches"]) >= state["contract"]["limits"]["max_batches"] or state["stalled_batches"] >= state["contract"]["limits"]["max_stalled_batches"]:
        next_kind = "stop_exhausted"
        next_action = "The batch or progress budget is exhausted. Stop with the available evidence and unresolved questions."
    else:
        next_kind = "choose_batch"
        next_action = "Choose the next justified batch within remaining limits and commit its prediction and input references before work."
    extra = {}
    if v2:
        profile = state["contract"]["profile"]
        remaining = profile["units"] - state["units_used"]
        extra.update(units_left=remaining, profile=profile["name"], scope=profile["scope"])
        if next_kind == "repair_or_stop" and (remaining < active(state)["probe"]["units"] or
                                              active(state)["attempts"] >= state["contract"]["limits"]["max_attempts_per_batch"]):
            next_action = "Retry unavailable. Assess a replan with existing evidence or stop."
    return {**extra, "run_id": state["contract"]["run_id"], "revision": state["revision"], "status": state["status"],
            "active_batch": state["active_batch"], "batches_used": len(state["batches"]), "limits": state["contract"]["limits"],
            "stale_artifacts": sorted(stale), "stale_evidence": stale_evidence, "pending_effects": pending_effects(state), "unsettled_effects": unsettled, "active_graph_changed": graph_changed,
            "needs_replan": state["needs_replan"], "next_action_kind": next_kind, "next_action": next_action}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save_locked(path, operation):
    """One atomic checkpoint contains state and append-only event history."""
    path = Path(path).resolve()
    lock = path.with_suffix(path.suffix + ".lock")
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temporary = None
    try:
        os.write(descriptor, str(os.getpid()).encode())
        result = operation(read_json(path) if path.exists() else None)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return result
    finally:
        os.close(descriptor)
        lock.unlink()
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("state")
    init.add_argument("--contract", required=True)
    init.add_argument("--workspace", required=True)
    apply = sub.add_parser("apply")
    apply.add_argument("state")
    apply.add_argument("--action", required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("state")
    for name in ("audit", "lesson", "recommend"):
        command = sub.add_parser(name)
        command.add_argument("state")
        if name == "recommend":
            command.add_argument("--probes", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            def initialize(existing):
                require(existing is None, "State already exists; use inspect")
                return new_state(read_json(args.contract), args.workspace)
            result = save_locked(args.state, initialize)
        elif args.command == "apply":
            def update(existing):
                require(existing is not None, "State does not exist")
                return transition(existing, read_json(args.action))
            result = save_locked(args.state, update)
        else:
            result = read_json(args.state)
        summary = inspect_state(result)
        if args.command in ("audit", "lesson", "recommend"):
            require(is_v2(result), "This view requires graph-loop/2")
            if args.command == "recommend":
                require(summary["next_action_kind"] == "choose_batch", "Not ready for a batch")
                summary = protocol.select(result, read_json(args.probes))
            elif args.command == "audit":
                summary = protocol.audit(result, summary)
            else:
                summary = protocol.lessons(result, summary)
        print(json.dumps(summary, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
