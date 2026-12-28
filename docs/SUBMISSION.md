# Submission checklist

| Employer deliverable | Readiness |
|---|---|
| Repository and runnable Windows setup | Source and [README](../README.md) prepared. Repository publication and reviewer access pending. |
| Three-minute demo | [Recording script](DEMO_SCRIPT.md) prepared. Record and verify the video link before sending. |
| Successful and failed LangSmith traces | Both existing Local traces and their reviewer links verified while signed out. |
| SQL schedule, MongoDB handoff and E01–E08 | [Queries](DEMO_SCRIPT.md), [scenario matrix](ACCEPTANCE_MATRIX.md) and [test evidence](WORKLOG.md). |
| Bilingual fixtures, workflow diagram and integration design | [Ten examples](../training/bilingual.jsonl) and [one-page design](INTEGRATION.md). |
| Live bilingual model verification | PASS: two real Gemini 3.5 Flash-Lite synthetic extractions, verified Free Tier and bounded lexical equivalence. See worklog. |
| Local dependency check and final review | Three conflicting inherited packages leave `pip check` open. Independent release sign-off remains pending. |

## Publish and verify access

1. Record using the [timed script](DEMO_SCRIPT.md) and upload the video with reviewer access. Open the final video link signed out and verify it plays, has usable audio and shows no secrets.
2. Prepare the local Git working tree. From `D:\TaskSubmission`, run `git init -b main` if Git metadata is absent. Stage the submission allowlist with `git add -- .gitignore .env.example AGENTS.md README.md requirements.txt app db data docs knowledge training tests .agents .skills`. Confirm `git check-ignore -- .env .venv-shramii .tmp`, then inspect `git diff --cached --check`, `git diff --cached --stat`, and `git diff --cached`. Keep local diagnostic helpers and credentials out of the staged tree.
3. Commit the reviewed tree. After approving repository visibility, create the intended remote, add it with `git remote add origin <repository-url>`, and use `git push -u origin main`. Verify the README, design and test evidence are visible from the reviewer account or a signed-out window for a public repo.
4. Open both reviewer trace links without signing in. Fill in the draft below, review all links as the recipient will see them, then send it yourself.

## Reviewer trace links

- [Successful booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r)
- [Urgent handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r)

## Email draft

**Subject** · Shramii Voice AI Agent assignment submission — [Full Name]

Hello [HR Name],

Please find my Shramii Voice AI Agent assignment below.

- Repository: [repository link]
- Three-minute demo: [video link]
- Successful booking trace: [reviewer trace link]
- Urgent handoff trace: [reviewer trace link]
- One-page integration design: [design link]

Thank you,

[Full Name]
