"use strict";

const get = (id) => document.getElementById(id);
const controls = () => document.querySelectorAll("#compose button, #message, .keys button, .examples button, .scenario-grid button");
const messages = get("messages");
const field = get("message");
const scenarioResult = get("scenario-result");
const stages = {
  calling_agent: "Calling Agent",
  information_agent: "Information Agent",
  scheduling_agent: "Scheduling Agent",
  clarify: "Clarification",
  rag_agent: "Knowledge retrieval",
  opt_out_agent: "Contact preferences",
  human_handoff: "Handoff routing",
};
const actions = { confirm: "1 · Confirm", cancel: "2 · Cancel", reschedule: "3 · Reschedule" };
let session = null;
let pending = false;
let retry = null;
let calendarRequest = 0;
let calendarMeta = null;

function calendarControls(enabled) {
  for (const control of document.querySelectorAll(".calendar-controls button, .calendar-controls input, .calendar-controls select")) {
    control.disabled = !enabled;
  }
}

function resetCalendar() {
  calendarRequest++;
  calendarMeta = null;
  get("calendar-grid").replaceChildren();
  get("calendar-status").textContent = "";
  get("calendar-date").value = "";
  get("calendar-view").value = "1";
  get("calendar-tech").value = "";
  calendarControls(false);
}

async function refreshCalendar() {
  if (!session) return;
  const id = session.id;
  const request = ++calendarRequest;
  const grid = get("calendar-grid");
  const notice = get("calendar-status");
  const query = new URLSearchParams({days: get("calendar-view").value});
  const start = get("calendar-date").value;
  const tech = get("calendar-tech").value;
  if (start) query.set("start", start);
  if (tech) query.set("technician", tech);
  grid.setAttribute("aria-busy", "true");
  grid.replaceChildren();
  notice.textContent = "Loading schedule...";
  try {
    const data = await api("/demo/sessions/" + id + "/schedule?" + query);
    if (request !== calendarRequest || session?.id !== id) return;
    calendarMeta = data;
    get("calendar-date").value = data.start;
    const choices = get("calendar-tech");
    choices.replaceChildren(new Option("All technicians", ""), ...data.technicians.map(t => new Option(t.name, t.id)));
    choices.value = tech;
    for (const day of data.dates) {
      const section = el("section", "", "calendar-day");
      section.append(el("h3", day));
      const list = el("ul", "", "calendar-visits");
      const rows = data.rows.filter(row => row.date === day);
      for (const row of rows) {
        const item = el("li", "", "calendar-visit");
        item.dataset.status = row.status;
        item.dataset.owned = String(row.owned);
        item.append(el("strong", row.scheduled_at.slice(11,16) + " IST"), el("span", row.technician),
          el("span", row.status + (row.owned ? " - Your visit" : ""), "calendar-badge"));
        list.append(item);
      }
      if (rows.length) section.append(list);
      else section.append(el("p", "No stored visits for this day."));
      grid.append(section);
    }
    notice.textContent = data.rows.length + " stored visit(s). Session revision " + data.revision + ".";
  } catch (error) {
    if (request === calendarRequest && session?.id === id) notice.textContent = "Schedule unavailable: " + error.message + " Use Refresh to retry.";
  } finally {
    if (request === calendarRequest && session?.id === id) {
      grid.setAttribute("aria-busy", "false");
      calendarControls(!pending);
    }
  }
}

function shiftCalendar(delta) {
  if (!calendarMeta) return;
  const date = new Date(get("calendar-date").value + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + delta * Number(get("calendar-view").value));
  get("calendar-date").value = date.toISOString().slice(0,10);
  refreshCalendar();
}
const voice = createVoiceControls({
  field,
  onGateChange: (blocked) => { get("send").disabled = pending || !session || blocked; },
});

