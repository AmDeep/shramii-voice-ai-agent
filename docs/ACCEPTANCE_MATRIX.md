# Shramii acceptance matrix

**Submission status · NO-GO**. Verification of the implementation and the external evidence are recorded in the [worklog](WORKLOG.md). The independent phase sign-off is pending.

| ID | Requirement | Evidence and status |
|---|---|---|
| R1 | Synthetic Paschim Bardhaman fixtures | Ten confirmed visits for tomorrow, three technicians and four waitlist customers verified in a disposable Neon schema. Four mock locations checked in fixture tests. The shared schema has a different inventory. |
| R2 | Calling Agent and outcome capture | E01–E03 pass offline. Live invalid and no-answer outcomes were read back in SQL with all ten confirmed visits intact. Live booking, handoff, and DTMF 3 ran on the calling node. A repeated DTMF 3 request produced one SQL call response. |
| R3 | Bilingual structured extraction and corrections | Exact offline Hindi/English parity, deterministic rescheduling dates and ambiguity verified. Actual Gemini 3.5 Flash-Lite Hindi and English synthetic extraction passed all expected semantic fields; original JSONL fixtures retained. |
| R4 | Schedule, refill, collision and handoff | Live booking, cancellation with eligible refill, competing claims, atomic rescheduling, and both handoff types verified. A blocked reschedule left the original visit confirmed. |
| R5 | LangGraph and LangChain | Actual LangGraph with hosted storage; real LangChain Gemini parser chain executed for Hindi and English on verified Free Tier. Safe provider failure tested offline. |
| R6 | Grounded FAQ and prices | The live workflow used PostgreSQL pgvector for FAQ, price and abstention. The live retrieval test verified bilingual queries, removed one source inside a rolled-back transaction, and confirmed abstention when that source was missing. |
| R7 | Authentic successful and failed traces | The original Local [booking](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r) and [urgent handoff](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r) roots and all 17 redacted spans were read back without signing in. |
| R8 | PostgreSQL persistence | TLS Neon connection, booking mutation, repository transaction tests and persisted opt-out verified. Dedicated schedule-table writes were not verified. |
| R9 | MongoDB audit storage | Live PyMongo writes and read-back for transcripts, validated extraction and decisions verified. |
| R10 | Tomorrow schedule by technician | Live grouped SQL returned 4, 3 and 3 in the disposable Neon fixture. Reproducible detail query in the demo script. |
| R11 | MongoDB saved document and handoff query | Actual decisions read back by session ID and handoff flag. Reproducible queries in the demo script. |
| R12 | Text simulation | E01–E08 ran in the simulator. |
| R13 | Ten bilingual JSONL examples | Five English and five Hindi rows validated by fixture tests. |
| R14 | Reproducible submission and demo deliverables | README, script, integration diagram, test evidence and two confirmed reviewer trace links prepared. Public repository and trace access verified; recorded video and final sign-off remain pending. |
| R15 | Required stack | FastAPI claim/confirm/reschedule/replay checked locally. Live pgvector retrieval verified on Neon. Fresh isolated Windows installation and `pip check` passed; the final published runtime subsequently passed 276 unit/integration tests locally and in hosted CI, with 8/8 scenarios. The old inherited environment remains unsuitable. |
| R16 | Model output validation | Pydantic structured contract and safe extraction failure tested. Deterministic scheduling takes explicit slot fields. |
| R17 | Relational geography and skills | Schema applied to disposable Neon fixture. Active-slot index verified by competing SQL writes. |
| R18 | Asia/Kolkata and injectable clock | Fixture date, SQL schedule and offline scheduling time checked. Holds use PostgreSQL time. |
| R19 | Atomic booking mutations and safe retries | The PostgreSQL request ledger preserves the result of a new claim, confirm, cancel, or reschedule across lifecycle changes. Tested changed payload/operation rejection, same-key race, stale hold identity and cancellation/refill. The old schema could overwrite historical keys, which cannot be reconstructed. |
| R20 | Exactly one competing booking | Verified using separate connections with the same technician/time in Neon. |
| R21 | Bounded hold expiry | Expired hold confirmation rejected using database time. The suite verifies release to available. |
| R22 | Evidence, abstention, safety handoff and opt-out | Offline regression suite and live SQL opt-out followed by suppression. No separate MongoDB opt-out document was demonstrated in prior hosted evidence, so #4 remains open. [PR #10](https://github.com/Subhadip-Paul2006/shramii-voice-ai-agent/pull/10) fixed false confirmation and passed 17 targeted offline regressions plus actual reviewer suppression checks. Pending suppression is process-local. |
| R23 | Price and safety limits | Documented bands and unknown price abstention verified. Urgent handoff and no booking mutation verified live. |
| R24 | Environment-only credentials and redaction | Prior literal credential scan and ignore checks passed. Actual stored trace trees inspected: 9 booking runs and 8 handoff runs, all inputs/outputs empty; no indicators from configured secrets or credential patterns in inspected fields. |
| R25 | Separation of orchestration and scheduling | Live graph invoked independent booking and logging stores. |
| R26 | Offline fixture mode and authentic evidence | Tests disabled model calls and both tracing aliases. Hosted storage evidence used actual database interfaces. |

## Mandatory scenarios

The [reviewer workspace](UI_DEMO_GUIDE.md) and the CLI use the same E01–E08 fixtures and assertions. Browser results report graph stage events and booking changes observed in an isolated in-memory scheduler.

Optional browser speech keeps the same text and booking flow. Native Chromium permission denial and simulated speech-event regressions are automated. Actual microphone recognition, noisy-room behavior and audible output on the reviewer device remain manual checks.

| ID | Fresh simulator | Observed result | Additional live evidence |
|---|---|---|---|
| E01 | Pass | Invalid key, no booking mutation | Neon call-response read-back, all ten bookings unchanged |
| E02 | Pass | No answer, no false confirmation | Neon call-response read-back, all ten bookings unchanged |
| E03 | Pass | Confirmation then customer cancellation | SQL cancellation, ownership, refill and DTMF 3 reschedule/replay |
| E04 | Pass | Ambiguous time, no guessed slot | Atlas decision, no SQL booking for an ambiguous message |
| E05 | Pass | Second booking rejected | One winner from competing Neon connections |
| E06 | Pass | Urgent handoff without booking mutation | Atlas decision and SQL read-back |
| E07 | Pass | Unknown cost, no evidence or invented price | Bilingual retrieval suite |
| E08 | Pass | Opt-out processed | PostgreSQL flag and suppression on next outbound simulation |
