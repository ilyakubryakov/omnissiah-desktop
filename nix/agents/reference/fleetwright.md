# Fleetwright on this system

Fleetwright is the agent harness installed with `oninix.agents.enable`. Its documentation is in `/run/current-system/sw/share/fleetwright/docs` and at https://github.com/ilyakubryakov/fleetwright.

## Where things are

- Notes: `~/Vault` (starter structure: `Reference/`, `Projects/`, `Templates/`). The folder is `oninix.agents.vaultPath`.
- Config: `~/.config/fleetwright/config.toml`. Created once, never overwritten.
- State (ledger, search index): `~/.local/state/fleetwright`.
- Hourly user timers `fleetwright-ledger` and `fleetwright-search` import transcripts and refresh the index. They wait while Game mode is on.

## Commands

| Command | Use |
|---|---|
| `agent` | Start or reattach an agent for the current project in tmux. `agent --list`, `agent --set codex`, `agent --new`. |
| `fleet-search query WORDS --no-save` | Ranked sections from notes and projects. Read the returned path and line, not the whole file. `fleet-search index` refreshes. |
| `agent-ledger usage --by entry` | Token use per session. `agent-ledger import` reads new transcripts. |
| `agent-budget` | Subscription capacity and local model status. |
| `agent-review` | One scoped cross-review cycle by the other agent. |
| `agent-task` | Run a scoped brief in a git worktree and keep the result for review. |
| `agent-ask` | Ask the owner one question when blocked. End the turn after asking. |
| `agent-plan`, `agent-evals`, `agent-smoke` | Command approval, reference scenarios, smoke checks after a CLI update. |
| `agent-docs-check`, `agent-drift` | Instruction file hygiene and stale-reference checks. |

## Habits

1. Search before reading widely. One task per session, then a short handoff.
2. Save a decision as soon as it is confirmed: Templates/Decision.md. Save a reusable finding in `Reference/`. Keep a map per project in `Projects/` and weekly history next to it.
3. Review: a change that touches the system, data or security gets a second agent's review. Fix confirmed findings, rerun the tests, stop after three cycles and report what is left.
4. Disagree openly on irreversible choices. Show the evidence. The owner decides.
5. Never store credentials or raw transcripts in notes.
