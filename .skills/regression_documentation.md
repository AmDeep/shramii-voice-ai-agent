# Skill: evidence-based regression testing and documentation

**Type:** Portable repository-local skill definition (markdown spec).
**Purpose:** Run targeted tests after each change, record truthful results in WORKLOG, update acceptance matrix, and keep documentation consistent with code.
**Applies to:** docs/WORKLOG.md, docs/ACCEPTANCE_MATRIX.md, tests/, all source files (planned).

## Input
- Changed files, test command, acceptance matrix.

## Steps
1. Run targeted tests for each changed file (unit + related integration).
2. Record exact results (pass/fail + output) in docs/WORKLOG.md; never pre-fill or fabricate results.
3. Update docs/ACCEPTANCE_MATRIX.md status for affected requirements only when WORKLOG records verification.
4. Confirm no unverified claims: no "100% coverage", "live calls", "actual traces", or deployment claims without evidence.
5. Confirm documentation still matches intended tree (docs/REPO_MAP.md) — no duplicate configuration.
6. Report: tests run, results, documentation updated / out of sync.

## Output
Regression note: tests passed/failed + matrix sync status. Failed tests block phase exit.
