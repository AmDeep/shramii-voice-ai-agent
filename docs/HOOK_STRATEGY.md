# docs/HOOK_STRATEGY.md — Future hook strategy (not activated)

**Status:** Proposal only. No hooks are activated, and no destructive or remote hooks will be added.
**Owner:** Role A — Architecture / project lead.
**Cross-links:** AGENTS.md, docs/PHASES.md.

## Strategy

Hooks are repository-local, read-first, and safety-oriented. They run on the contributor's machine; nothing here calls external services or performs destructive actions.

| Hook | Purpose | Checks (planned) |
|---|---|---|
| pre-edit | Read required documents before touching code | AGENTS.md + PRD/TRD read; assigned phase/file ownership verified; current git diff reviewed |
| post-edit | Keep quality tight after each edit | Formatting (ruff/black), lint, targeted tests for the touched file, diff review |
| pre-commit | Guard the commit boundary | Local checks pass; secrets scan (no keys, no raw prompts); no unrelated files; test evidence truthful |
| pre-phase-exit | Gate phase completion | Acceptance matrix updated; independent review (Role G); negative tests run; WORKLOG entry written |
| pre-delivery | Final release gate | Clean setup verification from README quick-start; all required evidence present; no leaked credentials |

## Activation

Not activated in Phase Zero. Activate only when the team adopts a tool that supports local hooks (e.g., a compatible agent framework), and only with explicit agreement. Until then, AGENTS.md rules are followed manually.

## What is explicitly excluded

- Destructive hooks (auto-delete, force push, wipe data).
- Remote hooks (sending code or data outside the local machine).
- Hooks that bypass user authorization.
