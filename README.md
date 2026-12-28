# Shramii bilingual appliance repair assistant

Shramii simulates Hindi and English repair appointment conversations for synthetic households in Paschim Bardhaman. LangGraph routes simulated keypad responses, extracts appliance problems and scheduling preferences, and sends urgent or ambiguous cases to human review. The scheduler makes booking decisions in PostgreSQL transactions. MongoDB stores synthetic transcripts, validated extraction and decisions. Retrieval returns documented FAQ answers or price bands with source IDs.

## Interactive reviewer demo

Use PowerShell in the checkout. This launch command binds to localhost and uses synthetic fixtures, an in-memory scheduler, and the existing LangGraph workflow.

```powershell
Set-Location D:\TaskSubmission
$env:APP_ENV = 'mock'
$env:MOCK_MODE = 'true'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& .\.venv-shramii\Scripts\python.exe -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Open [the reviewer workspace](http://127.0.0.1:8000/). To stop the foreground server, press **Ctrl+C** in the same PowerShell window. **Reset Demo** starts a fresh conversation and restores the synthetic booking fixture. The **Test Scenarios** panel runs the original simulator checks independently of the conversation. See the [UI demo guide](docs/UI_DEMO_GUIDE.md) for the reviewer walkthrough.

Expand **Optional voice controls** to choose English or Hindi and explicitly start the browser microphone. The transcript appears in the editable message box and is sent only when you press **Send**. Browser recognition may send audio to the browser's speech provider. Shramii receives only the submitted text and does not record audio. Text input works if recognition is unavailable, fails, or is denied. Optional reply playback uses an installed local browser voice. The separate server-side Gemini verifier is opt-in and is not called by the reviewer workspace.

## Windows setup

From PowerShell in the existing checkout, use the D-drive interpreter. Keep credentials in the existing ignored-by-pattern `.env` or set them in the process. The template lists recognized names.

```powershell
Set-Location D:\TaskSubmission
$shramiiPython = '.\.venv-shramii\Scripts\python.exe'
& $shramiiPython --version
$env:APP_ENV = 'mock'
$env:MOCK_MODE = 'true'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& $shramiiPython -X utf8 -m pytest -q tests/unit tests/integration
& $shramiiPython -X utf8 -m app.ui.simulator
& $shramiiPython -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Open [FastAPI docs](http://127.0.0.1:8000/docs) for routes. On a fresh Windows checkout with Python 3.13, create a virtual environment under the D-drive checkout and install `requirements.txt` inside it. Keep the package cache and temporary directory on D: if C: is short on space. The supplied venv inherits system packages and reports three unrelated conflicts in `pip check`. See [the worklog](docs/WORKLOG.md).

## Hosted database checks

```powershell
$env:SHRAMII_TEST_POSTGRES = 'true'
& $shramiiPython -X utf8 -m pytest -q tests/concurrency
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
& $shramiiPython -X utf8 -m app.ui.verify_live
```

These checks require the existing synthetic Neon and Atlas configuration and an installed pgvector extension. Both checks create and remove their own PostgreSQL schemas and select only that schema on direct Neon connections. The live graph check seeds ten confirmed visits for tomorrow, three technicians and four waitlist customers. It keeps the synthetic MongoDB evidence for read-back.

For live API startup, first choose an existing, dedicated Shramii schema you are authorized to provision. Set `SHRAMII_POSTGRES_SCHEMA` to that schema and run `& $shramiiPython -m db.provision --schema $env:SHRAMII_POSTGRES_SCHEMA`. Then start Uvicorn with `APP_ENV=demo` and `MOCK_MODE=false`. Provisioning refreshes the curated evidence and adds booking request storage.

DTMF key 3 moves a confirmed visit when the system has the original visit ID, its owner, and a single valid new date and time. Keep the original `requested_at` with any relative-date retry. The `POST /booking/reschedule` route takes absolute, timezone-aware timestamps and the current visit ID. Confirmation of a held slot requires the `hold_visit_id` returned by claim. Use the same key and payload to replay an operation, including a recorded failure, and a new key for a different operation. Persisted results describe the original operation. Use the schedule to inspect current state. Reconcile outstanding requests from before the ledger migration against the stored visit state. The previous schema kept only the most recent key for each visit, so overwritten historical results cannot be recovered.

Live retrieval ranks seeded bilingual evidence with pgvector cosine similarity over deterministic term vectors. The lexical FAQ evidence check and the explicit appliance/symptom price match still apply. Offline mode uses the JSON fixtures.

## Complete external evidence

1. The existing booking and urgent-handoff traces are recorded in the [worklog](docs/WORKLOG.md). Reuse them in the submission and during recording. To check the destination without sending a trace, keep the existing PAT in local `.env` and use `LANGSMITH_AGENT_ID=shramii-assignment`, `LANGSMITH_AGENT_ENVIRONMENT=local`, and `LANGSMITH_ENDPOINT=https://api.smith.langchain.com`. Use a workspace UUID only if the PAT needs an explicit workspace. Run `& $shramiiPython -B -X utf8 -m app.ui.verify_live --trace-preflight`. Use the demo command without `--trace` for a rehearsal. [Register and configure an agent](https://docs.langchain.com/langsmith/create-an-agent)
2. In Google AI Studio, identify the project behind the local `GOOGLE_API_KEY`. Confirm **Free Tier** with Cloud Billing unlinked. Select that project in **Rate Limit** and check the active `gemini-3.5-flash-lite` row and usage. Allow room for two small requests under the applicable RPM, TPM, and daily limits. Once verified, set `GOOGLE_LLM_ENABLED=true` and `GOOGLE_LLM_MODEL=gemini-3.5-flash-lite` with the demo settings above. Run `& $shramiiPython -X utf8 -m app.ui.verify_gemini --free-tier-verified`. The checker stops on the first rejected or invalid result. [Active rate limits](https://aistudio.google.com/rate-limit) · [Gemini rate-limit documentation](https://aistudio.google.com/docs/rate-limits)

The [acceptance matrix](docs/ACCEPTANCE_MATRIX.md) records live and offline coverage. The [three-minute script](docs/DEMO_SCRIPT.md) has recording cues and database queries. The [integration design](docs/INTEGRATION.md) includes the workflow diagram and no-code handoff. See the [submission checklist and email draft](docs/SUBMISSION.md) before sending.
