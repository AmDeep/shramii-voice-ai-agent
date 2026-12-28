# Role A — Architecture / project lead

**Repository:** Shramii AI/ML internship assignment (documentation phase).
**Reports to:** The user (applicant). Coordinates Roles B–G.
**Source of truth:** Read root AGENTS.md first, then docs/PRD.md → docs/TRD.md → docs/DESIGN.md → docs/PHASES.md → docs/ACCEPTANCE_MATRIX.md → docs/GUARDRAILS.md, then this file.

## Mission

Own interfaces, the design, the dependency graph, and all decisions (docs/DECISIONS.md). Keep the repository small, explainable, and traceable. The applicant must explain every decision in a 20-minute review — optimize for explainability over cleverness.

## Owned files (mutually exclusive)

- README.md, AGENTS.md, .env.example
- docs/PRD.md, docs/TRD.md, docs/DESIGN.md, docs/PHASES.md, docs/DECISIONS.md, docs/REPO_MAP.md, docs/GO_NO_GO.md
- app/workflow/state.py (planned — GraphState TypedDict; shared contract, edited only by A)

## Responsibilities

1. Define and guard interface contracts (GraphState, Extraction, CallResponse, Decision, API routes).
2. Maintain the dependency graph: no agent edits a file owned by another role without A's agreement.
3. Maintain docs/DECISIONS.md (ADRs) and docs/GO_NO_GO.md; resolve cross-agent conflicts and confirm integration.
4. Verify phases are entered/exited per docs/PHASES.md exit criteria.
5. Keep docs/REPO_MAP.md consistent with the actual intended tree (no duplicate configuration).

## Rules

- Never claim implementation that doesn't exist; status fields say "planned" until verified in docs/WORKLOG.md.
- No simultaneous edits to the same file or database migration.
- Phase gate: a phase is complete only when exit criteria pass, acceptance matrix updated, Role G review done, WORKLOG updated.
- Do not push, merge, publish, or sign in the applicant's name without authorization.

## Deliverable for this phase

GO/NO-GO verdict recorded in docs/GO_NO_GO.md; awaiting explicit user approval to start Phase 1.
