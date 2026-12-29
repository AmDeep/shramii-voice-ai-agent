# Product requirements | Shramii Voice AI Agent

> **Product:** Bilingual appliance-repair appointment assistant
> **Release scope:** Internship assignment prototype · synthetic customers only
> **Status:** Implemented and tested prototype; final submission review pending
> **Evidence baseline:** Recorded verification through 28 December 2026

[Technical requirements](TRD.md) · [Architecture](DESIGN.md) · [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Test evidence](WORKLOG.md) · [Submission](SUBMISSION.md)

## Contents

1. [Product vision](#1-product-vision)
2. [Users and journeys](#2-users-and-journeys)
3. [Functional requirements](#3-functional-requirements)
4. [Safety and quality requirements](#4-safety-and-quality-requirements)
5. [Acceptance scenarios](#5-acceptance-scenarios)
6. [Evidence and release criteria](#6-evidence-and-release-criteria)
7. [Scope boundaries and trade-offs](#7-scope-boundaries-and-trade-offs)

## 1. Product vision

A household should be able to confirm an appliance repair, request a new visit, reschedule or cancel an existing appointment, and ask a routine service question in Hindi or English without an operator having to interpret every message manually.

Shramii combines a conversational interface with a deterministic booking authority. The language model can extract what the customer says, but it cannot invent a valid time, override a booking conflict, bypass an opt-out, or supply an unsupported price. A technician receives a usable schedule; a coordinator receives a reason when the assistant cannot proceed safely.

### Assignment priorities

| Evaluation area | Weight | Product response |
| --- | ---: | --- |
| Logic and testing | 30 | Mandatory E01–E08, atomic scheduling, concurrency and replay checks |
| Agent workflow | 25 | Calling, Information and Decision/Scheduling agents with conditional routing |
| Tools, databases and RAG | 20 | LangGraph, LangChain, PostgreSQL/pgvector, MongoDB and LangSmith |
| Integration design | 15 | Thin API and a documented human-review/data handoff |
| Code and documentation | 10 | Reproducible text simulator, reviewer workspace, requirements and evidence |

The geographical scope is Paschim Bardhaman, West Bengal. The prototype uses four mock locality records (Durgapur, Asansol, Raniganj and Andal), three technicians, ten confirmed visits for tomorrow and four waitlisted customers. These are fixtures, not service availability or real customer data.

## 2. Users and journeys

| User | Goal | Success condition |
| --- | --- | --- |
| Household customer | Arrange or change a repair in familiar language | Receives a clear, grounded outcome without an unintended booking |
| Technician | Know tomorrow's assigned visits | Schedule is derived from canonical, time-zone-aware booking records |
| Service coordinator | Identify urgent or unresolved requests | Receives a handoff decision and an actionable reason |
| Technical reviewer | Reproduce the prototype and audit the outcome | Can run the tests, inspect the graph and view genuine evidence |

### Intended journeys

**New booking.** The customer describes the fault, a landmark and the preferred time. Missing information triggers a targeted clarification. Once the inputs are known, the reviewer can inspect a slot proposal before confirming. The scheduler, not the model, creates the booking.

**Appointment management.** Simulated outbound keypad actions record confirmation (1), cancellation (2) or rescheduling (3). An invalid key or no answer is recorded without a booking mutation. Rescheduling requires an existing appointment, its owner and an unambiguous future slot. A blocked target leaves the original visit in place.

**FAQ and price.** A question is answered using the curated synthetic knowledge base, with an evidence ID where supported. A price band is an estimate, not a final quote. No match means abstention rather than a fabricated answer.

**Human review.** Urgent safety issues or unresolved booking ambiguity are escalated with a reason. The prototype records the handoff; it does not perform a real operator notification or an emergency dispatch.

**Contact preferences.** A customer's explicit opt-out prevents subsequent simulated outbound contact. It must not be presented as cancellation of an existing visit.

## 3. Functional requirements

Requirement identifiers retain their original numbering: FR-01 corresponds to R1 in the [acceptance matrix](ACCEPTANCE_MATRIX.md), and so on through FR-26. Requirements are acceptance targets; the evidence matrix and worklog distinguish verified behavior from open items.

### Customer interaction and agent workflow

| ID | Requirement | Acceptance target |
| --- | --- | --- |
| FR-01 | Synthetic, localised fixtures | 10 confirmed visits for tomorrow, 3 technicians, 4 waitlisted customers; four mock locations; no real customer records |
| FR-02 | Calling Agent | Capture keys 1/2/3, invalid key and no-answer outcomes; no invalid/no-answer booking mutation |
| FR-03 | Information Agent | Extract appliance fault, landmark, preferred time and language from Hindi or English; handle corrections and incomplete input |
| FR-04 | Decision/Scheduling Agent | Return reasoned decisions, avoid duplicate slots, refill a released slot when an eligible waiting-list match exists, hand off unsafe/ambiguous cases |
| FR-05 | Agent orchestration | Use LangGraph routing and LangChain structured model extraction; preserve explicit deterministic scheduling boundaries |
| FR-12 | Accessible text simulation | Full journey usable through text and simulated keys; optional speech never required |
| FR-13 | Bilingual examples | Ten validated JSONL rows, five Hindi and five English, for development and review; no fine-tuning |
| FR-16 | Untrusted model output | No free-form model-generated SQL or unrestricted actions; only validated inputs enter deterministic operations |
| FR-22 | Guardrails and provenance | Clarify or abstain when evidence is insufficient; preserve opt-out and escalate urgent/unclear requests |
| FR-23 | Price and safety boundaries | Only synthetic documented price bands; no unsupported repair instructions or confidence guarantees |

### Data, scheduling and reliability

| ID | Requirement | Acceptance target |
| --- | --- | --- |
| FR-06 | Grounded retrieval | Retrieve curated FAQ/price evidence and return source IDs; abstain on unsupported queries |
| FR-08 | Relational persistence | PostgreSQL persists customers, visits, technicians, waiting list, call responses and booking requests; schedule can be queried from visits |
| FR-09 | Document persistence | MongoDB stores synthetic transcripts, validated extraction and decisions in live workflow mode |
| FR-10 | Technician schedule query | Reproduce tomorrow's confirmed visits grouped by technician |
| FR-11 | Audit query | Retrieve a saved MongoDB decision and filter human-handoff records by session/flag |
| FR-17 | Relational geography and skills | Use keyed locations, skills, technicians and scheduling indexes; no per-technician JSON authority |
| FR-18 | Time zone and clock | Asia/Kolkata interpretation; injectable clock for the offline scheduler; database time for holds |
| FR-19 | Atomic mutations and safe retries | Ownership/identity checks, unique active technician/time-slot booking, request replay, atomic cancellation/refill and rescheduling |
| FR-20 | Concurrency | Two competing PostgreSQL requests for one technician/time slot produce exactly one winner |
| FR-21 | Bounded holds | Optional claim hold, expiry and stale-hold rejection; PostgreSQL remains the authority, not Redis |
| FR-25 | Separation of logic | Keep three principal agent roles, typed contracts and deterministic business logic independently testable |

### Review and delivery

| ID | Requirement | Acceptance target |
| --- | --- | --- |
| FR-07 | Genuine trace evidence | One successful booking trace and one unsuccessful/urgent-handoff path from real graph execution; reviewer-accessible links |
| FR-14 | Submission package | Runnable repository, instructions, three-minute recording, two traces, workflow/integration diagrams, E01–E08 results, ten examples and SQL/MongoDB queries |
| FR-15 | Required stack | Python, FastAPI, LangGraph, LangChain, LangSmith, PostgreSQL+pgvector and MongoDB; pinned direct dependencies |
| FR-24 | Synthetic-data and secret protection | Credentials in environment only; template without values; no real customer details in Git or traces |
| FR-26 | Reproducible evaluation | Explicit offline fixture mode; external checks clearly distinguished from mock runs and performed only with authorised configuration |

## 4. Safety and quality requirements

| Quality goal | Acceptance condition |
| --- | --- |
| Correctness | Booking authority returns a recorded outcome; a language model cannot directly mutate a slot |
| Idempotency | Same new request key and same operation/payload replays its recorded result; changed operation/payload is rejected |
| Time handling | No guessed appointment from ambiguous input; dates/times interpreted in Asia/Kolkata |
| Privacy | Synthetic names, landmarks and contact details only; no real call recording; credentials are not committed |
| Reliability | Unsupported price, provider failure, missing input or conflicting slot produces a safe outcome instead of false success |
| Observability | Graph decision, evidence IDs and actual stored audit documents can be inspected; tracing is explicitly enabled only for authorised evidence runs |
| Explainability | Every scheduling/handoff decision has a concise reason; the eight required scenarios are reproducible |
| Accessibility | Full text journey remains available when browser microphone or playback is unsupported or denied |
| Affordability | Offline path requires neither hosted services nor a model key; selected hosted checks are separate, bounded and optional for local review |

The prototype has not established operational throughput, field reliability, production authentication, real-voice accuracy or an SLA. These are future acceptance criteria, not claims supported by the assignment.

## 5. Acceptance scenarios

The CLI simulator and reviewer scenario panel share the same eight mandatory fixture functions. Each local scenario has a fresh in-memory scheduler; selected live database assertions are documented separately.

| ID | Scenario | Required behavior |
| --- | --- | --- |
| E01 | Incorrect keypad input (7) | Record invalid outcome; no booking mutation |
| E02 | No answer | Record no-answer; no false confirmation |
| E03 | Customer confirms, then says they will not be home | Safely correct/cancel the prior commitment; preserve ownership |
| E04 | Ambiguous time ("after lunch, maybe") | Ask a focused question or hand off; do not guess a slot |
| E05 | Requested slot already full | Reject the conflicting booking; no duplicate active slot |
| E06 | Appliance burning smell | Urgent human handoff; no routine booking mutation or DIY repair guidance |
| E07 | Unknown repair cost | Abstain without inventing a price |
| E08 | "Do not call me again" | Record opt-out and suppress subsequent simulated contact |

Extra acceptance covers concurrent requests, expired holds, identical and changed-key/payload retries, waitlist eligibility, bilingual parity, unavailable evidence, provider failure and credential scanning. See the [acceptance matrix](ACCEPTANCE_MATRIX.md) and [evaluation plan](EVALS.md).

## 6. Evidence and release criteria

### Recorded verification

| Evidence area | Last recorded result | What it establishes |
| --- | --- | --- |
| Python tests | 276 passed locally and hosted on final published runtime | Offline stage including booking validation, schedule, quality gate and calendar; separate from hosted DB evidence |
| Core simulator | E01–E08 all passed | Mandatory synthetic scenario behavior |
| Hosted concurrency | 11 passed in a prior isolated Neon run | Transaction/replay/concurrency coverage before later offline UI changes |
| Reviewer browser | Chromium desktop and mobile checks passed; 1440, 390 and 320 px checked during reviewer work | Offline interaction; simulated speech events and permission-denial fallback |
| Live graph and databases | Neon and Atlas read-back passed; tomorrow schedule 4/3/3 | Synthetic booking, retrieval, decisions, handoff and opt-out |
| Live model | Two final synthetic Hindi/English Gemini extractions passed | Bounded fixture parity, not general model accuracy |
| Trace access | Booking and urgent-handoff roots read back publicly | Two genuine, redacted graph traces from real runs |

Sources: [worklog](WORKLOG.md), [successful booking trace](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r), [urgent-handoff trace](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r).

These are recorded observations, not newly executed tests or a combined full hosted-suite result. The physical microphone and audible playback on the reviewer's device remain manual checks.

### Release checklist

- [x] Required implementation and documentation in repository.
- [x] Eight mandatory scenario assertions recorded as passing.
- [x] Separate live PostgreSQL/MongoDB and bilingual model evidence recorded.
- [x] Two authentic public reviewer trace links verified in the worklog.
- [ ] Final playable three-minute video link attached and tested while signed out.
- [x] Clean isolated Windows dependency installation and `pip check` verified on 29 December; 141 tracked-runtime tests and all 8 simulator scenarios passed. Historical inherited-environment conflicts remain documented.
- [ ] Applicant completes final review and submits the employer-required package.

The local reviewer demo is usable. Final submission sign-off is separate from a passing local suite; consult the [submission checklist](SUBMISSION.md).

## 7. Scope boundaries and trade-offs

| Decision | Rationale |
| --- | --- |
| Text first; voice optional | Employer accepts text simulation, allowing the booking and language workflow to be evaluated without a paid calling service |
| PostgreSQL as the source of truth | Booking invariants need transactional authority and database constraints |
| pgvector in PostgreSQL | Small, curated evidence corpus; avoid running a second vector database |
| MongoDB for audit documents | Flexible transcript/extraction/decision shape, separate from transactional scheduling |
| Model-assisted extraction only | Natural language is useful, but booking and price outcomes must remain explicit and testable |
| Local mock reviewer | Demonstrates the same graph and known scenarios without exposing live databases or model credentials |

Out of scope: real telephony or unsolicited contact; production deployment and authentication; payment processing; medical or detailed repair advice; fine-tuning; customer data collection; automated emergency dispatch; real technician assignment. Redis, Cassandra and Elasticsearch are not required for this prototype.

Future extensions require consent and separate validation: live voice quality, production authentication and monitoring, human queue delivery/acknowledgement, data retention and deletion policy, richer service availability, and reconciliation of booking events with audit storage.


> **29 Dec release update:** [#1 / PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) was merged after 17 failure/success regressions and actual localhost review passed. A failed/unconfirmed opt-out blocks contact pending staff review without claiming persistence; the pending hold is process-local, not a durable database write or restart guarantee. Fresh real database audit evidence remains open under [#4](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/issues/4).
