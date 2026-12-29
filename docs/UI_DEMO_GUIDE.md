# Shramii reviewer demo

Start the offline app using the [PowerShell command](../README.md#interactive-reviewer-demo), open [localhost](http://127.0.0.1:8000/), and select **Reset Demo** before recording. Each conversation gets its own synthetic bookings and contact preferences. This browser demo uses the real LangGraph workflow with deterministic offline extraction and an in-memory scheduler. The separate live Gemini, Neon, and Atlas evidence is recorded in the [worklog](WORKLOG.md).

## Three-minute walkthrough

| Time | What to show |
|---|---|
| 0:00–0:30 | Open the service desk and point out Demo mode, the conversation, and booking details. Briefly show the [integration diagram](INTEGRATION.md) and identify the scheduling and storage boundaries. |
| 0:30–1:15 | Select **हिंदी में पूछें**, send the sample, and show the extracted fridge fault, Durgapur landmark, and proposed 10:00 slot. Select **Confirm (1)**. Select **Reschedule (3)** and respond in English with `Tomorrow at 11:00`. Show the new visit and expand **Agent Activity**. |
| 1:15–1:45 | Use **Ask service hours** and show the returned evidence ID. Ask `How much does a toaster repair cost?` to show abstention. Send `My geyser smells like it's burning.` and show the safety handoff and unchanged booking. |
| 1:45–2:30 | Expand **Test Scenarios** and run E01–E08. Point out E03's confirmation then cancellation, E05's unchanged occupied slot, and E08's blocked follow-up contact. The case results show the input, backend outcome, expected checks, and observed booking changes. |
| 2:30–3:00 | Open the existing [booking trace](https://smith.langchain.com/public/0fa05d9a-b20f-448b-b34c-e1a51d10dc74/r) and [urgent-handoff trace](https://smith.langchain.com/public/bfb6d289-0537-4a78-844c-a3f438c9b888/r). Finish with the [acceptance matrix](ACCEPTANCE_MATRIX.md) and [submission checklist](SUBMISSION.md). |

## Calendar: verify live demo state

In the same session, confirm the proposed 10:00 IST visit, then scroll to **Technician schedule**. Select **Tomorrow**, choose **Week**, and filter **Technician A**. Reschedule to 11:00 IST; the existing 10:00 row shows **Cancelled - Your visit**, and the new 11:00 row shows **Confirmed - Your visit**. Cancel the active visit and observe the stored status change. A rejected second confirmation leaves the schedule unchanged. Select **Reset Demo** to clear your visits without affecting another session. Previous/Next navigate the selected view; Today/Tomorrow use the server's IST date. An empty day is not a promise of availability.

![Actual local reviewer week-view after a synthetic reschedule](evidence/calendar-week.png)

This screenshot uses synthetic mock fixtures on an isolated local Windows FastAPI instance. The calendar reads only that reviewer session's scheduler, not the standalone API or hosted database. It exposes stored visit status, not customer identities or a separate booking authority.

## Other reviewer checks

- To test clarification, send `My refrigerator is not cooling near Durgapur Market.` and then `Tomorrow at 10 AM.`.
- Select **Cancel (2)** after confirming a visit. Check the outcome in the conversation and in Agent Activity.
- Send `Do not call me again.` and then select a keypad action. The suppressed turn shows no executed agent stages.
- Scenario runs do not modify manual conversation state. Demo sessions expire after an hour of inactivity and are cleared on server shutdown.

## Optional browser speech

1. Open **Optional voice controls** and choose English or Hindi. If you consent to the browser speech provider handling the audio, select **Start microphone**, permit it in the browser, and speak a synthetic request. Select **Stop microphone** to finish early.
2. Review the editable transcript and press **Send**. When speech is unclear or the browser reports low or missing confidence, edit the transcript or try again. The quality check is a prompt for review. It does not measure noise or guarantee accuracy.
3. For rescheduling, press **3**, dictate just the date and time, review the transcript, then send it. A garbled time asks for clarification and keeps the existing booking. Urgent safety input still takes precedence over scheduling.
4. Select **Replay reply**, or opt in to **Read replies aloud** for subsequent responses. **Stop audio** cancels playback and **Mute audio** silences both replay and automatic playback. A language needs a matching local browser voice. The written reply remains visible.

Chromium automated checks cover native permission denial, unsupported-browser and text fallback, and speech controls with simulated recognition and playback events. Actual microphone recognition in English and Hindi, behavior in a noisy room, and audible playback on the recording device need a consented manual check. Live Gemini remains separate from this mock workflow. Use the existing server-side verifier only with explicit configuration and verified free quota.

## Repeat the browser regression

With the demo running, start Chrome or Edge with a disposable profile and local remote-debugging port `9237`. For Chrome, use the following in a separate PowerShell window and then run the Node 22 check. Screenshots will appear in `.tmp/reviewer`.

```powershell
$profile = Join-Path (Get-Location) '.tmp\reviewer\chrome-profile'
Start-Process 'C:\Program Files\Google\Chrome\Application\chrome.exe' -WindowStyle Hidden -ArgumentList @(
    '--headless=new', '--remote-debugging-port=9237', "--user-data-dir=$profile", 'about:blank'
)
node tests/browser/reviewer.mjs
```

The browser regression uses the same local API. It delays one genuine browser request to exercise pending controls and injects a separate failed response to test error rendering.