function el(tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: options.body ? { "Content-Type": "application/json" } : {},
    cache: "no-store",
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const error = new Error(typeof payload.detail === "string" ? payload.detail : "The demo could not complete the request.");
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

function status(text, error = false) {
  get("status").textContent = text;
  get("status").classList.toggle("error", error);
}

function loading(active) {
  pending = active;
  get("reset").disabled = active;
  for (const control of controls()) control.disabled = active || !session;
  voice.busy(active || !session);
  calendarControls(!active && !!session);
  messages.setAttribute("aria-busy", String(active));
  get("lab").setAttribute("aria-busy", String(active));
}

function bubble(text, customer) {
  const entry = el("div", "", customer ? "bubble customer" : "bubble");
  entry.append(el("span", customer ? "You" : "Shramii"), document.createTextNode(text));
  messages.append(entry);
  messages.scrollTop = messages.scrollHeight;
  return entry;
}

function clearView() {
  voice.reset();
  messages.replaceChildren();
  const empty = el("div", "", "empty-conversation");
  empty.append(el("h3", "What needs repairing?"), el("p", "Share the problem, a mock landmark, and your preferred visit time, or ask about a service."));
  messages.append(empty);
  field.value = "";
  field.placeholder = "Type a message…";
  renderDetails({});
  scenarioResult.replaceChildren();
  for (const button of document.querySelectorAll(".scenario-grid button")) {
    button.setAttribute("aria-pressed", "false");
    button.querySelector(".scenario-status")?.remove();
  }
}

function renderDetails(result) {
  const booking = get("booking");
  const selected = result.booking || result.proposal;
  booking.replaceChildren();
  booking.className = selected ? "booking-card" : "booking-empty";
  if (selected) {
    const heading = result.booking ? "Confirmed visit" : selected.status === "available" ? "Proposed visit · Available" : "Proposed visit · Occupied";
    booking.append(el("strong", heading), el("div", selected.technician + " · " + selected.location), el("div", selected.time));
    if (result.booking && result.proposal) {
      booking.append(el("div", ["New proposal", result.proposal.time, result.proposal.technician, result.proposal.status === "available" ? "Available" : "Occupied"].join(" · ")));
    }
  } else {
    booking.textContent = result.booking_status === "cancelled" ? "Visit cancelled" : "No visit selected";
  }
  const fields = result.details || {};
  get("problem").textContent = fields.appliance_problem || "—";
  get("landmark").textContent = fields.address_landmark || "—";
  get("preferred").textContent = fields.preferred_time || "—";
  const details = get("activity-body");
  details.replaceChildren();
  if (!result.activity) {
    details.append(el("p", "Executed stages and decision details will appear here."));
    return;
  }
  if (result.activity.length) {
    const flow = el("ol");
    for (const stage of result.activity) {
      if (stages[stage]) flow.append(el("li", stageTitle(stage, result)));
    }
    details.append(flow);
  } else {
    details.append(el("p", "No agent stage executed for this request."));
  }
  for (const item of evidenceLines(result)) details.append(el("p", item));
}

function evidenceLines(result) {
  return [
    result.call_outcome && "Call outcome: " + result.call_outcome,
    result.booking_status && "Slot status: " + result.booking_status,
    result.decision_reason && "Decision: " + result.decision_reason,
    result.handoff && "Handoff: " + (result.handoff_reason || "Requested"),
    result.clarification && "Clarification: " + result.clarification,
    result.evidence_ids?.length && "Retrieved sources: " + result.evidence_ids.join(", "),
    result.abstained && "No supported evidence for this answer.",
    result.opt_out && "Outbound contact suppressed.",
    typeof result.booking_changed === "boolean" && "Booking changed: " + (result.booking_changed ? "Yes" : "No"),
  ].filter(Boolean);
}

function stageTitle(stage, outcome) {
  return stage === "human_handoff" && !outcome.handoff ? "Complete response" : stages[stage];
}

async function begin(reset = false) {
  if (pending) return;
  loading(true);
  status("Starting an offline session…");
  try {
    if (reset && session) {
      await api("/demo/sessions/" + session.id, { method: "DELETE" }).catch((error) => {
        if (error.status !== 404) throw error;
      });
      session = null;
    }
    resetCalendar();
    session = await api("/demo/sessions", { method: "POST" });
    retry = null;
    clearView();
    await refreshCalendar();
    status("");
  } catch (error) {
    status(error.message, true);
  } finally {
    loading(false);
    if (reset && session) field.focus();
  }
}

async function send(kind, text = "") {
  if (pending || !session || (kind === "message" && (!text || voice.blocked()))) return;
  const source = kind === "message" ? voice.source() : "text";
  const body = retry?.kind === kind && retry.text === text && retry.source === source ? retry : {
    kind, text, source, revision: session.revision, request_id: crypto.randomUUID(),
  };
  retry = body;
  loading(true);
  status("Running the agent…");
  messages.querySelector(".empty-conversation")?.remove();
  const input = bubble(text || actions[kind], true);
  try {
    const result = await api("/demo/sessions/" + session.id + "/turns", { method: "POST", body: JSON.stringify(body) });
    session.revision = result.revision;
    retry = null;
    bubble(result.reply, false);
    renderDetails(result);
    if (result.booking_changed) await refreshCalendar();
    if (kind === "message") {
      field.value = "";
      voice.clearDraft();
    }
    voice.reply(result.reply);
    field.placeholder = result.rescheduling ? "Enter a new day and time…" : "Type a message…";
    status("");
  } catch (error) {
    input.remove();
    if (error.status) retry = null;
    status(error.message, true);
  } finally {
    loading(false);
    field.focus();
  }
}

async function runScenario(button, id) {
  if (pending) return;
  loading(true);
  scenarioResult.replaceChildren(el("p", "Running " + id + "…"));
  for (const entry of document.querySelectorAll(".scenario-grid button")) {
    entry.setAttribute("aria-pressed", String(button === entry));
  }
  try {
    const result = await api("/demo/scenarios/" + id, { method: "POST" });
    button.querySelector(".scenario-status")?.remove();
    button.append(el("small", result.passed ? " · PASS" : " · FAIL", "scenario-status " + (result.passed ? "pass" : "fail")));
    const summary = el("h3", [result.id, result.title, result.passed ? "PASS" : "FAIL"].join(" · "), result.passed ? "pass" : "fail");
    scenarioResult.replaceChildren(summary, el("p", "Expected: " + result.expected), el("p", "Booking changed during the case: " + (result.booking_changed ? "Yes" : "No")));
    const turns = el("ol");
    for (const turn of result.turns) {
      const item = el("li");
      const parts = [turn.input.channel === "call" && (turn.input.key === null ? "No answer" : "Key " + turn.input.key), turn.input.message, turn.input.requested_time].filter(Boolean);
      item.append(
        el("strong", parts.join(" · ") || turn.name),
        el("p", "Executed: " + (turn.activity.map((node) => stageTitle(node, turn)).filter(Boolean).join(", ") || "None")),
      );
      if (turn.answer) item.append(el("p", turn.answer));
      for (const line of evidenceLines(turn)) item.append(el("p", line));
      turns.append(item);
    }
    const checks = el("ul");
    for (const check of result.checks) checks.append(el("li", (check.passed ? "PASS" : "FAIL") + " · " + check.label));
    scenarioResult.append(turns, checks);
  } catch (error) {
    scenarioResult.replaceChildren(el("p", error.message, "fail"));
  } finally {
    loading(false);
    button.focus();
  }
}

get("compose").addEventListener("submit", (event) => {
  event.preventDefault();
  send("message", field.value.trim());
});
get("reset").addEventListener("click", () => begin(true));
for (const button of document.querySelectorAll("[data-action]")) {
  button.addEventListener("click", () => send(button.dataset.action));
}
for (const button of document.querySelectorAll("[data-example]")) {
  button.addEventListener("click", () => {
    voice.clearDraft();
    field.value = button.dataset.example;
    field.focus();
  });
}

get("calendar-prev").addEventListener("click", () => shiftCalendar(-1));
get("calendar-next").addEventListener("click", () => shiftCalendar(1));
for (const which of ["today", "tomorrow"]) {
  get("calendar-" + which).addEventListener("click", () => {
    if (calendarMeta) {
      get("calendar-date").value = calendarMeta[which];
      refreshCalendar();
    }
  });
}
for (const id of ["calendar-date", "calendar-view", "calendar-tech"]) {
  get(id).addEventListener("change", refreshCalendar);
}
get("calendar-refresh").addEventListener("click", refreshCalendar);

async function init() {
  await begin();
  try {
    for (const item of await api("/demo/scenarios")) {
      const button = el("button");
      button.type = "button";
      button.dataset.scenario = item.id;
      button.setAttribute("aria-pressed", "false");
      button.append(el("strong", item.id), document.createTextNode(item.title));
      button.addEventListener("click", () => runScenario(button, item.id));
      get("scenarios").append(button);
    }
  } catch (error) {
    scenarioResult.replaceChildren(el("p", error.message, "fail"));
  }
  loading(pending);
}

init();
