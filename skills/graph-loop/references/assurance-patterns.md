# Assurance Patterns

Select verification branches by the failure causes they test. Describe the method and source behind each result; repeated model opinions alone do not add observations.

| Domain | Example verification methods |
|---|---|
| Code | Requirement trace, tests, static analysis, security checks, adversarial inputs |
| Research | Claim-to-source coverage, source independence, date checks, contradiction search |
| Data | Schema checks, range checks, reconciliation, sampling, reproducibility |
| Creative deliverables | Brief fidelity, continuity, technical specifications, accessibility, deliberate aesthetic review |
| Operations | Preconditions, permission checks, idempotency, rollback readiness, readback |
| Architecture | Requirement coverage, invariant analysis, failure-mode analysis, interface consistency |

## Selection rules

1. Identify the cost of an incorrect result.
2. Identify distinct failure classes.
3. Assign a verification method to each failure class that could prevent the requested outcome or violate a constraint.
4. Remove branches that only duplicate the same method and context.
5. Select how the evidence results must be combined:
   - `all` when every check represents a required invariant;
   - `any` when independent methods can each prove the same condition;
   - `quorum` only when votes are meaningful and reviewer correlation is addressed.
6. Define what each failure changes:
   - `revise` when execution output is defective but the plan remains valid;
   - `replan` when the execution strategy is invalid;
   - `escalate` when authority, intent, or consequential ambiguity is unresolved;
   - `terminate` when continuing cannot satisfy the contract.

## Independence

Describe which dimensions of verification differ:

- evidence source;
- method or tool;
- failure hypothesis;
- model family or prompt context;
- access to the proposal rationale.

Different prompts or processes can still produce correlated errors. Identify the sources and methods used; concurrent reviewers alone do not establish independent verification.

## Adjudication

Adjudication must:

- reference the evaluated artifact version;
- map evidence to success criteria;
- preserve dissent or incompatible evidence;
- state the decision rule used;
- retain conflicting results rather than reporting agreement that the records do not show;
- emit a typed outcome and route.
