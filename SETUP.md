# Setup and reproducibility guide

[← Main README](README.md) · [Task submission evidence](TASK_SUBMISSION.md) · [Reviewer walkthrough](docs/UI_DEMO_GUIDE.md)

> **Start here:** The reviewer can run the complete local mock UI, eight mandatory scenarios and offline quality gate without any account, API key, paid service, Docker, PostgreSQL server or MongoDB server. Hosted verification is optional and has a different configuration. The known-good installation used Windows and Python **3.13.17** on 29 December 2026. Never use real customer records.

## Contents

1. [Choose an execution mode](#choose-an-execution-mode)
2. [Prerequisites and downloads](#prerequisites-and-downloads)
3. [Windows installation](#windows-installation)
4. [Environment variables](#environment-variables)
5. [Start the offline reviewer](#start-the-offline-reviewer)
6. [Verify the installation](#verify-the-installation)
7. [macOS and Linux alternative](#macos-and-linux-alternative)
8. [Optional hosted setup](#optional-hosted-setup)
9. [Optional Gemini extraction](#optional-gemini-extraction)
10. [Optional LangSmith observability](#optional-langsmith-observability)
11. [Troubleshooting](#troubleshooting)
12. [How the stack fits together](#how-the-stack-fits-together)

## Choose an execution mode

| Mode | Required configuration | What actually runs |
|---|---|---|
| **Offline reviewer (recommended)** | Git, Python 3.13, modern browser; mock flags; no credentials | FastAPI, actual LangGraph routing, deterministic bilingual extraction, grounded JSON FAQ/price fixtures, in-memory booking and schedule; text, keypad and optional browser speech |
| **Offline quality gate** | Fresh isolated venv, clean checkout **without a .env file** | Dependency consistency, unit/integration tests, E01–E08 simulator; no hosted DB/model/tracing |
| **Hosted evidence verifier** | Authorized, isolated synthetic PostgreSQL and Atlas credentials; demo mode | Creates temporary SQL schema, seeds synthetic fixtures, verifies actual graph, retrieval, transactions and MongoDB write/read-back; no LLM or trace by default |
| **Gemini extraction check** | Demo flags, verified free quota, Google key and supported pinned model | Two synthetic fixture extractions; no hosted booking needed |
| **LangSmith preflight / trace run** | Your agent registration, Local environment, workspace-scoped read/write credential; for generation, hosted verifier also requires both DBs | Preflight is read-only and sends no traces; explicit trace run sends up to two redacted traces |
| **Hosted API** | Dedicated authorized SQL application schema, optional configured MongoDB; demo mode | Standalone FastAPI endpoints for synthetic booking operations; no public reviewer UI in this mode |

All external activity is opt-in. The default reviewer is not a live phone service, does not call Gemini, and cannot verify that a real human received a handoff.

## Prerequisites and downloads

| Requirement | Official resource | Notes |
|---|---|---|
| Git | [Git downloads](https://git-scm.com/install/) | Clone the public source repository; no GitHub credentials required to clone |
| Python 3.13 | [Python downloads](https://www.python.org/downloads/) · [Virtual environments](https://docs.python.org/3/library/venv.html) | Recorded interpreter: 3.13.17; choose an available trusted Python 3.13 installation for your OS, do not assume current latest Python is compatible |
| PowerShell | Windows PowerShell or [PowerShell installation](https://learn.microsoft.com/en-us/powershell/scripting/install/installing-powershell) | Windows commands below use the virtualenv executable directly; activation is unnecessary |
| Modern browser | [Microsoft Edge](https://www.microsoft.com/edge/download) or [Google Chrome](https://www.google.com/chrome/) | Text/keypad demo needs no microphone |
| Node.js 22 (optional) | [Node.js downloads](https://nodejs.org/en/download) | Only for the additional Chromium browser regression; not needed to serve this app |
| Disk and network | Writable project drive, network access to GitHub and PyPI for first install | Keep venv and temp/cache on a drive with space; no Docker or system-wide Python package changes |

Check what is already installed:

~~~powershell
git --version
py -3.13 --version
~~~

If the Python launcher is unavailable, use the **full path** to an installed Python 3.13 executable instead of py -3.13 (confirm its version first). Do not install into your global site-packages or disable Windows security to make activation work.

### Python dependencies

The authoritative direct dependency list is [requirements.txt](requirements.txt). The versions below match that file when this guide was prepared. Installing it also resolves the required transitive packages; these direct pins are not a full transitive lockfile.

| Package | Pinned version | Purpose |
|---|---|---|
| fastapi | 0.135.3 | HTTP routes and UI |
| uvicorn | 0.43.0 | Local HTTP server |
| langchain | 1.7.1 | AI-chain integration |
| langchain-google-genai | 4.6.1 | Optional Google model adapter |
| langgraph | 1.3.6 | Workflow and state routing |
| langsmith | 0.18.3 | Optional trace verification |
| pydantic | 2.12.5 | Validated schemas |
| psycopg2-binary | 2.9.11 | PostgreSQL driver |
| pymongo | 4.16.0 | MongoDB driver |
| python-dotenv | 1.2.1 | Local configuration reader |
| pytest | 9.1.1 | Automated tests |
| tzdata | 2025.3 | IANA timezone data, especially Windows |

## Windows installation

### Step 1: clone to a writable drive

Choose a location with sufficient disk space. The following example uses D:, not a required drive letter. Run in a new PowerShell window. If you have a suitable existing clean checkout, open that directory instead of cloning again.

~~~powershell
Set-Location D:\
git clone https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent.git
Set-Location .\shramii-voice-ai-agent
git rev-parse --short HEAD
py -3.13 -m venv .venv-shramii
$shramiiPython = (Join-Path $PWD '.venv-shramii\Scripts\python.exe')
& $shramiiPython --version
~~~

The checkout root contains README.md, requirements.txt and the app directory. The command should report a Python 3.13 version. The recorded Windows validation used 3.13.17.

### Step 2: install only inside the fresh venv

Keep temporary installation data and the pip cache on the same drive as the checkout. Use the pinned requirements, not arbitrary latest versions.

~~~powershell
New-Item -ItemType Directory -Force .tmp | Out-Null
$env:TEMP = Join-Path $PWD '.tmp'
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $PWD '.tmp\pip-cache'
& $shramiiPython -m pip install --only-binary=:all: -r requirements.txt
& $shramiiPython -m pip check
~~~

**Gate:** pip check must exit successfully. If binary wheels are unavailable for your Python/architecture, stop and select a supported Python 3.13 distribution rather than silently changing pins or downloading unknown packages. The historical inherited environment had unrelated dependency conflicts; the newly isolated environment passed.

### Step 3: choose the configuration

For a clean offline reviewer, **do not create .env**. Set the flags in the same terminal as the app or tests:

~~~powershell
$env:APP_ENV = 'mock'
$env:MOCK_MODE = 'true'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:SHRAMII_TEST_POSTGRES = 'false'
~~~

These values are intentionally explicit. A new PowerShell window has a new process environment: set them again when starting a second test/server terminal.

## Environment variables

See [the tracked template](.env.example), [configuration loader](app/config.py), and [ignored-file rules](.gitignore).

The loader reads only the root .env file, and an existing process environment takes priority. For paired LangSmith aliases, the modern spelling wins within the same source (process first, then .env). An agent destination removes legacy project/session destination variables so traces do not go to a stray project.

### When to create .env

Create .env only if performing optional external verification. Do not place it in docs or app directories. Copy the template and edit it privately (uncomment and add assignments). If .env already exists, preserve it; do not overwrite it.

~~~powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
git check-ignore .env
notepad .env
~~~

Expected ignore result: .env. **Never add the file to Git, upload it to an AI chat, print its contents during a demo, or record any key dashboard.** If a secret is exposed, revoke and rotate it at the provider. Do not commit generated connection URLs, logs containing credentials or personal customer data.

### Reference table

| Variable | Offline | Optional hosted meaning |
|---|---|---|
| APP_ENV | mock | demo for hosted verifier/API/Gemini check |
| MOCK_MODE | true | false; both mode flags must select live |
| DATABASE_URL | unset | Preferred PostgreSQL connection string (direct TLS, not a Neon management API key) |
| POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD | unset | Alternative local PostgreSQL fields if not using DATABASE_URL; defaults localhost, 5432, shramii, shramii, empty password |
| SHRAMII_POSTGRES_SCHEMA | unset | Explicit dedicated schema for hosted API; verifier selects its own temporary schema |
| MONGODB_URI | unset | Atlas driver URI using an authorized database user; code uses database shramii |
| GOOGLE_LLM_ENABLED | false | true only for the separately authorized model check |
| GOOGLE_LLM_MODEL | unset | gemini-3.5-flash-lite for the verifier |
| GOOGLE_API_KEY | unset | Key for your own Gemini AI Studio project |
| LANGSMITH_TRACING / LANGCHAIN_TRACING_V2 | false | Keep globally false; explicit --trace enables only selected cases |
| LANGSMITH_API_KEY / LANGCHAIN_API_KEY | unset | Authorized LangSmith token; choose modern spelling |
| LANGSMITH_ENDPOINT / LANGCHAIN_ENDPOINT | unset | Correct API endpoint for your LangSmith workspace (historical US endpoint: https://api.smith.langchain.com) |
| LANGSMITH_AGENT_ID | unset | Your registered agent identifier |
| LANGSMITH_AGENT_ENVIRONMENT | unset | local |
| LANGSMITH_WORKSPACE_ID / LANGCHAIN_WORKSPACE_ID | unset | Actual workspace UUID only when needed; otherwise PAT default workspace |
| SHRAMII_TEST_POSTGRES | false | Opt-in concurrency gate; set only for isolated synthetic testing |

Important: the verifier's native agent destination is not a legacy project name. Do not set LANGSMITH_PROJECT, LANGCHAIN_PROJECT or LANGCHAIN_SESSION in an agent configuration.

Example **placeholder-only** .env for optional hosted verification. Replace angled placeholder text with values from your own authorized accounts, omit unneeded providers and keep keys private. Do not use this example as the offline gate setup.

~~~dotenv
APP_ENV=demo
MOCK_MODE=false
DATABASE_URL=postgresql://<role>:<password>@<direct-host>/<database>?sslmode=require
MONGODB_URI=mongodb+srv://<db-user>:<encoded-password>@<cluster-host>/
GOOGLE_LLM_ENABLED=false
GOOGLE_LLM_MODEL=gemini-3.5-flash-lite
# GOOGLE_API_KEY=<your key, only for optional model check>
LANGSMITH_TRACING=false
LANGCHAIN_TRACING_V2=false
# LANGSMITH_API_KEY=<your workspace-authorized token>
# LANGSMITH_ENDPOINT=https://api.smith.langchain.com
# LANGSMITH_AGENT_ID=<your registered agent id>
# LANGSMITH_AGENT_ENVIRONMENT=local
# LANGSMITH_WORKSPACE_ID=<actual workspace UUID if necessary>
# SHRAMII_POSTGRES_SCHEMA=<existing dedicated application schema; hosted API only>
~~~

## Start the offline reviewer

With the Step 3 offline flags set and your venv path defined:

~~~powershell
& $shramiiPython -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
~~~

Wait for Uvicorn to report that startup has completed. Keep that PowerShell terminal open. Visit:

- [Service desk reviewer (port 8001)](http://127.0.0.1:8001/)
- [Health check (port 8001)](http://127.0.0.1:8001/health) — expected JSON: {"mode":"mock","ok":true}.
- [Swagger API documentation (port 8001)](http://127.0.0.1:8001/docs)

Port 8000 in the README is another valid option; use the same selected port everywhere. Bind only to 127.0.0.1 for this local prototype. To stop the server, press Ctrl+C in its foreground terminal. A port collision does not imply a Python installation failure.

### Guided smoke test

1. Open **Reset Demo** and enter: My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM.
2. Review the proposed visit and extracted details, then click **1 Confirm**. The proposal itself does not book.
3. Open **Technician schedule** and check the selected appointment. Click **3 Reschedule**, enter Tomorrow at 11 AM, and observe old cancellation/new confirmation. **2 Cancel** releases the active visit.
4. Ask What are your service hours? and inspect **Agent Activity**. Try the unknown toaster price to observe abstention, then burning smell for urgent handoff. Use synthetic text only.
5. Expand **Test Scenarios**. Click E01–E08 independently. Observe displayed assertions, not just conversational responses.
6. Test opt-out last: Stop calling me, do not call again. Subsequent simulated contact is suppressed; reset for a new synthetic session.

The synthetic schedule uses Asia/Kolkata, tomorrow relative to the app clock and isolated in-memory reviewer sessions. The automated simulator has fixed fixture times and independent scenarios; dates in its evidence need not match the current calendar.

### Optional speech

1. Open **Optional voice controls**, select English or Hindi, and explicitly start the microphone. Allow this site access only if you consent to possible browser speech-provider audio processing.
2. Speak a short synthetic request. Review/edit the returned text before pressing Send; the backend receives submitted text rather than audio. The app does not guarantee recognition or store recordings.
3. Choose **Read replies aloud** (or replay an existing reply) only if you want local browser voice playback.
4. If denied, unsupported, silent or timed out, try text/keypad. Check OS microphone and browser site permission on the loopback origin. A browser that returns a transcript on one device does not prove all devices, providers, accents or noisy environments work. See [Web Speech API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API).

For screenshots and manual checks, use [the reviewer guide](docs/UI_DEMO_GUIDE.md). Do not label browser/OS dictation or simulated events as actual PSTN calling.

## Verify the installation

### Recommended: offline quality gate

Open a second PowerShell from the repository root (server may stay running). Use a fresh checkout **without .env** and the same isolated venv. The script deliberately rejects checkout-local .env files and inherited system-site environments. It strips inherited provider/DB settings and disables cloud/tracing operations.

~~~powershell
$shramiiPython = (Join-Path $PWD '.venv-shramii\Scripts\python.exe')
& $shramiiPython -B -X utf8 scripts/offline_quality.py
~~~

The gate runs pip check, selected unit/integration pytest, and the E01–E08 simulator. Every step must succeed; a timeout is failure, not a pass. Historical recorded evidence was 276/276 offline tests and 8/8 scenarios on the last runtime; fresh output is authoritative. See [offline quality gate](docs/OFFLINE_QUALITY_GATE.md), [worklog](docs/WORKLOG.md) and [acceptance matrix](docs/ACCEPTANCE_MATRIX.md).

### Individual checks

In the clean offline terminal with the explicit Step 3 flags, run:

~~~powershell
& $shramiiPython -B -X utf8 -m pytest -q tests/unit tests/integration
& $shramiiPython -B -X utf8 -m app.ui.simulator
~~~

To execute a case through the already running localhost API rather than the CLI:

~~~powershell
$base = 'http://127.0.0.1:8001'
$r = Invoke-RestMethod -Method Post -Uri "$base/demo/scenarios/E01"
$r.turns | ConvertTo-Json -Depth 8
$r.checks | Format-Table label,passed -AutoSize
$r.passed
~~~

Repeat with E02 through E08. A successful API response alone is not a passing test; inspect the actual assertions and passed flag.

### Additional browser regression (optional)

The project includes Node-based browser tests for the local reviewer and calendar. Follow the [browser regression instructions](docs/UI_DEMO_GUIDE.md#repeat-the-browser-regression). Use Node 22 and a disposable local browser profile, an appropriate Chromium executable path and local debugging port; use the test harness's actual configured server port, not an arbitrary port. The tests use browser automation and are distinct from physical microphone and audible-output verification. No browser automation is necessary to use the normal service desk.

After starting **your own disposable** headless Chromium profile on port 9237 as described in the linked guide, run these commands from a separate terminal (change the origin if Uvicorn uses another port):

~~~powershell
$env:SHRAMII_DEMO_ORIGIN = 'http://127.0.0.1:8001'
$env:SHRAMII_CHROMIUM_DEBUG = 'http://127.0.0.1:9237'
node tests/browser/reviewer.mjs
node tests/browser/calendar.mjs
~~~

Never enable remote debugging on an everyday signed-in browser profile. Close only your disposable test browser after verification.

## macOS and Linux alternative

These portable commands mirror the Windows flow; this revision was verified on Windows, not independently rerun on macOS/Linux. Ensure Git and Python 3.13 are available, then:

~~~bash
git clone https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent.git
cd shramii-voice-ai-agent
python3.13 -m venv .venv-shramii
source .venv-shramii/bin/activate
mkdir -p .tmp
export TMPDIR="$PWD/.tmp" PIP_CACHE_DIR="$PWD/.tmp/pip-cache"
python --version
python -m pip install --only-binary=:all: -r requirements.txt
python -m pip check
export APP_ENV=mock MOCK_MODE=true GOOGLE_LLM_ENABLED=false
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false SHRAMII_TEST_POSTGRES=false
python -B -X utf8 scripts/offline_quality.py
python -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
~~~

Use the same browser links. For optional commands below, after activation replace & $shramiiPython with python and map PowerShell environment assignments to shell export statements.

## Optional hosted setup

**Stop here unless you explicitly want external synthetic verification and control the accounts.** Do not use production, customer or shared team databases. Provider plan availability, cost and quotas can change; verify the selected plan before enabling any service. No hosted account is necessary for the local reviewer.

### A. Neon PostgreSQL and pgvector

1. Sign in to [Neon Console](https://console.neon.tech/) and create a dedicated development project/database used only for synthetic assignment records. Choose your preferred available region and check the displayed plan/limits before creating resources.
2. Follow [connect from an application](https://neon.com/docs/connect/connect-from-any-app). Select the intended isolated database branch, database and role. In the Connect dialog, **disable connection pooling** to copy a direct connection string. The schema isolation relies on per-session state; a pooled transaction endpoint is inappropriate. Avoid logging the password or sharing a screenshot of the connection dialog.
3. Put that string in your root .env as DATABASE_URL. Require TLS (sslmode=require or stronger). PostgreSQL role/database permissions must permit creation and removal of a temporary schema in this dedicated database.
4. The database must support [pgvector](https://neon.com/docs/extensions/pgvector). In your dedicated assignment database only, an authorized owner can enable it with:

~~~sql
CREATE EXTENSION IF NOT EXISTS vector;
~~~

Confirm the extension in the intended database, without exposing connection strings:

~~~sql
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
~~~

The project schema and approved bilingual retrieval fixtures are in the repo, not fetched from customer data. No production migrations, manual public-schema changes, or permission weakening are necessary. The existing verifier provisions and cleans up an isolated schema.

### B. MongoDB Atlas

1. Sign into [Atlas](https://cloud.mongodb.com/) and create a dedicated synthetic development deployment, checking plan/limits before use. See [connect to an Atlas cluster](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/).
2. Create a **database user** distinct from your Atlas login. Grant only necessary access to the shramii database (read/write for synthetic verification). Add your current trusted outbound IP to the project's [IP access list](https://www.mongodb.com/docs/atlas/security/ip-access-list/). Do not broadly allow the internet.
3. In Connect → Drivers, choose Python, and copy the provided driver connection URI. Use the dedicated database username/password and URL-encode reserved password characters when inserted into the URI. See [driver connection documentation](https://www.mongodb.com/docs/atlas/driver-connection/).
4. Set MONGODB_URI in .env. The app uses database shramii and collections transcripts, extracted_json, decisions and opt_outs. Collections may be lazily created on write. The normal mock reviewer deliberately does not send writes to Atlas.
5. Use synthetic data and an isolated deployment only. The hosted verifier creates identifiable synthetic audit documents and reads them back; SQL temporary schemas are removed, **Atlas synthetic evidence is retained**. Do not use an unrelated shared MongoDB instance.

### C. Run the existing hosted evidence verifier

Use a new terminal. Ensure .env points only to your dedicated, authorized synthetic stores. For a local authorized setup containing a .env, avoid running the clean offline quality script in that checkout; use a separate clean checkout for that gate.

~~~powershell
$shramiiPython = (Join-Path $PWD '.venv-shramii\Scripts\python.exe')
$env:APP_ENV = 'mock'
$env:MOCK_MODE = 'true'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:SHRAMII_TEST_POSTGRES = 'true'
& $shramiiPython -B -X utf8 -m pytest -q tests/concurrency
$env:SHRAMII_TEST_POSTGRES = 'false'
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
& $shramiiPython -B -X utf8 -m app.ui.verify_live
~~~

The verifier uses a unique temporary schema, checks the direct connection's search path, seeds synthetic records, exercises booking, urgent and ambiguous handoffs, pgvector FAQ/price/abstention, reschedule replay and opt-out, then removes its SQL schema. It refuses a Mongo mock for the hosted evidence. Expect trace-disabled and model-disabled execution, plus real SQL and Atlas read-back. It prints verified synthetic session and document identifiers. Earlier recorded output: 10 synthetic confirmed visits across three technicians (4/3/3), four waiting-list customers, eleven concurrency tests and real graph/RAG/evidence read-back. Those are historical observations, not guaranteed results from your fresh run. Inspect [the verifier](app/ui/verify_live.py) and [isolation context](db/isolated.py) for exact behavior.

Do not rerun repeatedly or blindly if a test fails, particularly on a shared DB. Do not claim the current pending audit issue is solved based on earlier results. See [worklog](docs/WORKLOG.md) and [acceptance matrix](docs/ACCEPTANCE_MATRIX.md).

### D. Optional dedicated hosted API schema

This is not required for the reviewer or isolated verifier. Only if you independently need a persistent **synthetic development API**, have the database owner create a new empty dedicated schema (never public, information_schema or pg_*). Set SHRAMII_POSTGRES_SCHEMA to its exact name in the environment, and run the repository provisioner to create tables and retrieval corpus in that schema. It requires the schema to exist already. Example after creating an exclusive schema named shramii_demo in your dedicated test database:

~~~powershell
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:SHRAMII_POSTGRES_SCHEMA = 'shramii_demo'
& $shramiiPython -B -X utf8 -m db.provision --schema $env:SHRAMII_POSTGRES_SCHEMA
& $shramiiPython -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
~~~

Provisioning schema/knowledge is not the same as seeding all visits. The isolated verifier is the supported complete synthetic fixture demonstration. In hosted API mode, use Swagger at /docs and health at /health; the offline reviewer at / is intentionally unavailable. Do not expose or deploy this prototype as a public API.

## Optional Gemini extraction

LangChain and LangGraph Python packages do not themselves require cloud keys for the mock workflow. For the separate Gemini language-extraction test:

1. Sign into [Google AI Studio](https://aistudio.google.com/) and open [API Keys](https://aistudio.google.com/apikey). Create or select a dedicated project you control. Use a supported restricted key for the Gemini API; consult [official key guidance](https://ai.google.dev/gemini-api/docs/api-key).
2. Check your project's [active quota and rate-limit page](https://aistudio.google.com/rate-limit). Confirm **Free Tier, unlinked paid billing, availability of the selected model, and sufficient active request quota**. A key existing does not prove available quota, and model metadata alone does not prove generation access. If any condition fails, leave this optional path disabled; no billing activation is needed for the assignment.
3. Store the key as GOOGLE_API_KEY in ignored .env. Set the model to gemini-3.5-flash-lite, the exact model required by this repository's verifier. Do not substitute an unvalidated model and claim the same evidence.
4. Run from a fresh demo-mode terminal only after the free-tier check, keeping external traces disabled:

~~~powershell
$shramiiPython = (Join-Path $PWD '.venv-shramii\Scripts\python.exe')
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
$env:GOOGLE_LLM_ENABLED = 'true'
$env:GOOGLE_LLM_MODEL = 'gemini-3.5-flash-lite'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& $shramiiPython -B -X utf8 -m app.ui.verify_gemini --free-tier-verified
$env:GOOGLE_LLM_ENABLED = 'false'
~~~

The flag is a human quota attestation, not an automatic billing check. The verifier compares exact synthetic Hindi and English structured fields with bounded lexical normalization. Historical results: two final cases passed; rerun results may vary. The command does not enable voice recognition or give the LLM booking authority.

References: [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [LangChain's Google integration](https://docs.langchain.com/oss/python/integrations/chat/google_generative_ai), [model adapter](app/llm/adapter.py), [Gemini verification script](app/ui/verify_gemini.py), and [ten bilingual examples](training/bilingual.jsonl).

## Optional LangSmith observability

The submitted reviewer can inspect two existing redacted traces without generating new ones:

- [Successful booking trace](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r)
- [Urgent handoff trace](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r)

These are recorded runs, not a claim of real-time tracing in the current mock UI. Verify signed-out access when submitting.

### Create your own destination only if needed

1. Sign in to [LangSmith](https://smith.langchain.com/) and select a workspace you control. Check plan/quotas and workspace sharing rules; this is optional, not required by local execution.
2. Follow [registering an agent](https://docs.langchain.com/langsmith/create-an-agent). Create a record for your externally running app in the Agent Registry using a unique identifier (the historical identifier was shramii-assignment). Select its **Local** environment. This registers trace destinations; it does not deploy the app to LangSmith.
3. In Settings → API Keys, use [official credential guidance](https://docs.langchain.com/langsmith/create-account-api-key) to create a personal access token authorized for the intended workspace. The verifier must retrieve a registered agent and read back saved runs, not only ingest them. A tracing-only token may not have the necessary read access. Do not broaden privileges unnecessarily; if your workspace disallows the required authorized method, do not bypass it.
4. Save LANGSMITH_API_KEY, LANGSMITH_AGENT_ID, LANGSMITH_AGENT_ENVIRONMENT=local and the correct LANGSMITH_ENDPOINT in .env. If required, set the actual workspace UUID in LANGSMITH_WORKSPACE_ID; omit it for the token's default workspace. The code uses native AgentAddress (see [logging traces to an agent](https://docs.langchain.com/langsmith/log-traces-to-agent)). Keep global tracing false.

### Destination-only preflight (read-only)

No PostgreSQL deployment or Gemini key is required for this preflight. In the configured terminal:

~~~powershell
$shramiiPython = (Join-Path $PWD '.venv-shramii\Scripts\python.exe')
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& $shramiiPython -B -X utf8 -m app.ui.verify_live --trace-preflight
~~~

The verifier retrieves the intended agent and Local environment, checks its identity and reads its tracer session ID; no trace is uploaded. If unsuccessful, stop and check the token, endpoint region, workspace membership and exact identifier. Never print the token or regenerate traces to diagnose permissions.

### Explicit trace run (optional)

Only after the destination preflight passes, verifying account usage and with your dedicated synthetic hosted DB setup from above, this command can submit up to two redacted traces: successful booking and urgent handoff. It uses synthetic inputs, disables Gemini, hides input/output fields, and validates the indexed root ID, name, environment session and completion. Global tracing remains off:

~~~powershell
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& $shramiiPython -B -X utf8 -m app.ui.verify_live --trace
~~~

The verifier may return incomplete if it cannot read back a run. It polls only the same run ID on indexing delay; do not blindly resend. Review saved data and obtain authorization before sharing any trace publicly. Historical evidence: two original synthetic Local traces, seventeen total redacted spans; no live trace generation in the offline browser session. See [recorded verification](docs/WORKLOG.md).

## Troubleshooting

| Symptom | Safe next action |
|---|---|
| py is not recognized | Locate trusted Python 3.13; use its full executable path to create the venv. Reopen the terminal after installing. |
| ModuleNotFoundError or dependency conflict | Check you are in the repository root and running the fresh venv executable. Run pip check and reinstall from pinned requirements in that venv only. |
| Not enough disk space | Choose a drive with more free space and set TEMP, TMP and PIP_CACHE_DIR locally; never delete system/user folders or install into global Python to work around it. |
| Uvicorn address already in use | Verify whether your own earlier server is still running. Use that server or another loopback port; do not kill unknown processes. |
| Reviewer missing or / returns unavailable | Check /health mode, set APP_ENV=mock and MOCK_MODE=true, restart your own server. The reviewer is restricted to mock mode. |
| Port mismatch | Use the actual Uvicorn port in the browser/API/test harness. 8000 and 8001 are alternatives, not two required servers. |
| Offline gate rejects .env | Use a separate clean checkout without .env; don't delete your private configuration. |
| UTF-8 printing error on Windows | Keep -X utf8 for Python commands (especially Hindi and rupee output). |
| Microphone allowed but no transcript | Native browser recognition can fail after microphone permission. Check Windows input meter/site permissions, try another compatible browser and use text/keypad fallback. Never claim an unobserved microphone pass. |
| No spoken reply | Check local browser voice availability, language, mute/audio output and Read replies aloud; text is always available. |
| Neon schema/connection error | Verify direct non-pooler TLS URL and permissions in the dedicated test database; don't fall back to public or a shared schema. |
| Atlas server selection/authentication fails | Check exact authorized project, IP allowlist, database user and encoded URI password. Do not disable TLS or open all IPs. |
| Gemini HTTP 401/403/404/429 | Verify key/restriction, exact model availability and project quota. Stop on failure; the mock UI works without it. |
| LangSmith HTTP 403 | Verify correct endpoint, workspace, PAT scope and agent registration; run preflight read-only. If blocked by policy, do not bypass. |
| LangSmith run not indexed yet | Read the same root ID after bounded waits; do not immediately send another paid trace. |

Return to the mock reviewer whenever optional infrastructure is unavailable. The project demonstrates all eight assignment scenarios with the deterministic text simulator; external provider failures should not block that reviewer path.

## How the stack fits together

| Layer | Repo entry points and official reference |
|---|---|
| HTTP / browser | [FastAPI app](app/api/main.py), [reviewer adapter](app/ui/reviewer.py), [FastAPI](https://fastapi.tiangolo.com/) |
| Workflow orchestration | [LangGraph graph](app/workflow/graph.py), [typed state](app/workflow/state.py), [LangGraph guide](https://docs.langchain.com/oss/python/langgraph/overview) |
| Language | [Information agent](app/agents/information_agent.py), [Gemini adapter](app/llm/adapter.py), [LangChain guide](https://docs.langchain.com/oss/python/langchain/overview) |
| Deterministic data and scheduling | [Booking service](app/services/booking.py), [PostgreSQL implementation](db/postgres.py), [Neon docs](https://neon.com/docs/) |
| Evidence retrieval | [Retrieval service](app/services/retrieval.py), [knowledge directory](knowledge/), [pgvector guide](https://neon.com/docs/extensions/pgvector) |
| Audit / tracing | [MongoDB adapter](db/mongo.py), [LangSmith verification](app/ui/verify_live.py), [Atlas docs](https://www.mongodb.com/docs/atlas/), [LangSmith docs](https://docs.langchain.com/langsmith) |
| Verification | [Simulator](app/ui/simulator.py), [Offline quality script](scripts/offline_quality.py), [Evaluation](docs/EVALS.md), [acceptance matrix](docs/ACCEPTANCE_MATRIX.md) |

Follow [the one-page integration design](docs/INTEGRATION.md) for the agent and data boundaries, [task evidence](TASK_SUBMISSION.md) for the deliverables, and [final submission checklist](docs/SUBMISSION.md) for video and reviewer-access requirements.

**Scope:** This is a reproducible assignment prototype using synthetic information, not a production deployment. Setup instructions are configuration- and version-dependent. Actual observed tests, their dates and outstanding verification items are recorded in the worklog rather than inferred from the existence of this guide.
