# Submission checklist | Shramii Voice AI Agent

> **Deadline:** 29 December 2026, approximately 18:03 IST.
> **Current scope:** reviewable assignment prototype, synthetic data only. The combined demo link has been supplied; signed-out playback verification and applicant review remain outstanding.

[README](../README.md) · [Reviewer walkthrough](UI_DEMO_GUIDE.md) · [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Worklog](WORKLOG.md)

## Deliverable checklist

| Employer deliverable | Recorded readiness / next action |
|---|---|
| Repository and runnable setup | [Public source repository](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent) readable without sign-in; [Windows setup](../README.md#installation) and mock reviewer instructions available. |
| Combined demo | [Watch the Shramii Voice AI Agent demonstration](https://youtu.be/heLYyM9Q70Q). One video includes the text workflow and browser-assisted voice demo; verify signed-out playback before sending. |
| Successful and failed LangSmith traces | Two existing redacted Local traces verified while signed out; reuse the links below. |
| E01–E08 and test evidence | Current published runtime: 276 offline unit/integration tests and 8/8 simulator, both local and hosted Windows CI. Actual localhost browser/calendar tested. Historical separate 11-test hosted concurrency evidence; see [worklog](WORKLOG.md). |
| SQL schedule and MongoDB handoff | [Reproducible queries](DEMO_SCRIPT.md), with recorded synthetic DB read-back. |
| Bilingual examples | [Ten JSONL examples](../training/bilingual.jsonl), five per language. |
| Workflow and integration design | [One-page integration design](INTEGRATION.md) and [architecture documentation](DESIGN.md). |
| Live bilingual model verification | Recorded 2/2 final Gemini Flash-Lite synthetic extractions; free quota verified for that run. |
| Final review | Clean isolated Windows dependency check passed on 29 December; final published runtime verified 276/276 plus E01–E08 in hosted CI; independent release sign-off and applicant review remain open; physical microphone/actual playback not claimed verified. Open follow-ups are tracked in GitHub. |

## Before sending

1. Start the **mock reviewer** in the local checkout using the README. Rehearse the [three-minute walkthrough](UI_DEMO_GUIDE.md); actual phone calls are not needed. Show synthetic data and observed outcomes only, keep `.env`, connection strings and key dashboards out of frame.
2. Open the [combined final video](https://youtu.be/heLYyM9Q70Q) signed out. Confirm it plays, has usable audio and the reviewer can see the project. The URL is already in the README and draft reply below.
3. Open the public repo, the latest README and the two trace links without signing in. Verify changes against actual evidence; review the known [release gates](GO_NO_GO.md). Never expose keys or real customer data.
4. Reply to the original HR email with the completed deliverables and full name. Do not send a placeholder demo link or claim unrun tests. The applicant should be able to explain the architecture and decisions in the 20-minute review.

## Reviewer trace links

- [Successful booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r)
- [Urgent handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r)

## Email draft (not sent)

Hello Shramii Hiring Team,

Please find my Voice AI Agent assignment submission below.

- Repository: https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent
- Combined demo: https://youtu.be/heLYyM9Q70Q
- Successful booking trace: https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r
- Urgent handoff trace: https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r
- Integration diagram/design: https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/blob/main/docs/INTEGRATION.md
- Evaluation and required artifacts: https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/blob/main/docs/ACCEPTANCE_MATRIX.md

Thank you,

[Full Name]
