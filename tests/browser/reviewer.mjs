// Real Chromium UI regression for a locally running mock reviewer.
// Start Chromium with --remote-debugging-port=9237 and a disposable profile.
import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { setTimeout as pause } from "node:timers/promises";

const debugOrigin = process.env.SHRAMII_CHROMIUM_DEBUG || "http://127.0.0.1:9237";
const origin = process.env.SHRAMII_DEMO_ORIGIN || "http://127.0.0.1:8000";
const artifactDir = process.env.SHRAMII_BROWSER_ARTIFACTS || ".tmp/reviewer";
const target = (await (await fetch(debugOrigin + "/json/list")).json()).find((tab) => tab.type === "page");
assert(target, "Chromium must have an open page");
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  socket.addEventListener("open", resolve, { once: true });
  socket.addEventListener("error", reject, { once: true });
});

const handlers = new Map();
const browserErrors = [];
let nextId = 0;
socket.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.method === "Runtime.exceptionThrown") {
    browserErrors.push(message.params.exceptionDetails.text);
  }
  const handler = handlers.get(message.id);
  if (handler) {
    handlers.delete(message.id);
    if (message.error) handler.reject(new Error(message.error.message));
    else handler.resolve(message.result);
  }
});

function cdp(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    handlers.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
}

async function js(code) {
  const response = await cdp("Runtime.evaluate", {
    expression: code,
    returnByValue: true,
    awaitPromise: true,
  });
  if (response.exceptionDetails) throw new Error(response.result.description);
  return response.result.value;
}

async function until(code) {
  for (let index = 0; index < 80; index++) {
    if (await js(code).catch(() => false)) return;
    await pause(100);
  }
  throw new Error("Browser condition timed out: " + code);
}

const click = (selector) => js("document.querySelector(" + JSON.stringify(selector) + ").click()");
const idle = () => until("document.querySelector('#messages')?.getAttribute('aria-busy') === 'false'");
async function message(text) {
  await js("document.querySelector('#message').value = " + JSON.stringify(text));
  await click("#send");
  await idle();
}

async function key(digit, expected) {
  await click("[data-action=" + digit + "]");
  await idle();
  await until(expected);
}

async function screenshot(name) {
  await mkdir(artifactDir, { recursive: true });
  const capture = await cdp("Page.captureScreenshot", { format: "png" });
  await writeFile(artifactDir + "/" + name, Buffer.from(capture.data, "base64"));
}

