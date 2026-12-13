# Using graph-loop in another setup

## Choose an integration

- **Skill-based agent:** Compare [the skill directory](../skills/graph-loop/SKILL.md) with any existing installation, then install the complete `skills/graph-loop` folder using the host’s mechanism. The UI metadata in `agents/openai.yaml` is optional.
- **Instruction-based agent:** Provide the instructions and references. Use the [manual procedure](../skills/graph-loop/references/protocol.md) for in-session review when Python is unavailable. Report manual checks separately from saved checkpoints.
- **Independent implementation:** Use the [standalone specification](../ARCHITECTURE.md) as the complete design input. It includes a synthetic example and acceptance tests.

## Verify the setup

From the installed skill directory, run `python -B -m unittest discover -s scripts` with Python 3.10 or later. Tests use temporary local directories.

Start with synthetic inputs. Keep credentials, private instructions and project data in their original environment. Checkpoints contain absolute paths and free text; use them only for local recovery.

For new checkpointed work, copy `assets/contract.json` and `assets/start.json` into the project workspace. Set the profile to the contents of a preset from `assets/profiles`. Set a project-specific scope and adapt the criteria, claims and predictions. Existing `eag-loop-1` checkpoints keep their original schema and actions.

## Copy a request

**Local research**

> Use graph-loop locally. Does a shorter instruction improve consistency, or is the difference caused by removing a conflicting sentence? Propose tests that separate those predictions using the supplied examples. No paid generation. Stop after the plan and tell me what data is missing.

**Work review**

> Use graph-loop with the work profile. Compare the supplied synthetic approved list [A, B, C] to the release list [A, C, C]. Check missing, duplicate and unexpected entries using two methods. Save a checkpoint only in approved scratch. Report discrepancies without changing the lists.

**Vault**

> Use graph-loop with the vault profile. Review only the supplied offline index and inventory copies. No network, sync, changes to source files or saved lessons. If they match, stop without proposing a rewrite. If private scratch is unavailable, do a manual check and state its limits.

**Delegated checks**

> Use graph-loop with the team profile. First propose which checks could run separately, what each worker would receive and what it would return. Return the plan for approval before delegation or file sharing. Keep one checkpoint owner.

## Customize without forking the skill

Use the same skill with different contracts. For a migration, compare counts and item identities, and check restoration independently. For research, specify competing explanations and observations that would separate them. For a one-line edit, skip the protocol.

If your host can only store text, use this handoff within the same approved scope:

~~~text
Objective and non-negotiable constraints:
Inputs and versions:
Current question and predicted observations:
Selected test, reason, budget remaining:
Claim | source location | method | result | limitations:
What differed from the prediction:
Pending external actions to reconcile:
Next decision and stopping condition:
~~~
