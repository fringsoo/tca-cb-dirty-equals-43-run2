# TCA collaboration protocol

## Roles

- **A (development Agent)** publishes a Claim, waits for approval, implements the change, and reports completion.
- **M (coordination Agent)** receives coordination tasks from C and recommends how conflicting or dependent work should proceed.
- **C (controller)** runs in TCA Server and is the only authority that stores Claim state and performs state transitions.
- **P (person)** supplies product goals and decides cases that cannot be resolved automatically.

A and M are external clients. Both communicate with C through MCP.

## A workflow

1. Start from the latest target branch and create `tca/claim/<agent-id>/<claim-id>`.
2. Commit `.tca/claim.yaml` on that branch with the goal, work branch, planned paths, exclusions, and dependencies.
3. Push the Claim branch so the GitHub webhook can notify C.
4. Call `wait_for_decision(project_id, claim_id)`.
5. Only when `allowed_actions` includes `start_execution`, call `start_execution` and begin implementation.
6. Create the declared work branch, implement and test the change, then commit and push it.
7. If the scope changes, stop out-of-scope work and submit a higher Claim version on the same Claim branch.
8. After the work branch is safely pushed, call `complete_claim(project_id, claim_id)`.

`completed` means the work branch is ready but not yet in the target branch. If a Decision requires incorporating another completed Claim, fetch and inspect its `work_branch` before editing. Stop and report when it cannot be integrated safely.

## M workflow

1. Continuously call `wait_for_coordination_task(project_id)`.
2. Review the Claim, `active_claims`, `completed_claims`, dependencies, prior decision, and read-only repository context.
3. Overlap with active work requires `waiting`. Overlap only with completed work requires `approved_with_constraints` that names the work branch to incorporate, or `needs_human` when integration is ambiguous.
4. Submit the decision through `submit_coordination_decision`, then continue waiting.

M cannot move a Claim directly to `executing`, `completed`, or `integrated`, and M must not modify business code.

## Integration

After completed work is merged into the target branch, the person, integration Agent, or CI responsible for that merge calls `integrate_claim(project_id, claim_id)`. Only `integrated` work is removed from later coordination context.

## Identity and branches

The runtime identity of a Claim is `(project_id, claim_id)`. GitHub Claim branches use `tca/claim/<agent-id>/<claim-id>`.

The branch `agent-id` must equal the Claim `author`; the branch `claim-id` must equal the Claim `claim_id`. Each user request gets a new Claim ID. A revised scope reuses the same Claim ID and increments `version`.

`TCA_AGENT_ID` is stable per A workspace. Work branches use `feature/<agent-id>/<claim-id>`.

## Credentials

The repository stores only the MCP URL and token environment variable name. The shared `TCA_API_TOKEN` belongs in the MCP client's machine-level environment or secret store. Never commit it, paste it into prompts, or print it in logs.

Each A workspace creates an untracked `.env` containing only its identity:

```text
TCA_AGENT_ID=agent-a1
```

M uses the same machine-level token but does not need `TCA_AGENT_ID`.