try {
  await cdp("Page.enable");
  await cdp("Runtime.enable");
  const voiceFixture = await cdp("Page.addScriptToEvaluateOnNewDocument", { source: `
    window.voiceLog = {starts: 0, stops: 0, spoken: [], cancelled: 0};
    window.SpeechRecognition = class {
      start() { window.mic = this; voiceLog.starts++; this.onstart?.(); }
      stop() { voiceLog.stops++; this.onend?.(); }
      abort() { this.onend?.(); }
    };
    window.voiceResult = (transcript, confidence) => {
      const result = [{transcript, confidence}];
      result.isFinal = true;
      mic.onresult?.({results: [result], resultIndex: 0});
    };
    Object.defineProperty(window, 'speechSynthesis', {value: {
      getVoices: () => [{lang: 'en-IN', localService: true}, {lang: 'hi-IN', localService: true}],
      speak: utterance => { voiceLog.spoken.push(utterance.text); },
      cancel: () => { voiceLog.cancelled++; },
    }});
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  ` });
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 920, deviceScaleFactor: 1, mobile: false });
  await cdp("Page.navigate", { url: origin });
  await until("document.querySelectorAll('[data-scenario]').length === 8 && !document.querySelector('#send').disabled");
  assert(await js("document.title.includes('Shramii') && document.body.innerText.includes('Synthetic data')"));

  await js(`window.reviewerFetch = window.fetch;
    window.fetch = async (...args) => {
      const response = await window.reviewerFetch(...args);
      if (args[0].endsWith('/turns')) window.lastReviewerTurn = await response.clone().json();
      return response;
    };`);
  const romanHindi = "Mera fridge thanda nahi ho raha hai. Durgapur Market ke paas mera ghar hai. Kal subah 10 baje technician chahiye.";
  await message(romanHindi);
  assert(await js("lastReviewerTurn.proposal.status === 'available' && !lastReviewerTurn.clarification"));
  await message("tomorrow 10:00");
  assert(await js("lastReviewerTurn.details.appliance_problem === 'refrigerator not cooling' && !lastReviewerTurn.booking_changed"));
  await click("#reset");
  await idle();
  assert(await js("document.querySelector('#booking').textContent === 'No visit selected'"));

  await message(romanHindi.split(" Kal")[0]);
  assert(await js("lastReviewerTurn.clarification === 'Could you please share: preferred time?'"));
  await message("tomorrow 10:00");
  assert(await js("lastReviewerTurn.proposal.status === 'available' && !lastReviewerTurn.clarification && !lastReviewerTurn.booking_changed"));
  await key("confirm", "document.querySelector('#booking').innerText.includes('Confirmed visit')");
  assert(await js("lastReviewerTurn.booking.status === 'confirmed' && lastReviewerTurn.booking_changed"));
  await key("reschedule", "document.querySelector('#message').placeholder.includes('new day')");
  await message("tomorrow at noon");
  assert(await js("lastReviewerTurn.rescheduling && !lastReviewerTurn.booking_changed && lastReviewerTurn.booking.time.endsWith('10:00 IST')"));
  await message("30 Dec at 13:00 IST");
  assert(await js("lastReviewerTurn.booking_changed && !lastReviewerTurn.rescheduling && lastReviewerTurn.booking.time === '30 Dec, 13:00 IST'"));
  await until("document.querySelector('#booking').innerText.includes('30 Dec, 13:00 IST')");
  await click("#reset");
  await idle();
  assert(await js("document.querySelector('#booking').textContent === 'No visit selected'"));

  await click("[data-example^='मेरा']");
  assert(await js("document.activeElement.id === 'message' && document.querySelector('#message').value.includes('दुर्गापुर')"));
  await cdp("Input.dispatchKeyEvent", { type: "keyDown", key: "Tab", code: "Tab" });
  await cdp("Input.dispatchKeyEvent", { type: "keyUp", key: "Tab", code: "Tab" });
  assert(await js("document.activeElement.id === 'send'"));
  await cdp("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", text: "\r", unmodifiedText: "\r", windowsVirtualKeyCode: 13 });
  await cdp("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
  await until("document.querySelector('#booking').innerText.includes('Available')");
  await key("confirm", "document.querySelector('#booking').innerText.includes('Confirmed visit')");
  await key("reschedule", "document.querySelector('#message').placeholder.includes('new day')");
  await message("Tomorrow at 11:00");
  await until("document.querySelector('#booking').innerText.includes('11:00 IST')");
  await js("document.querySelector('#activity').open = true");
  await screenshot("desktop.png");
  await key("cancel", "document.querySelector('#booking').innerText.includes('Visit cancelled')");
  await message("How much does a toaster repair cost?");
  await until("document.querySelector('#activity-body').innerText.includes('No supported evidence')");
  await message("My geyser smells like it's burning.");
  await until("document.querySelector('#activity-body').innerText.includes('Handoff:')");
  await message("Do not call me again.");
  await key("confirm", "document.querySelector('#activity-body').innerText.includes('Outbound contact suppressed')");

  await click("#lab summary");
  for (const id of ["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08"]) {
    await click("[data-scenario=" + id + "]");
    await until("document.querySelector('#scenario-result h3')?.textContent.startsWith('" + id + "') && document.querySelector('#scenario-result h3').textContent.endsWith('PASS')");
  }
  assert(await js("document.querySelectorAll('.scenario-status.pass').length === 8"));

  // Hold the real fetch in the browser, then pass it through once.
  await js(`window.demoFetch = window.fetch;
    window.demoRequests = 0;
    window.fetch = async (path, options) => {
      if (path.endsWith('/turns')) {
        window.demoRequests++;
        await new Promise(resolve => window.releaseDemoFetch = resolve);
      }
      return window.demoFetch(path, options);
    };`);
  await js("document.querySelector('#message').value = 'What are your service hours?'");
  await click("#send");
  await until("document.querySelector('#send').disabled && document.querySelector('#status').textContent.includes('Running')");
  await js("document.querySelector('#compose').dispatchEvent(new Event('submit', {cancelable:true})); window.releaseDemoFetch()");
  await idle();
  assert(await js("window.demoRequests === 1"));
  await until("document.querySelector('#activity-body').innerText.includes('faq-6')");

  // Observe the failed-request state without changing backend data.
  await js(`window.fetch = (path, options) => path.endsWith('/turns')
    ? Promise.resolve(new Response(JSON.stringify({detail:'Test connection error'}), {status:503}))
    : window.demoFetch(path, options)`);
  await message("Request error test");
  await until("document.querySelector('#status').textContent === 'Test connection error'");
  assert(await js("!document.querySelector('#messages').innerText.includes('Request error test') && !document.querySelector('#send').disabled"));
  await js("window.fetch = window.demoFetch");

  await cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await click("#reset");
  await idle();
  await until("document.querySelector('#booking').textContent === 'No visit selected'");
  assert(await js("document.documentElement.scrollWidth <= window.innerWidth && !document.querySelector('.scenario-status')"));
  await js("document.querySelector('#lab').open = false; window.scrollTo(0, 0)");
  await screenshot("mobile.png");
  await click("#lab summary");
  await click("[data-scenario=E06]");
  await until("document.querySelector('#scenario-result h3')?.textContent.endsWith('PASS')");
  assert(await js("document.documentElement.scrollWidth <= window.innerWidth"));
  await cdp("Emulation.setDeviceMetricsOverride", { width: 320, height: 740, deviceScaleFactor: 1, mobile: true });
  assert(await js("document.documentElement.scrollWidth <= window.innerWidth"));

  await click("#reset");
  await idle();
  await js("document.querySelector('#voice-panel').open = true");
  assert(await js("voiceLog.starts === 0 && voiceLog.spoken.length === 0"));
  await js("document.querySelector('#voice-language').value = 'hi-IN'");
  await click("#mic-start");
  assert(await js("mic.lang === 'hi-IN' && document.querySelector('#send').disabled"));
  await click("#mic-stop");
  assert(await js("voiceLog.stops === 1 && document.querySelector('#voice-status').innerText.includes('No transcript')"));
  await click("#mic-start");
  await js("mic.onerror({error:'no-speech'})");
  assert(await js("document.querySelector('#voice-status').innerText.includes('No speech') && !document.querySelector('#send').disabled"));
  await click("#mic-start");
  await js("voiceResult('zz krr sss', 0.15)");
  assert(await js("document.querySelector('#send').disabled && document.querySelector('#message').value === 'zz krr sss'"));
  await js("document.querySelector('#compose').dispatchEvent(new Event('submit', {cancelable:true}))");
  assert(await js("document.querySelectorAll('.bubble').length === 0"));
  await js("document.querySelector('#message').value = ''; document.querySelector('#message').dispatchEvent(new Event('input'))");
  await click("#mic-start");
  await js("voiceResult(" + JSON.stringify(romanHindi) + ", 0.92)");
  assert(await js("document.querySelectorAll('.bubble').length === 0 && !document.querySelector('#send').disabled"));
  await click("#send");
  await idle();
  assert(await js("lastReviewerTurn.proposal.status === 'available' && !lastReviewerTurn.booking_changed && voiceLog.spoken.length === 0"));
  await click("#voice-replay");
  assert(await js("voiceLog.spoken.at(-1) === lastReviewerTurn.reply"));
  await click("#voice-stop");
  assert(await js("voiceLog.cancelled === 1"));
  await click("#voice-mute");
  assert(await js("document.querySelector('#voice-replay').disabled"));
  await key("confirm", "lastReviewerTurn.booking?.status === 'confirmed'");
  await key("reschedule", "lastReviewerTurn.rescheduling");
  await click("#mic-start");
  await js("voiceResult('tomorrow 11:00 krr zzzz', 0.91)");
  await click("#send");
  await idle();
  assert(await js("lastReviewerTurn.clarification && !lastReviewerTurn.booking_changed"));
  await click("#mic-start");
  await js("voiceResult('कल सुबह 11 बजे', 0.91)");
  await click("#send");
  await idle();
  assert(await js("lastReviewerTurn.booking_changed && lastReviewerTurn.booking.time.endsWith('11:00 IST')"));
  assert(await js("document.documentElement.scrollWidth <= window.innerWidth"));

  // Use the native API with microphone permission denied before clicking Start.
  // This branch does not request or capture real audio.
  await cdp("Page.removeScriptToEvaluateOnNewDocument", { identifier: voiceFixture.identifier });
  await cdp("Browser.setPermission", { permission: { name: "microphone" }, setting: "denied", origin });
  await cdp("Page.navigate", { url: origin });
  await until("document.querySelectorAll('[data-scenario]').length === 8 && !document.querySelector('#send').disabled");
  await js("document.querySelector('#voice-panel').open = true");
  const nativeRecognition = await js("Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)");
  if (nativeRecognition) {
    assert(await js("navigator.permissions.query({name:'microphone'}).then(permission => permission.state === 'denied')"));
    await click("#mic-start");
    await until("document.querySelector('#voice-status').innerText.includes('denied')");
    console.log("Native Chromium microphone denial passed without recording.");
  } else {
    assert(await js("document.querySelector('#mic-start').disabled && document.querySelector('#voice-status').textContent.includes('unavailable')"));
    console.log("Chromium lacks native speech recognition; unsupported-browser fallback passed.");
  }
  await cdp("Browser.resetPermissions");
  await message("What are your service hours?");
  await until("document.querySelector('#activity-body').textContent.includes('faq-6')");
  const unsupported = await cdp("Page.addScriptToEvaluateOnNewDocument", { source: `
    window.SpeechRecognition = undefined;
    window.webkitSpeechRecognition = undefined;
  ` });
  await cdp("Page.navigate", { url: origin });
  await until("document.querySelectorAll('[data-scenario]').length === 8 && !document.querySelector('#send').disabled");
  assert(await js("document.querySelector('#mic-start').disabled && document.querySelector('#voice-status').textContent.includes('unavailable')"));
  await message("What are your service hours?");
  await until("document.querySelector('#activity-body').textContent.includes('faq-6')");
  await cdp("Page.removeScriptToEvaluateOnNewDocument", { identifier: unsupported.identifier });
  assert.deepEqual(browserErrors, []);
  console.log("Chromium passed simulated STT/TTS events, edit/send gates, booking workflow, E01–E08 and text fallback.");
} finally {
  socket.close();
}
