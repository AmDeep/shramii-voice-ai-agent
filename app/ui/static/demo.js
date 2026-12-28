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
    session = await api("/demo/sessions", { method: "POST" });
    retry = null;
    clearView();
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
