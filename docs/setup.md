# Using graph-loop in another setup

## Install once per environment

1. Unpack the skill-only archive into a new staging folder. The project archive contains the same directory under skills/. Inspect graph-loop/SKILL.md and its references before enabling it. Compare hashes if supplied.
2. For an agent that loads skills, install the entire graph-loop directory using that host's approved mechanism. Do not overwrite an existing installation without comparing it. For a plain instruction-based agent, point it at [SKILL.md](../skills/graph-loop/SKILL.md) and make the references available. The agents/openai.yaml file is optional UI metadata; no provider API is required.
3. If Python is allowed, from the installed graph-loop directory run `python -B -m unittest discover -s scripts`. These checks use disposable local scratch. Without Python, use the [manual procedure](../skills/graph-loop/references/protocol.md) in the same session. Do not represent a manual review as a saved checkpoint.
4. Keep data within its approved environment. Begin with synthetic inputs. Never include organizational credentials, private instructions or data in a shared profile. Checkpoints contain absolute paths and free text; they are for local recovery only.
5. For new checkpointed work, copy assets/contract.json and assets/start.json into approved scratch. Replace the profile object with the contents of a preset from assets/profiles. Change its scope to a project-specific label. Adapt the criteria, claims and predictions to the task. Existing eag-loop-1 checkpoints still use their original actions. Do not edit the schema version to migrate one.

## Copy a request

**Local research**

> Use graph-loop locally. Does a shorter instruction improve consistency, or is the difference caused by removing a conflicting sentence? Propose tests that separate those predictions using the supplied examples. No paid generation. Stop after the plan and tell me what data is missing.

**Work review**

> Use graph-loop with the work profile. Compare the supplied synthetic approved list [A, B, C] to the release list [A, C, C]. Check missing, duplicate and unexpected entries using two methods. Save a checkpoint only in approved scratch. Report discrepancies without changing the lists.

**Vault**

> Use graph-loop with the vault profile. Review only the supplied offline index and inventory copies. No network, sync, changes to source files or saved lessons. If they match, stop without proposing a rewrite. If private scratch is unavailable, do a manual check and state its limits.

**Delegated checks**

> Use graph-loop with the team profile. First propose which checks could run separately, what each worker would receive and what it would return. Do not launch workers or share files until authorized. Keep one checkpoint owner.

## Customize without forking the skill

Use the same skill with different contracts. For creative review, split continuity, timing and brief fidelity into claims. For a migration, compare counts and item identities, and check restoration independently. For research, specify competing explanations and observations that would separate them. For a one-line edit, skip the protocol.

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
