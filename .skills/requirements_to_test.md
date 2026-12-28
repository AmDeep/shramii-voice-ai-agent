# Skill: requirements-to-test traceability

**Type:** Portable repository-local skill definition (markdown spec). Not executable by external tools.
**Purpose:** Map every assignment requirement ID to code, test, demo segment, and deliverable; surface gaps explicitly.
**Applies to:** docs/ACCEPTANCE_MATRIX.md, docs/EVALS.md, docs/DEMO_SCRIPT.md.

## Input
- Requirement ID (e.g., R4, E06, X1) or full matrix.

## Steps
1. Open docs/ACCEPTANCE_MATRIX.md; locate the row for the requirement ID.
2. Verify the row has: planned code path, planned test, planned demo segment, planned deliverable, and status ("planned" unless WORKLOG records verification).
3. If any cell is empty, mark the row "GAP" and report to Role A; do not implement to close it — record the gap.
4. Cross-check docs/EVALS.md test matrix contains the scenario with Given/When/Then/DB assertion/trace evidence.
5. Cross-check docs/DEMO_SCRIPT.md contains a demo segment covering the requirement (mandatory scenarios prioritized).
6. Report: covered / gap / needs-demo.

## Output
Traceability statement per requirement ID: covered | gap | needs-demo. Gaps are recorded in WORKLOG, never silently closed.
