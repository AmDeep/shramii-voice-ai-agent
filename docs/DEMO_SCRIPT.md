# Three-minute Shramii demo

Start with the [Windows setup](../README.md). Open the integration diagram, terminal, MongoDB evidence and both reviewer trace links. Use only synthetic fixtures. Keep `.env`, connection strings and key dashboards out of the recording. Rehearse `python -B -X utf8 -m app.ui.verify_live` with the demo environment and save its output in the terminal for the walkthrough. Reuse the existing traces.

| Time | Narration and action |
|---|---|
| 0:00–0:25 | Open the [integration diagram](INTEGRATION.md). Explain what the three LangGraph agents receive and which component can mutate a visit. |
| 0:25–1:05 | Show English and Hindi extraction for fixture examples 1 and 2. After the Gemini quota gate passes, show the verified live output. Until then, label the parity result as offline. Next show the live graph's confirmed synthetic booking and PostgreSQL tomorrow counts. |
| 1:05–1:40 | Show the urgent handoff and its Atlas decision. Run the handoff query below with the urgent session ID. Show that escalation left the booking schedule unchanged. |
| 1:40–2:10 | Ask “सेवा समय क्या है?” and show `faq-6`. Show `price-1` for the documented refrigerator cooling fault and an abstention for the unknown toaster repair cost. |
| 2:10–2:35 | Show E01–E08 and the concurrency gate. Explain that the competing SQL requests produced exactly one winner. |
| 2:35–3:00 | Open the existing booking and urgent-handoff LangSmith traces from the [submission checklist](SUBMISSION.md). Point out the Local environment and the two graph outcomes. |

## PostgreSQL tomorrow schedule

Run while connected to a populated synthetic schema. The live verification command runs the grouped count version inside its disposable schema before cleanup.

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

## MongoDB evidence

Run in the `shramii` database. Use the session IDs printed by the live verification command or recorded in the worklog.

```javascript
db.transcripts.findOne({session_id: "<booking session>"})
db.extracted_json.findOne({session_id: "<booking session>"})
db.decisions.findOne({session_id: "<booking session>", handoff: false})
db.decisions.find({session_id: "<urgent handoff session>", handoff: true},
                  {session_id: 1, handoff_reason: 1, created_at: 1})
```
