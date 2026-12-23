# Fleetwright on this system

OniNix reference · [Options](options.md) · [Commands](tools.md) · [System changes](safe-change.md)

The base OS includes ForgeBraid and Fleetwright. Run `fbraid fleetwright status` to check the detected runtime. The `oninix.agents.enable` option controls initial config, starter notes and background timers. Fleetwright documentation is in `/run/current-system/sw/share/doc/fleetwright` (the `docs` folder and the example config) and at https://github.com/ilyakubryakov/fleetwright.

## Where things are

- Notes: the folder named by `vault_path` in the config, `~/Vault` by default (starter structure: `Reference/`, `Projects/`, `Templates/`). `oninix.agents.vaultPath` only chooses where the first seed creates it.
- Config: `~/.config/fleetwright/config.toml` (or `FLEETWRIGHT_CONFIG`). Created once, never overwritten. If an earlier `install.sh` left Fleetwright user units in `~/.config/systemd/user`, they shadow the system ones.
- State (ledger, search index): `~/.local/state/fleetwright`.
- Hourly user timers `fleetwright-ledger` and `fleetwright-search` import transcripts and refresh the index. They wait while Game mode is on.

## Commands

| Command | Use |
|---|---|
| `agent-console` | Choose a lead and inspect tasks in the terminal. |
| `agent` | Start or reattach an agent for the current project in tmux. `agent --list`, `agent --set codex`, `agent --new`. |
| `fleet-search query WORDS --no-save` | Ranked sections from notes and projects. Read the returned path and line, not the whole file. `fleet-search index` refreshes. |
| `agent-ledger usage --by entry` | Token use per session. `agent-ledger import` reads new transcripts. |
| `agent-budget` | Subscription capacity and local model status. Needs sources configured in the Fleetwright config. |
| `agent-review` | One scoped cross-review cycle by the other agent. |
| `agent-task` | Run a scoped brief in a git worktree and keep the result for review. |
| `agent-ask` | Records a question for the owner and returns the answer to the asking session. A fresh install has no notifier, so ask in the conversation unless delivery is configured. |
| `agent-plan`, `agent-evals`, `agent-smoke` | Command approval, reference scenarios, smoke checks after a CLI update. |
| `agent-docs-check`, `agent-drift` | Instruction file hygiene and stale-reference checks. |

## Habits

1. Search before reading widely. One task per session, then a short handoff.
2. Save a decision as soon as it is confirmed: Templates/Decision.md. Save a reusable finding in `Reference/`. Keep a map per project in `Projects/` and weekly history next to it.
3. Review: a change that touches the system, data or security can get a second agent's review, if the owner allows that provider to see the diff or notes. Fix confirmed findings, rerun the tests, stop after three cycles and report what is left.
4. Disagree openly on irreversible choices. Show the evidence. The owner decides.
5. Never store credentials or raw transcripts in notes.
