---
name: oninix-fleet-workflow
description: Use the Fleetwright harness on this computer. Use at the start of a task to find earlier decisions, when saving a decision or finding to the notes vault, when asking another agent for a review, or when checking agent usage.
---

# Fleetwright workflow

The notes vault is the folder from the Fleetwright config (`/etc/oninix/agents/fleetwright.md` says where to look). Below, VAULT means that folder.

1. Start with `fleet-search query WORDS --no-save`. Read only the sections it returns (path and line).
2. Do the work. Treat old notes as evidence and check them against the live system.
3. Save confirmed decisions with the layout in `VAULT/Templates/Decision.md`, and reusable findings in `VAULT/Reference/`. Keep one map per project in `VAULT/Projects/`. No secrets, no raw transcripts.
4. For a significant change a second agent can review it (`agent-review`). Before sending a diff or notes to another provider, check that the owner allowed that provider for that material. If unsure, ask. Fix confirmed findings, rerun the tests, and stop after three cycles.
5. `agent-ledger usage --top 10` shows which sessions cost the most. `agent-budget` needs its sources configured in the Fleetwright config; without them it reports only what it can see.
6. When blocked on a real decision, ask the owner in the current conversation. Use `agent-ask` only if a delivery channel is configured (see its documentation); without one, the question is stored but nobody is notified.

Commands and file locations: `/etc/oninix/agents/fleetwright.md`.
