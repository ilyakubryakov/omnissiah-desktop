---
name: oninix-fleet-workflow
description: Use the Fleetwright harness on this computer. Use at the start of a task to find earlier decisions, when saving a decision or finding to the notes vault, when asking another agent for a review, or when checking agent usage.
---

# Fleetwright workflow

1. Start with `fleet-search query WORDS --no-save`. Read only the sections it returns (path and line).
2. Do the work. Treat old notes as evidence and check them against the live system.
3. Save confirmed decisions with the layout in `~/Vault/Templates/Decision.md`, and reusable findings in `~/Vault/Reference/`. Keep one map per project in `~/Vault/Projects/`. No secrets, no raw transcripts.
4. For a significant change ask the other agent to review it (`agent-review`), fix confirmed findings, rerun the tests, and stop after three cycles.
5. Before a large delegation run `agent-budget`. Use `agent-ledger usage --top 10` to see which sessions cost the most.
6. When blocked on a real decision use `agent-ask` with one question, then end the turn.

Commands and file locations: `/etc/oninix/agents/fleetwright.md`.
