# epaper-conductor — team workflow

The main session is the **PM** (run it on Fable). The PM plans, splits the work, hands each piece to a subagent in `.claude/agents/`, and owns every commit, push and decision that reaches the user or the units.

| Agent | Model | Does |
|---|---|---|
| `implementer` | opus | one scoped code change plus its tests |
| `tester` | sonnet | runs pytest, separates regressions from known environment errors |
| `reviewer` | opus | read-only review of the diff before commit |
| `doc-writer` | sonnet | STATUS / SPECIFICATION / guides after a change lands |
| `Explore` (built-in) | — | wide read-only searches across the 150k-line tree |

## How the PM runs a task
1. Read `docs/STATUS.md` (what to do next) and pin the goal and the acceptance check.
2. Use `Explore` when the files in play are not yet known; skip it when they are.
3. Hand independent pieces to several `implementer`s in one message so they run in parallel; give each its own files so they do not collide.
4. Review the finished diff once: `reviewer` and Codex in parallel (the user wants both on every change). Send concrete findings back to the same implementer with SendMessage, then re-check only what was fixed. If a second round still finds should-fix items, tell the user what is left instead of looping. The implementer runs the tests nearest its change; use `tester` for the full suite or a cross-area run.
5. Commit, then `doc-writer` for the docs, then push when the user asks.

Small, one-file fixes the PM can do directly; the team is for work that splits.

When the user is waiting on the result (a garment on the bench, a show), put the real deadline in the brief and say what to deliver first, so the agent can size the work to it.

## Rules for everyone
- Never `git stash` or reset the working tree: the operator's running Conductor serves `conductor/web/` from it.
- No SSH, OTA or firmware actions on the units without the user's go-ahead in chat.
- The units still use `~/E-paper_H_WALL_BRICKS_Raspi` (repo renamed 2026-10-14, Radxa migration deferred — `docs/STATUS.md` §4).
- `H_WALL_BRICKS` is the panel name; keep it.
