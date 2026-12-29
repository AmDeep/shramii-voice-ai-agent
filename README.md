<div align="center">

# Shramii · Voice AI Agent

**Bilingual appliance-repair appointment assistant**

Hindi + English · LangGraph orchestration · Transactional booking · Evidence-grounded responses

`INTERACTIVE DEMO` &nbsp; `SYNTHETIC DATA ONLY` &nbsp; `ASIA/KOLKATA` &nbsp; `LOCAL-FIRST TESTING`

[Complete setup](SETUP.md) · [Run the demo](#interactive-reviewer-demo) · [Architecture](#architecture) · [Test evidence](#verification-and-test-results) · [Task submission](TASK_SUBMISSION.md) · [Documentation](#documentation)

</div>

## About the project

Shramii is an AI/ML internship assignment prototype for a home-appliance repair service in **Paschim Bardhaman, West Bengal**. It simulates Hindi and English customer conversations, gathers the appliance fault, landmark and preferred time, and assists with confirmation, cancellation and rescheduling. It answers supported questions from a curated knowledge base and hands unsafe or unresolved requests to a human coordinator rather than guessing.

The system separates **language understanding from booking authority**. LangGraph coordinates the agents; deterministic application logic and PostgreSQL transactions decide whether a booking is permitted. MongoDB holds synthetic conversation and decision evidence. The local reviewer requires no paid APIs or hosted database credentials.

> **Reviewer start here:** [step-by-step setup](SETUP.md) · [task-by-task submission, screenshots and evidence](TASK_SUBMISSION.md).
>
> **Demo videos (YouTube):** text workflow and voice walkthrough URLs are pending upload and reviewer-access verification. See the [recording plan and video entries](TASK_SUBMISSION.md) and [three-minute recording script](docs/DEMO_SCRIPT.md).

## Contents

1. [Installation](#installation) · [Complete setup and credentials guide](SETUP.md)
2. [Step-by-step reviewer guide](#interactive-reviewer-demo)
3. [What the project does](#what-the-project-does)
4. [Technology stack](#technology-stack)
5. [Architecture](#architecture)
6. [Data and safety boundaries](#data-and-safety-boundaries)
7. [Verification and test results](#verification-and-test-results)
8. [Optional hosted verification](#hosted-database-checks)
9. [Project structure](#project-structure)
10. [Documentation](#documentation)
11. [Submission deliverables](#submission-deliverables) · [Task submission and screenshot evidence](TASK_SUBMISSION.md)

## Installation

For detailed prerequisites, pinned packages, environment variables, official credential links, optional hosted services, testing and troubleshooting, start with [SETUP.md](SETUP.md). The quick-start below is deliberately credential-free.

### Windows setup

**Prerequisites:** Git, Python 3.13 (recorded interpreter: 3.13.17), PowerShell and a modern browser. Node.js 22 is optional for the browser regression script. Docker, Gemini credentials, Redis and external storage are not needed for the offline reviewer.

**1. Clone the repository and create an isolated environment.** Choose a drive with sufficient free space. The example uses D:; replace the path if necessary. If you already have the project and environment, skip cloning and environment creation.

```powershell
Set-Location D:\
git clone https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent.git
Set-Location .\shramii-voice-ai-agent
py -3.13 -m venv .venv-shramii
$shramiiPython = '.\.venv-shramii\Scripts\python.exe'
& $shramiiPython --version
```

**2. Install pinned dependencies and check the environment.** These commands keep the package cache and temporary installation files in the checkout, rather than relying on C: space.

```powershell
New-Item -ItemType Directory -Force .tmp | Out-Null
$env:TEMP = Join-Path $PWD '.tmp'
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $PWD '.tmp\pip-cache'
& $shramiiPython -m pip install -r requirements.txt
& $shramiiPython -m pip check
```

The original D:\TaskSubmission environment used inherited system packages and had documented unrelated dependency conflicts. On 29 December, a fresh isolated Windows D-drive Python 3.13.17 environment installed the pinned requirements from official PyPI binary packages, passed `pip check`, 141 unit/integration tests and all eight simulator scenarios against the tracked runtime (no hosted services). See [recorded dependency evidence](docs/WORKLOG.md). Do not paste secrets or connection strings into the repository.

**3. Set explicit offline configuration.** Use the same PowerShell session for the tests and server. No `.env` is needed for this mode.

```powershell
$env:APP_ENV = 'mock'
$env:MOCK_MODE = 'true'
$env:GOOGLE_LLM_ENABLED = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:SHRAMII_TEST_POSTGRES = 'false'
```

### Portable macOS / Linux alternative

Use Python 3.13 in a fresh isolated venv. These are equivalent setup instructions; the recorded clean-install evidence above is from Windows, and macOS/Linux has not been independently rerun for this revision.

```bash
git clone https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent.git
cd shramii-voice-ai-agent
python3.13 -m venv .venv-shramii
source .venv-shramii/bin/activate
python -m pip install -r requirements.txt
python -m pip check
export APP_ENV=mock MOCK_MODE=true GOOGLE_LLM_ENABLED=false
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false SHRAMII_TEST_POSTGRES=false
python -B -X utf8 -m pytest -q tests
python -B -X utf8 -m app.ui.simulator
python -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Open the same local reviewer URL described below. No Docker, paid API, or hosted DB is required for this offline path.

## Interactive reviewer demo

### Step-by-step reviewer guide

**1. Verify the application before launching.**

```powershell
& $shramiiPython -B -X utf8 -m pytest -q tests
& $shramiiPython -B -X utf8 -m app.ui.simulator
```

Hosted PostgreSQL tests are intentionally skipped in this offline run. The eight mandatory simulator cases should report their observed pass/fail results.

**2. Launch the local workspace.**

```powershell
& $shramiiPython -B -X utf8 -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Open **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** for the interactive service desk, [API documentation](http://127.0.0.1:8000/docs) for Swagger, or [health](http://127.0.0.1:8000/health). The reviewer workspace is available only in mock mode. Stop the foreground server with Ctrl+C in the same terminal.

**3. Try the bilingual appointment flow.** Choose **Reset Demo**, then send a synthetic request, for example:

- English: `My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM.`
- Hindi (Roman): `Mera fridge thanda nahi ho raha hai. Durgapur Market ke paas mera ghar hai. Kal subah 10 baje technician chahiye.`

Review the extracted fault, landmark and proposed time. The preview itself does not book. Use the keypad controls: **1** confirms, **2** cancels and **3** requests rescheduling. For rescheduling, enter `Tomorrow at 11:00` and review the observed booking result. Open **Agent Activity** to inspect the executed workflow stages.

**4. Exercise the guardrails and evidence layer.**

| Try this | Expected behavior |
|---|---|
| Ask service hours | Source-backed FAQ response with evidence ID |
| Ask an unknown toaster repair cost | Abstain; no invented price |
| Report a burning smell | Human handoff; no booking mutation |
| Ask for an ambiguous time | Clarify instead of choosing a guessed slot |
| Say `Do not call me again` | Record opt-out and suppress subsequent simulated contact |

**5. Expand Test Scenarios** and run E01–E08. These use independent fixture sessions, so they do not mutate your manual conversation. Inspect the observed outcome and compare it with the [acceptance matrix](docs/ACCEPTANCE_MATRIX.md).

**6. Optional browser speech.** Recognition starts only on an explicit click in the voice controls. Choose Hindi or English, consent to possible browser-provider audio processing, review the editable transcript and press **Send**. Text remains available when the microphone is denied or unsupported. The app receives submitted text, does not record audio, and uses an available local browser voice for optional reply playback. Physical microphone and audible-output verification remain manual checks; simulated recognition is not real telephony.

## What the project does

| Capability | Implementation |
|---|---|
| Appointment conversation | Hindi/English extraction, explicit missing-field clarification, simulated keypad actions |
| Scheduling | Claim, confirm, cancel, reschedule, bounded hold expiry, eligible waitlist refill and retry-safe request results |
| Booking integrity | PostgreSQL transactions, unique active technician/time constraint, ownership checks; in-memory equivalent for offline fixtures |
| Retrieval | Curated bilingual FAQ and price records, pgvector cosine ranking in hosted mode, lexical checks and abstention |
| Safety | Urgent appliance issue handoff, unclear-input refusal, contact opt-out and suppression |
| Evidence | MongoDB transcripts, structured extraction and decisions; opt-in redacted LangSmith traces |
| Reviewer experience | FastAPI-served local interface, text simulator, optional browser speech, independently runnable scenario panel |

The project was built incrementally: documentation and fixtures → deterministic scheduling → LangGraph agents → retrieval and guardrails → isolated hosted storage → verifiable traces/model checks → interactive reviewer. See [development phases](docs/PHASES.md) and [worklog](docs/WORKLOG.md) for evidence of each checkpoint.

## Technology stack

**Core:** `Python` · `FastAPI` · `Uvicorn` · `LangGraph` · `LangChain` · `Pydantic`

**Data:** `PostgreSQL` · `Neon` · `pgvector` · `MongoDB Atlas` · `psycopg2` · `PyMongo` · `JSON / JSONL`

**AI and observability:** `Gemini 3.5 Flash-Lite (optional)` · `LangSmith (optional)` · `Deterministic extraction` · `Grounded RAG` · `Human handoff`

**Interface and verification:** `HTML` · `CSS` · `JavaScript` · `Browser Speech APIs` · `pytest` · `Chromium browser regressions` · `Ruff targeted checks`

All direct dependency pins are in [requirements.txt](requirements.txt). The optional Gemini verifier is separate from the offline browser reviewer, not required for the mock booking flow. No Redis cache, payment system, actual phone dialer or production deployment is required for this assignment.

### Technician schedule calendar

The reviewer now has a session-scoped day/week calendar with date navigation, technician filtering and actual booking, reschedule and cancellation updates. Empty days explicitly do not guarantee availability. The schedule remains derived from the current isolated mock session, not a second booking authority.

![Actual synthetic weekly calendar screenshot](docs/evidence/calendar-week.png)

[Calendar walkthrough](docs/UI_DEMO_GUIDE.md)

## Architecture

### 1. System context and storage boundaries

The same workflow is used in different execution modes. Offline fixtures are safe to explore; the hosted verification uses explicitly configured synthetic stores. Language-model output is never the booking authority.

```mermaid
flowchart TB
    U["Reviewer: English / Hindi text or reviewed transcript"] --> UI["Local service desk / CLI"]
    UI --> API["FastAPI + Pydantic request boundary"]
    API --> LG["LangGraph workflow"]
    LG --> IA["Validated extraction + guardrails"]
    IA -. "Opt-in separate verifier" .-> LLM["Gemini Flash-Lite"]
    LG --> SCH["Deterministic booking service"]
    LG --> RET["Grounded FAQ / price retrieval"]
    LG --> AUD["Conversation and decision audit"]
    SCH --> MO["Mock in-memory scheduler"]
    SCH --> PG[("Neon PostgreSQL")]
    RET --> JSON["Offline JSON fixtures"]
    RET --> PGV[("PostgreSQL + pgvector")]
    AUD --> MM["Mock audit store"]
    AUD --> MDB[("MongoDB Atlas")]
    LG -. "Explicit redacted tracing" .-> LS["LangSmith Local"]
    SCH --> OUT["Observed result or human handoff"]
    RET --> OUT
    OUT --> UI
    classDef edge fill:#e0f2fe,color:#0c4a6e,stroke:#0284c7
    classDef logic fill:#dcfce7,color:#14532d,stroke:#16a34a
    classDef store fill:#fef3c7,color:#78350f,stroke:#d97706
    class U,UI,API edge
    class LG,IA,SCH,RET,AUD,OUT logic
    class MO,PG,JSON,PGV,MM,MDB,LS,LLM store
```

### 2. Agent routing and decision flow

Keypad choices are interpreted as intent, not as a successful booking. Missing or urgent information is resolved before a mutation. FAQ answers and opt-out processing are distinct from booking actions.

```mermaid
flowchart TD
    START(["Start simulated turn"]) --> OPT{"Contact suppressed?"}
    OPT -->|Yes| STOP(["End without new outbound call"])
    OPT -->|No| ENTRY{"Text or keypad?"}
    ENTRY -->|Text| INF["Information agent: validate fields"]
    ENTRY -->|Keypad| CALL["Calling agent: 1 / 2 / 3 or invalid / no answer"]
    CALL -->|Invalid or no answer| END["Record unchanged outcome"]
    CALL -->|Cancel| SCH["Scheduling agent + deterministic service"]
    CALL -->|Confirm or reschedule| INF
    INF -->|Missing field| CLARIFY["Clarify, no mutation"]
    INF -->|Urgent or unresolved| HUMAN["Human handoff"]
    INF -->|FAQ or price| RAG["Evidence retrieval or abstention"]
    INF -->|Opt-out| SUP["Record contact preference"]
    INF -->|Preview only| DONEPRE["Return slot proposal, no mutation"]
    INF -->|Valid scheduling intent| SCH
    SCH -->|Slot or ownership blocked| HUMAN
    SCH -->|Transaction or mock mutation succeeds| DONE["Return observed booking result"]
    END --> LOG["Record synthetic evidence"]
    DONEPRE --> LOG
    CLARIFY --> LOG
    HUMAN --> LOG
    RAG --> LOG
    SUP --> LOG
    DONE --> LOG
    LOG --> FIN(["Return to reviewer or end turn"])
    classDef decision fill:#fff7ed,color:#7c2d12,stroke:#ea580c
    classDef process fill:#e0f2fe,color:#0c4a6e,stroke:#0284c7
    classDef caution fill:#fee2e2,color:#7f1d1d,stroke:#dc2626
    class OPT,ENTRY decision
    class CALL,INF,SCH,RAG,SUP,LOG,DONE,DONEPRE process
    class HUMAN,CLARIFY,STOP caution
```

### 3. Booking transaction and request replay

PostgreSQL enforces consistency even when two requests compete. A request ledger binds the operation to the payload and preserves the original result; the current schedule is read separately.

```mermaid
sequenceDiagram
    participant R as Reviewer / caller
    participant A as Booking API / scheduling service
    participant P as PostgreSQL transaction
    participant W as Waitlist
    R->>A: Explicit action + customer/slot + idempotency key
    A->>P: Validate operation and read request ledger
    alt Existing key and matching payload
        P-->>A: Original recorded result (no second mutation)
    else New request
        A->>P: Check ownership, hold identity, active-slot constraint
        alt Valid slot or authorized cancellation / move
            opt Eligible vacated-slot refill
                P->>W: Select eligible customer within transaction
                W-->>P: Refill decision
            end
            P->>P: Persist mutation and request result atomically
            P-->>A: Committed outcome
        else Rejected or conflicting request
            P-->>A: Recorded failure or rollback
        end
    end
    A-->>R: Actual result / reason / handoff
    R->>A: GET schedule/tomorrow for current state
```

See the [technical design](docs/DESIGN.md), [TRD](docs/TRD.md) and [one-page integration design](docs/INTEGRATION.md) for interface contracts, no-code handoff and failure behavior.

## Data and safety boundaries

| Store | What it owns |
|---|---|
| PostgreSQL | Locations, skills, technicians, customers, visits, request ledger, waitlist, call responses and approved retrieval corpus |
| MongoDB | Synthetic transcripts, validated extraction documents and decisions linked by session ID |
| Offline fixtures | Ten confirmed visits for tomorrow, three technicians, four waiting-list customers, four mock locations, curated FAQ/price records and ten bilingual training examples |

- Asia/Kolkata is used for user-facing times; booking mutations require explicit valid inputs and ownership. A held slot is confirmed only using its returned hold identity.
- A reschedule secures the target and closes the original visit atomically. If the target is occupied, the original booking remains intact. An identical request key/payload replays the recorded result; a different operation or payload must not silently reuse that key.
- Unknown prices, ambiguous requests and urgent cases are handled conservatively. The system does not provide repair instructions or claim that an escalation reached a real person.
- Use synthetic data only. No live customer calls, real addresses, payment processing or production deployment. Keep `.env` ignored; optional speech recognition may use the browser provider. See [guardrails](docs/GUARDRAILS.md).

## Verification and test results

The following are **recorded results**, with the latest published runtime verified on 29 December 2026. Earlier hosted database/model/trace evidence and voice checkpoints remain separate; they were not all rerun on the final runtime. Run the corresponding commands above to verify your own setup.

| Check | Recorded result | Scope |
|---|---:|---|
| Latest offline unit/integration tests | **276 passed** | Actual Windows localhost stage and both hosted Offline quality CI runs for PR #14 (hosted PostgreSQL is not part of this suite) |
| Earlier full offline pytest (`tests`, 28 Dec) | 142 passed / 10 skipped | Historical voice checkpoint; hosted PostgreSQL tests intentionally skipped |
| Mandatory E01–E08 simulator | **8/8 passed** | Isolated deterministic synthetic scenarios |
| Earlier reviewer API regressions | 22 passed | Subset of historical offline suite; not additive |
| PostgreSQL concurrency | **11 passed** | Earlier separate Neon run, disposable schema; not rerun after reviewer/speech updates |
| Browser interaction | **Passed** | Actual Windows localhost per-stage reviewer, all eight scenario buttons, calendar day/week/filter/confirm/reschedule/cancel/reset/mobile; prior voice fallback tests are historical |
| Actual hosted graph and RAG | **Passed (recorded)** | Neon + Atlas booking, handoffs, reschedule/replay, opt-out, evidence retrieval |
| Actual Gemini extraction | **2/2 final checks passed** | Synthetic English + Hindi fields; bounded lexical equivalence, separate opt-in verifier |
| LangSmith reviewer traces | **2 verified** | Booking and urgent handoff, 17 redacted spans, signed-out access checked |
| Bilingual fixtures | **10 validated** | Five English and five Hindi JSONL examples |
| Clean dependency gate (29 Dec) | **Passed** | Fresh local Windows Python 3.13.17 and hosted Windows Offline quality gate, pinned install and `pip check` exit 0 |
| Real microphone / audible output | **Not verified** | Manual device check; no live telephony claim |

### Eight mandatory edge cases

| ID | Scenario | Recorded simulator outcome |
|---|---|---|
| E01 | Invalid keypad input `7` | PASS — booking unchanged |
| E02 | No answer | PASS — no false confirmation |
| E03 | Customer confirms, then cannot be home | PASS — cancellation/change of intent handled |
| E04 | Ambiguous time | PASS — clarify/handoff, no guessed booking |
| E05 | Requested slot occupied | PASS — collision rejected |
| E06 | Burning smell | PASS — urgent handoff, no booking mutation |
| E07 | Unknown repair cost | PASS — grounded abstention |
| E08 | Do not call again | PASS — opt-out and follow-up suppression |

[Full acceptance matrix](docs/ACCEPTANCE_MATRIX.md) · [Evaluation design](docs/EVALS.md) · [Execution log and exact commands](docs/WORKLOG.md) · [Offline quality gate](docs/OFFLINE_QUALITY_GATE.md) · [Hosted PR #14 CI](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/actions/runs/52469433604)

## Hosted database checks

These steps are **optional for local review** and require an authorized synthetic database setup. Do not run them against production or customer data. Keep credentials in ignored `.env` or process variables; see [`.env.example`](.env.example). The original verified environment used dedicated disposable Neon schemas and Atlas synthetic evidence.

```powershell
$env:SHRAMII_TEST_POSTGRES = 'true'
& $shramiiPython -B -X utf8 -m pytest -q tests/concurrency
$env:APP_ENV = 'demo'
$env:MOCK_MODE = 'false'
& $shramiiPython -B -X utf8 -m app.ui.verify_live
```

The isolated verifier creates and removes its own PostgreSQL schemas and uses direct Neon connections with only the selected application schema active. It reads back the synthetic booking, audit data and safety handoffs; synthetic Atlas evidence is retained for verification. pgvector is needed for hosted retrieval. For a dedicated authorized live API schema, set `SHRAMII_POSTGRES_SCHEMA` and provision it explicitly using `& $shramiiPython -m db.provision --schema $env:SHRAMII_POSTGRES_SCHEMA` before live startup. Do not provision an unrelated shared schema.

### Complete external evidence

The two existing authentic, redacted trace links are below. Reuse them instead of regenerating traces for the video. The worklog records the actual events and limitations. For an optional destination-only trace preflight, configure the existing authorized PAT locally with `LANGSMITH_AGENT_ID=shramii-assignment`, `LANGSMITH_AGENT_ENVIRONMENT=local`, and `LANGSMITH_ENDPOINT=https://api.smith.langchain.com`, then run `& $shramiiPython -B -X utf8 -m app.ui.verify_live --trace-preflight`. Do not expose credentials.

For the separate real Gemini check, confirm in the project's [Google AI Studio quota page](https://aistudio.google.com/rate-limit) that Free Tier, unlinked billing and active quota are available. With demo settings, explicitly set `GOOGLE_LLM_ENABLED=true` and `GOOGLE_LLM_MODEL=gemini-3.5-flash-lite` and run `& $shramiiPython -B -X utf8 -m app.ui.verify_gemini --free-tier-verified`. The verifier uses bounded synthetic inputs, stops on rejected/invalid results, and does not run in the local browser demo.

## Project structure

```text
shramii-voice-ai-agent/
├── app/
│   ├── agents/            # calling, information and scheduling logic
│   ├── api/               # FastAPI routes and reviewer entry point
│   ├── llm/               # optional structured Gemini adapter
│   ├── schemas/           # validated request, response and extraction types
│   ├── services/          # booking, rescheduling, retrieval, guardrails
│   ├── ui/                # local reviewer, simulator and evidence verifiers
│   └── workflow/          # LangGraph graph, routing and shared state
├── db/                    # schemas, seed, transactions, document store, isolation
├── knowledge/             # synthetic FAQ and price records
├── training/              # 10 bilingual JSONL examples
├── tests/                 # unit, integration, concurrency and browser checks
├── docs/                  # design, requirements, evidence and demo guides
├── .env.example           # configuration names, no keys
├── AGENTS.md              # development/review instructions
└── requirements.txt       # pinned dependencies
```

## Documentation

| Area | Read next |
|---|---|
| Product requirements | [PRD](docs/PRD.md) · target problem, user flows and acceptance criteria |
| Technical requirements | [TRD](docs/TRD.md) · stack, interfaces, constraints and failure behavior |
| Architecture and data | [Design](docs/DESIGN.md) · [Integration design](docs/INTEGRATION.md) · [Decisions](docs/DECISIONS.md) |
| Delivery and implementation | [Phases](docs/PHASES.md) · [Repository map](docs/REPO_MAP.md) · [Worklog](docs/WORKLOG.md) |
| QA and safety | [Acceptance matrix](docs/ACCEPTANCE_MATRIX.md) · [Evaluation](docs/EVALS.md) · [Guardrails](docs/GUARDRAILS.md) · [Release gates](docs/GO_NO_GO.md) |
| Setup and configuration | [SETUP.md](SETUP.md) · downloads, pinned dependencies, optional credentials, test commands and troubleshooting |
| Reviewer and video | [Task submission](TASK_SUBMISSION.md) · [UI demo guide](docs/UI_DEMO_GUIDE.md) · [Three-minute demo script](docs/DEMO_SCRIPT.md) · [Submission checklist](docs/SUBMISSION.md) |

## Submission deliverables

| Deliverable | Status / link |
|---|---|
| Repository and installation | [Source repository](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent) · [Complete setup](SETUP.md) · [Quick installation](#installation) |
| Three-minute YouTube demo | **Pending actual text-workflow video URL and optional voice walkthrough URL** · [Video entries and evidence index](TASK_SUBMISSION.md) · [Recording guide](docs/DEMO_SCRIPT.md) |
| Task-by-task reviewer evidence | [Task submission report with 11 screenshots](TASK_SUBMISSION.md) · manual walkthrough distinguished from the eight mandatory automated cases |
| Successful booking trace | [Open original redacted trace](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r) |
| Urgent handoff trace | [Open original redacted trace](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r) |
| Workflow + one-page integration design | [Integration design](docs/INTEGRATION.md) |
| E01–E08 and test evidence | [Acceptance matrix](docs/ACCEPTANCE_MATRIX.md) · [Worklog](docs/WORKLOG.md) |
| Bilingual 10-example dataset | [training/bilingual.jsonl](training/bilingual.jsonl) |
| PostgreSQL schedule / MongoDB handoff queries | [Recording script and queries](docs/DEMO_SCRIPT.md) |

**Readiness:** the local reviewer demo has recorded GO evidence. Seven scoped issues are closed: #1, #2, #3, #5, #6, #7 and #9. [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4) remains open for fresh disposable database audit evidence, and [#8](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/8) for the final video. #1's opt-out failure safety policy is merged and tested offline; pending suppression is process-local, not durable across restart. Final submission still requires the actual recording, verification that the video and trace links work for the reviewer, and applicant review. Independent release sign-off remains open. No production readiness or live-call claim is made.
