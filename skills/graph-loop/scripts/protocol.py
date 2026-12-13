"""graph-loop/2: declared constraints, experiment selection and evidence routing."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction


def check(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def fields(row, *keys):
    check(isinstance(row, dict) and all(text(row.get(k)) for k in keys),
          "Expected non-empty fields: " + ", ".join(keys))


def unique(items, label, empty=False):
    check(isinstance(items, list) and (items or empty) and all(text(i) for i in items)
          and len(set(items)) == len(items), f"Expected unique {label} strings")
    return set(items)


def validate(contract):
    profile = contract.get("profile")
    fields(profile, "name", "scope")
    check(set(profile) == {"name", "scope", "units", "effects", "methods", "workers", "history"},
          "Unknown or missing profile setting")
    for key in ("units", "workers", "methods"):
        check(type(profile[key]) is int and profile[key] > 0, f"Invalid profile {key}")
    for key in ("effects", "history"):
        check(type(profile[key]) is bool, f"Invalid profile {key}")
    criteria = {c["id"] for c in contract["criteria"]}
    claims = contract.get("claims")
    check(isinstance(claims, list) and claims, "Declare claims before starting")
    seen, covered = set(), set()
    for claim in claims:
        fields(claim, "id", "criterion_id", "statement")
        check(claim["id"] not in seen and claim["criterion_id"] in criteria,
              "Duplicate claim or unknown criterion")
        check(unique(claim.get("requires", []), "prerequisite", True) <= seen,
              "Declare prerequisite claims first")
        seen.add(claim["id"])
        covered.add(claim["criterion_id"])
    check(covered == criteria, "Every criterion needs a claim")


def select(state, candidates):
    """Prefer more separated pairs per reserved unit, then cheaper, then input order."""
    profile = state["contract"]["profile"]
    remaining = profile["units"] - state["units_used"]
    check(isinstance(candidates, list) and candidates, "Supply candidate probes")
    ids, options, hypotheses = set(), [], None
    for probe in candidates:
        fields(probe, "id", "test")
        check(probe["id"] not in ids, "Duplicate probe")
        ids.add(probe["id"])
        units = probe.get("units")
        workers = probe.get("workers", 1)
        check(type(units) is int and units > 0 and type(workers) is int and workers > 0,
              "Positive integer units and workers required")
        predictions = probe.get("predictions")
        check(isinstance(predictions, dict) and predictions and
              all(text(k) and text(v) for k, v in predictions.items()), "Map explanations to outcomes")
        if hypotheses is None:
            hypotheses = set(predictions)
        check(set(predictions) == hypotheses, "Compare the same explanations across probes")
        counts = Counter(predictions.values())
        pairs = sum(n * (len(predictions) - n) for n in counts.values()) // 2
        if units <= remaining and workers <= profile["workers"]:
            options.append((Fraction(pairs, units), -units, probe))
    check(options, "No feasible probe within remaining units and worker ceiling")
    return max(options, key=lambda entry: entry[:2])[2]


def reserve(state, probe):
    check(state["units_used"] + probe["units"] <= state["contract"]["profile"]["units"],
          "Insufficient units for attempt")
    state["units_used"] += probe["units"]


def plan(state, action, batch):
    candidates = action.get("probes")
    probe = select(state, candidates)
    labels = unique([branch.get("label") for branch in batch["possible_outcomes"]], "outcome")
    for branch in batch["possible_outcomes"]:
        if "usable" in branch:
            check(type(branch["usable"]) is bool, "Outcome usable must be a boolean")
            check(branch["label"] != "unknown" or not branch["usable"], "Unknown is always unresolved")
    check(set(probe["predictions"].values()) <= labels, "Expected outcome label not declared")
    check(action.get("selected") == probe["id"], "Use recommend to select a feasible probe")
    if batch.get("hypothesis") is not None:
        check(batch["hypothesis"] in probe["predictions"], "Include the primary hypothesis in predictions")
    reserve(state, probe)
    batch["probe"] = probe
    batch["checks"] = []


def link(state, batch, action, evidence):
    fields(action, "claim_id", "source_ref", "method_id", "locator")
    claim = next((c for c in state["contract"]["claims"] if c["id"] == action["claim_id"]), None)
    check(claim and claim["criterion_id"] == action["criterion_id"], "Claim/criterion mismatch")
    target = state["artifacts"][action["artifact_ref"]]
    check(set(batch["input_refs"]) <= set(target["depends_on"]), "Missing active input dependency")
    check(action["source_ref"] in target["depends_on"], "Source must be a declared direct dependency")
    evidence.update({k: action[k] for k in ("claim_id", "source_ref", "method_id", "locator")})
    evidence["batch_id"] = batch["id"]
    evidence["attempt"] = batch["attempts"]
    batch["checks"].append(action["id"])


def current_passes(state, batch, refs):
    """Caller checks freshness. Eligibility is narrower than visible history."""
    return {ref for ref in set(refs).intersection(batch["checks"])
            if ref not in state["superseded"] and state["evidence"][ref]["result"] == "pass"
            and state["evidence"][ref]["batch_id"] == batch["id"]
            and state["evidence"][ref]["attempt"] == batch["attempts"]}


def enough_methods(state, refs):
    checks = [state["evidence"][ref] for ref in refs]
    return min(len({e["method_id"] for e in checks}),
               len({e["receipt"]["sha256"] for e in checks})) >= state["contract"]["profile"]["methods"]


def reconcile(state, batch, action, historical):
    result = action.get("comparison")
    fields(result, "observed", "difference", "implications", "next_test")
    branches = {item["label"]: item for item in batch["possible_outcomes"]}
    observed = result["observed"]
    check(observed in branches, "Observation must identify a declared branch")
    refs = action["evidence_refs"]
    if action["outcome"] in {"continue", "revise", "complete"}:
        check(batch["status"] == "running" and set(refs) & set(batch["checks"]),
              "Need current-batch evidence from successful execution")
    selected = batch["probe"]
    # Unpredicted branches need an explicit signal to distinguish a real surprise
    # from a missing measurement. Report verification is a separate question.
    measured = branches[observed].get("usable", observed in selected["predictions"].values())
    usable = (batch["status"] == "running" and
              bool((set(refs) - set(historical)) & set(batch["checks"])) and
              observed != "unknown" and measured is True)
    expected = selected["predictions"] if usable else {}
    comparison = dict(result, probe=selected["id"], prediction=batch["prediction"], usable=usable,
                      consistent_with=[h for h, v in expected.items() if v == observed],
                      differs_from=[h for h, v in expected.items() if v != observed],
                      historical_only=bool(refs) and set(refs) == set(historical))
    if action["outcome"] == "complete":
        artifact = action["artifact_ref"]
        eligible = current_passes(state, batch, refs)
        for claim in state["contract"]["claims"]:
            checks = [ref for ref in eligible
                      if state["evidence"][ref]["artifact_ref"] == artifact
                      and state["evidence"][ref]["claim_id"] == claim["id"]]
            check(checks, "Missing current check: " + claim["id"])
            check(enough_methods(state, checks),
                  "Not enough distinct methods and receipt contents: " + claim["id"])
    batch["comparison"] = comparison


def audit(state, status):
    """Local view for review. No file paths; free text can still be sensitive."""
    eligible = set()
    if state["status"] == "complete":
        decision = state["decisions"][-1]
        eligible = current_passes(state, state["batches"][decision["batch_id"]], decision["evidence_refs"])
    elif state["status"] == "running":
        batch = state["batches"][state["active_batch"]]
        if batch["status"] == "running":
            eligible = current_passes(state, batch, batch["checks"])
    eligible.difference_update(status["stale_evidence"])
    rows = []
    for key, item in state["evidence"].items():
        status_label = ("superseded" if key in state["superseded"] else
                        "stale" if key in status["stale_evidence"] else item["result"])
        rows.append(dict(id=key, claim=item["claim_id"], artifact=item["artifact_ref"],
                         source=item["source_ref"], locator=item["locator"], method=item["method_id"],
                         batch=item["batch_id"], attempt=item["attempt"], eligible=key in eligible,
                         status=status_label, result=item["result"],
                         summary=item["summary"], receipt=item["receipt"]["sha256"]))
    dependencies = {}
    for artifact in sorted({r["artifact"] for r in rows}):
        blocked = {}
        for claim in state["contract"]["claims"]:
            cid = claim["id"]
            checks = [r for r in rows if r["artifact"] == artifact and r["claim"] == cid
                      and r["status"] != "superseded"]
            causes = [ref for ref in claim.get("requires", []) if ref in blocked]
            if any(r["status"] != "pass" for r in checks):
                causes.append("contrary, inconclusive or stale check")
            if not enough_methods(state, [r["id"] for r in checks if r["eligible"]]):
                causes.append("missing checks")
            if causes:
                blocked[cid] = causes
        dependencies[artifact] = blocked
    return {"run_id": status["run_id"], "revision": state["revision"],
            "scope": state["contract"]["profile"]["scope"], "status": status["status"],
            "next_action_kind": status["next_action_kind"], "claims": state["contract"]["claims"],
            "checks": rows, "blocked_claims": dependencies, "assessments": state["decisions"],
            "probes": [{"batch": key, "selected": batch["probe"],
                        "comparison": batch.get("comparison")} for key, batch in state["batches"].items()]}


def lessons(state, status):
    check(state["contract"]["profile"]["history"], "Profile disables lesson summaries")
    check(state["status"] == "complete" and status["next_action_kind"] == "finished",
          "Only summarize fresh completed results")
    decision = state["decisions"][-1]
    return {"kind": "candidate-only", "scope": state["contract"]["profile"]["scope"],
            "source": state["contract_hash"], "run_id": status["run_id"],
            "observations": decision["observations"], "interpretation": decision["interpretation"],
            "limits": decision["limits"], "next_test": decision["comparison"]["next_test"],
            "evidence": decision["evidence_refs"]}
