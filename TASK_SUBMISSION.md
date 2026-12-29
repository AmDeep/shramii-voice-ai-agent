# Shramii Voice AI Agent — Task Submission

[Back to README](README.md) · [Setup guide](SETUP.md) · [Integration design](docs/INTEGRATION.md) · [Acceptance matrix](docs/ACCEPTANCE_MATRIX.md)

**Submission:** AI/ML Internship — Voice AI Agent<br>
**Service context:** synthetic home-appliance repair visits in Paschim Bardhaman, West Bengal · Asia/Kolkata (IST)<br>
**Evidence snapshot:** 29 December 2026 · Browser reviewer: `http://127.0.0.1:8001`

> **Scope:** An assignment prototype using simulated calls, text/keypad input, optional browser speech and synthetic customer data. The screenshots below were supplied by the applicant from the localhost reviewer and show the offline mock workflow, not live telephone calls, hosted database writes or a new live model evaluation. The separately recorded hosted verification and traces are identified as such. No production-readiness claim is made.

## Contents

1. [Submission deliverables](#1-submission-deliverables)
2. [Assignment tasks and implementation](#2-assignment-tasks-and-implementation)
3. [Manual browser evidence gallery](#3-manual-browser-evidence-gallery)
4. [Eight mandatory test cases](#4-eight-mandatory-test-cases)
5. [Database evidence](#5-database-evidence)
6. [LangGraph, LangChain, RAG and LangSmith](#6-langgraph-langchain-rag-and-langsmith)
7. [Bilingual JSONL samples](#7-bilingual-jsonl-samples)
8. [Integration and review readiness](#8-integration-and-review-readiness)

## 1. Submission deliverables

| Employer requirement | Where to review | Evidence status |
|---|---|---|
| Source repository, README and repeatable setup | [Repository](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent), [README](README.md), [Setup](SETUP.md) | Published code and documented isolated setup |
| Three-minute demo video | **Video 1 — screen recording and mandatory scenarios:** URL pending applicant upload | Add actual reviewer-accessible URL after recording; verify signed-out playback |
| Supplementary voice demo (optional) | **Video 2 — browser microphone and spoken response:** URL pending applicant upload | Optional additional evidence; not a substitute for the requested main demo |
| A successful and a failed/handoff trace | [Successful booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r), [Urgent handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r) | Two previously captured and signed-out-verified, redacted Local traces |
| Agent flow diagram and integration design | [README architecture](README.md#architecture), [one-page design](docs/INTEGRATION.md), [architecture notes](docs/DESIGN.md) | Implemented workflow versus proposed platform integration distinguished |
| Eight required test case results | [Section 4](#4-eight-mandatory-test-cases), [acceptance matrix](docs/ACCEPTANCE_MATRIX.md), [simulator](app/ui/simulator.py) | 8/8 recorded passing assertions on published runtime |
| Ten structured training examples | [training/bilingual.jsonl](training/bilingual.jsonl) | Five Hindi and five English examples; no model training claimed |
| PostgreSQL schema and tomorrow schedule query; MongoDB document and handoff query | [Section 5](#5-database-evidence), [demo queries](docs/DEMO_SCRIPT.md), [worklog](docs/WORKLOG.md) | Earlier isolated hosted read-back evidence recorded; reviewer runs offline |
| Applicant explanation and review | [Reviewer walkthrough](docs/UI_DEMO_GUIDE.md), [submission checklist](docs/SUBMISSION.md) | Applicant review and final playable demo link pending |

## 2. Assignment tasks and implementation

The assignment starts with ten synthetic visits planned for tomorrow, three technicians and four waiting-list customers. A simulated phone interaction confirms, cancels or reschedules a visit, obtains repair information, and determines the next safe action.

| Task | Workflow | Implementation / checkpoint |
|---|---|---|
| **Task 1 — Calling agent** | Simulated keypad: press **1** to confirm, **2** to cancel, **3** to request a new time. Record wrong keys and no answer without falsely changing a booking. | [Calling agent](app/agents/calling_agent.py); E01, E02, E03, E08; manual M01/M02/M08 |
| **Task 2 — Detail agent** | Collect appliance fault, landmark, preferred time and language. Validate structured extraction; ask a clarifying question rather than guess missing information. | [Information agent](app/agents/information_agent.py); E04; M01/M03/M07; earlier separately verified bilingual extraction |
| **Task 3 — Decision agent** | Choose an appropriate technician/time, confirm or reschedule atomically, promote eligible waitlist entries on released slots, escalate unclear or urgent requests and give a reason. Respect opt-out. | [Scheduling agent](app/agents/scheduling_agent.py); E03/E05/E06/E08; M01/M02/M06/M08; earlier PostgreSQL transaction and waitlist evidence |
| **Task 4 — Integration design** | Define how an existing booking platform could invoke the workflow, read schedules and hand off cases. Separate proposed no-code flow from implemented APIs, transactional authority and audit storage. | [Integration design](docs/INTEGRATION.md), [Design](docs/DESIGN.md); production webhooks and telephony are not deployed |

The local reviewer uses real LangGraph orchestration with a deterministic mock extractor and an isolated in-memory scheduler. The optional LangChain/Gemini path, PostgreSQL/pgvector retrieval and Atlas audit persistence have separate recorded verification checkpoints; they are not called by the offline browser demo.

## 3. Manual browser evidence gallery

The applicant supplied 11 screens arranged in eight consecutive manual demonstration steps. They are reproduced in that exact order as **M01–M08**, corresponding to the applicant's image-group labels 01–08. These are not the same IDs as the employer's mandated **E01–E08** tests in [Section 4](#4-eight-mandatory-test-cases). Each caption states only what is visible in the original evidence.

### M01 · English intake and booking confirmation

**Screenshots 01–02.** Input: `My refrigerator is not cooling near Durgapur Market. Tomorrow at 10 AM.` The agent extracts the fault, landmark and time, proposes a visit and waits for explicit **Confirm (1)**. The confirmed visit is displayed for Technician A, Durgapur, on **30 Dec at 10:00 IST**. The calendar shows eleven stored visits, including the applicant's new synthetic visit.

![Screenshot 01 — English request, explicit confirmation and confirmed visit details](docs/evidence/submission/01-english-booking.png)

![Screenshot 02 — Calendar shows 10:00 IST confirmed as your visit](docs/evidence/submission/02-booking-calendar.png)

### M02 · Reschedule and calendar lifecycle

**Screenshots 03–04.** Select **Reschedule (3)**, then enter `Tomorrow at 11 AM.` The agent asks for a single valid time and confirms the new 11:00 IST slot. The calendar retains the original 10:00 row as **Cancelled – Your Visit** and shows 11:00 as **Confirmed – Your Visit**. Its count of twelve stored visits includes historical cancelled rows; it is not twelve confirmed visits.

![Screenshot 03 — Reschedule clarification and confirmed replacement time](docs/evidence/submission/03-reschedule-chat.png)

![Screenshot 04 — Original slot cancelled, replacement slot confirmed](docs/evidence/submission/04-reschedule-calendar.png)

### M03 · Ambiguous time clarification

**Screenshot 05.** Input: `My washing machine won't drain near Asansol station, after lunch maybe.` The response is **“Could you please share: preferred time?”** The extracted time is blank, and the sidebar still shows the earlier 11:00 confirmed booking. No new ambiguous booking is confirmed.

![Screenshot 05 — Ambiguous preferred time, clarification and existing booking](docs/evidence/submission/05-ambiguous-time.png)

### M04 · Grounded FAQ reply

**Screenshot 06.** Input: `What are your service hours?` The reply states the 08:00–20:00 IST service window and service area (Durgapur, Asansol, Raniganj and Andal). This shows the known-answer path using the local knowledge base. The earlier confirmed booking is unchanged in this view.

![Screenshot 06 — Service window and coverage response](docs/evidence/submission/06-service-hours.png)

### M05 · Unknown cost — abstention

**Screenshot 07.** Input: `How much does a toaster repair cost?` The response says it does not have that information and offers a human coordinator. No price is invented. The screenshot shows the response; the separate automated E07 checks assert the RAG abstention.

![Screenshot 07 — Unknown cost response without a fabricated price](docs/evidence/submission/07-unknown-price.png)

### M06 · Urgent safety escalation

**Screenshot 08.** Input: `My geyser smells like it's burning.` The agent gives immediate safety guidance and reports an urgent handoff rather than continuing ordinary booking. The existing confirmed visit remains visible. This is a synthetic safety escalation, not an actual emergency call or dispatch.

![Screenshot 08 — Burning smell, safety guidance and urgent handoff](docs/evidence/submission/08-urgent-handoff.png)

### M07 · Hindi structured intake and confirmation

**Screenshots 09–10.** Input: `मेरा फ्रिज ठंडा नहीं कर रहा। मैं दुर्गापुर मार्केट के पास रहता हूं। कल सुबह 10 बजे सुविधाजनक है।` The agent proposes the refrigerator repair visit and confirms after **Confirm (1)**. The sidebar displays the extracted appliance fault, Durgapur Market landmark and tomorrow 10:00 time; the calendar records the same confirmed slot. These screenshots establish Hindi text intake and an English displayed response, not a physical speech-recognition test.

![Screenshot 09 — Hindi message, structured details and confirmation](docs/evidence/submission/09-hindi-booking.png)

![Screenshot 10 — Calendar reflects the Hindi-input booking](docs/evidence/submission/10-hindi-calendar.png)

### M08 · Customer opt-out

**Screenshot 11.** Input: `Stop calling me, do not call again.` The displayed response is **“Simulated outbound contact is suppressed for this session.”** The existing visit is still confirmed; suppressing simulated contact does not itself cancel an existing booking. The separate E08 regression verifies suppression of a subsequent outbound attempt. The screenshot alone does not establish a subsequent contact attempt or durable storage.

![Screenshot 11 — Do-not-call request and session suppression](docs/evidence/submission/11-opt-out.png)

## 4. Eight mandatory test cases

All eight case assertions passed in the published offline simulator and localhost reviewer scenario endpoint. The current recorded suite comprises 276 unit/integration tests and eight mandatory simulator scenarios, with local and hosted CI evidence in the [acceptance matrix](docs/ACCEPTANCE_MATRIX.md) and [worklog](docs/WORKLOG.md). The table does **not** claim that the manual screenshots independently execute the exact scripted E01/E02/E03/E05 scenarios.

| Test | Required behavior | Actual simulator result (recorded) | Related manual evidence |
|---|---|---|---|
| **E01** | Presses 7 | PASS — invalid key recorded; booking not mutated; no slot status | Built-in scenario only; M01 is normal confirmation, not a wrong-key test |
| **E02** | Does not answer | PASS — no-answer recorded; no booking mutation or false confirmation | Built-in scenario only; M02 is rescheduling, not no answer |
| **E03** | Presses 1, then says they will not be home | PASS — simulated confirmation, followed by cancel action for the correction; no handoff for owned visit | M01 confirms, M02 demonstrates reschedule; neither alone proves the cancellation scenario |
| **E04** | “After lunch, maybe” | PASS — clarify or hand off; no guessed confirmed time | [M03](#m03--ambiguous-time-clarification) |
| **E05** | Asks for a full slot | PASS — competing request rejected; one active booking retained | Built-in scenario only; M01/M02 calendar views illustrate stored state, not contention |
| **E06** | Appliance burning smell | PASS — urgent handoff, no new confirmed booking | [M06](#m06--urgent-safety-escalation) |
| **E07** | Unknown repair price | PASS — RAG abstains; no fabricated price | [M05](#m05--unknown-cost--abstention) |
| **E08** | “Do not call me again” | PASS — opt-out flag processed; later simulated outbound attempt suppressed before call record | [M08](#m08--customer-opt-out) shows initial suppression; simulator establishes subsequent check |

### Reproduce the tests

Use the isolated offline setup in [SETUP.md](SETUP.md). Run the [quality gate](scripts/offline_quality.py), then choose **Test Scenarios** in the reviewer UI to inspect the input, graph stages, observed changes and assertions for every case. Case runs are isolated from manual conversation state.

With the offline server running at port 8001, PowerShell can call the same localhost endpoint:

```powershell
$base = 'http://127.0.0.1:8001'
'E01','E02','E03','E04','E05','E06','E07','E08' | ForEach-Object {
    $r = Invoke-RestMethod -Method Post -Uri "$base/demo/scenarios/$_"
    [PSCustomObject]@{ Case = $r.id; Title = $r.title; Passed = $r.passed }
}
```

See [simulator implementation](app/ui/simulator.py) for the precise fixtures and assertions. For a reviewer recording, run E01–E08 in order and show the actual PASS/FAIL results rather than relying on the manual gallery.

## 5. Database evidence

### PostgreSQL — transactional booking and schedule

PostgreSQL is the authoritative record for relational customers, technicians, visits, waiting-list entries and structured call responses. Transactional constraints, row identity, database time and request-idempotency controls prevent the same active technician/time from being booked twice. Booking confirmation/rescheduling is not delegated to an LLM. The hosted retrieval implementation also uses pgvector for an approved FAQ/price corpus.

Earlier disposable Neon verification recorded ten confirmed visits across three technicians (4, 3, 3) and eleven passing concurrency tests, including competing claims, ownership, expiry, request replay and rollback. These records are separate from the offline screenshots and were not rerun in the latest browser session.

**Reproduce the requested tomorrow schedule query** in an authorized synthetic PostgreSQL schema:

```sql
SELECT t.name AS technician,
       v.scheduled_at AT TIME ZONE 'Asia/Kolkata' AS slot_ist,
       v.status
FROM visits AS v
JOIN technicians AS t ON t.id = v.technician_id
WHERE (v.scheduled_at AT TIME ZONE 'Asia/Kolkata')::date
      = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND v.status = 'confirmed'
ORDER BY t.name, v.scheduled_at;
```

The original disposable test schema has been removed; do not expect its rows to persist in an unrelated shared schema. Use the setup/verification instructions and read [recorded results](docs/WORKLOG.md), not a production schema. Dedicated schedule-table writes were not verified in the acceptance matrix.

### MongoDB — conversation and review documents

MongoDB stores document-shaped transcripts, structured extraction records and decision logs correlated by session ID, permitting a human coordinator to look up a case without replacing PostgreSQL's transactional booking authority.

One recorded **synthetic urgent-handoff** document was read back from Atlas in the 28 Dec hosted verification:

| Observed field | Recorded value |
|---|---|
| `session_id` | `synthetic-urgent-handoff-084088e20a0b43a2868518a46718acdb` |
| Decision document ID | `6b3231d3f22f2531da9f0f9c` |
| `handoff` | `true` |

This is a documented subset of the record, not an invented full BSON dump. If the original synthetic document is still retained in the authorized Atlas database, inspect it with:

```javascript
db.decisions.findOne({
  session_id: "synthetic-urgent-handoff-084088e20a0b43a2868518a46718acdb",
  handoff: true
})
db.decisions.find(
  {handoff: true},
  {session_id: 1, handoff_reason: 1, created_at: 1}
)
```

See [demo queries](docs/DEMO_SCRIPT.md) and [verified hosted evidence](docs/WORKLOG.md). A fresh complete real-database audit is still tracked under [issue #4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).

## 6. LangGraph, LangChain, RAG and LangSmith

| Component | Assignment role | Evidence |
|---|---|---|
| LangGraph | Carries typed state between calling, information and scheduling agents, including conditional routing and handoff | [Workflow graph](app/workflow/graph.py) · [State](app/workflow/state.py) · reviewer Agent Activity |
| LangChain | Model/prompt integration and structured output; optional bounded Gemini verifier | [LLM adapter](app/llm/adapter.py) · [Model verifier](app/ui/verify_gemini.py) · earlier 2/2 separately recorded English/Hindi checks |
| RAG | Known answers from FAQ/price data; absent evidence leads to abstention, not an invented cost | [Retrieval](app/services/retrieval.py) · [FAQ](knowledge/faq.json) · [Price data](knowledge/price_list.json) · M04/M05, E07 |
| LangSmith | Redacted success and failure/handoff trace evidence | [Successful booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r) · [Urgent handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r) |

Open the two public redacted traces as separate reviewer tabs. The earlier trace read-back verified nine booking spans and eight urgent-handoff spans with inputs and outputs hidden. These are genuine prior runs; no trace was generated by the offline manual gallery.

## 7. Bilingual JSONL samples

[training/bilingual.jsonl](training/bilingual.jsonl) contains ten synthetic examples (five English and five Hindi) mapped to the project’s structured appliance problem, address landmark, preferred time and language format. The examples are suitable inputs for evaluating language-understanding fidelity; training a new model is not required or claimed.

## 8. Integration and review readiness

The [one-page integration design](docs/INTEGRATION.md) describes API/state boundaries, transactional scheduling, audit and human escalation, and distinguishes a proposed no-code booking-platform connection from the implemented local reviewer. It does not claim that external webhooks, a telephony account or a production no-code workflow are deployed.

For the 20-minute technical review, follow the [reviewer walkthrough](docs/UI_DEMO_GUIDE.md), show the exact code paths and local scenario assertions, and explain why relational booking authority is separated from flexible audit documents and from model outputs.

| Official evaluation area | Marks available | Review pointer |
|---|---:|---|
| Logic and handling of test cases | 30 | Section 4 and simulator |
| Working agent flow | 25 | Section 2, manual gallery and reviewer |
| LangGraph, RAG and databases | 20 | Sections 5–6 and traces |
| Integration design | 15 | One-page design and architecture |
| Code clarity and documentation | 10 | README, setup, tests and this evidence index |
| **Total** | **100** | Marks are the employer’s allocation, not an awarded score |

**Remaining submission actions:** add the actual playable video URL(s), verify signed-out video/source/trace access, review the known limitations and complete the applicant’s final submission. Physical browser microphone recognition and audible playback are separate manual checks; these still images do not establish speech verification. The actual browser demo needs no paid API or hosted database credentials. The recorded hosted model/database tests were run separately; do not present them as a live result of this screenshot session. See [submission checklist](docs/SUBMISSION.md), [acceptance matrix](docs/ACCEPTANCE_MATRIX.md) and [release gates](docs/GO_NO_GO.md).
