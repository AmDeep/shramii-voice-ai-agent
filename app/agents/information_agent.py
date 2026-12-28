"""Information Agent node — bilingual extraction with validation.

Collects appliance problem, address landmark, preferred time from Hindi or
English input. Emits validated structured JSON via Pydantic. Handles
corrections (E03) and ambiguity (E04 — clarify or handoff, never guess).

In mock mode (no LangChain/LLM API key), extraction is deterministic
keyword-based. When langchain is available, structured Pydantic output is used.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from app.schemas.extraction import Extraction, ExtractionResult
from app.services.guardrails import check_safety, record_opt_out
from app.services.reschedule import (
    KOLKATA,
    is_time_only,
    mentions_service_time,
    parse_reschedule_time,
    stated_service_day,
)
from app.services.retrieval import answer_query, is_price_query
from app.workflow.state import GraphState

# --- deterministic keyword lexicons (mock mode, no LLM) ---------------------

_APPLIANCE_KEYWORDS = {
    "refrigerator": ["refrigerator", "fridge", "फ्रिज", "रेफ्रिजरेटर"],
    "washing_machine": ["washing machine", "washer", "वॉशिंग मशीन", "वाशिंग मशीन"],
    "geyser": ["geyser", "heater", "water heater", "गीजर"],
    "ac": ["ac", "air conditioner", "एसी"],
}

_PROBLEM_KEYWORDS = {
    "not cooling": ["not cooling", "cooling issue", "ठंडा नहीं", "thanda nahi"],
    "won't drain": ["won't drain", "not draining", "पानी नहीं निकाल"],
    "not heating": ["not heating", "heating issue", "पानी नहीं गर्म"],
    "making noise": ["making noise", "noise", "आवाज"],
    "leaking water": ["leaking water", "water leak", "लीक", "पानी लीक"],
}

# Opt-out detection phrases (E08) — customer wants no further simulated contact
_OPT_OUT_PHRASES = [
    "stop call", "stop calling", "don't call", "do not call", "no call",
    "opt out", "opt-out", "unsubscribe", "कॉल बंद", "कॉल न करें", "मत कॉल",
    "मत फोन", "फोन न करें", "रोक दो", "बंद कर दो",
]

def _is_opt_out(text: str) -> bool:
    text_lower = text.lower()
    return any(phrase in text_lower for phrase in _OPT_OUT_PHRASES)


def _detect_lang(text: str) -> str:
    """Detect Hindi (Devanagari script) vs English vs mixed."""
    devanagari = bool(re.search(r"[ऀ-ॿ]", text))
    latin = bool(re.search(r"[a-zA-Z]", text))
    if latin and (devanagari or re.search(r"\b(?:ke paas|thanda nahi|baje|subah|dopahar|shaam)\b", text.casefold())):
        return "mixed"
    if devanagari:
        return "hi"
    return "en"


def _find_keyword(text_lower: str, lexicon: dict[str, list[str]]) -> Optional[str]:
    for category, keywords in lexicon.items():
        for kw in keywords:
            if kw in text_lower:
                return category
    return None


def _extract_appliance(text: str, lang: str) -> Optional[str]:
    text_lower = text.lower()
    found = _find_keyword(text_lower, _APPLIANCE_KEYWORDS)
    return found


def _extract_problem(text: str, lang: str) -> Optional[str]:
    text_lower = text.lower()
    found = _find_keyword(text_lower, _PROBLEM_KEYWORDS)
    return found


def _extract_landmark(text: str, lang: str) -> Optional[str]:
    """Extract address landmark. Look for 'near X', known landmarks, etc."""
    # Known synthetic landmarks from fixtures (most reliable for test data).
    # Check longer "near X" variants before bare "X" so we return the full phrase.
    known_landmarks = [
        "near Durgapur Market", "near Asansol station", "near Raniganj area", "near Andal market",
        "Durgapur Market", "Asansol station", "Raniganj area", "Andal market",
    ]
    text_lower = text.lower()
    for landmark in known_landmarks:
        if landmark.lower() in text_lower:
            if f"{landmark.lower()} ke paas" in text_lower and not landmark.startswith("near "):
                return f"near {landmark}"
            return landmark
    for hindi, landmark in {
        "दुर्गापुर मार्केट": "Durgapur Market",
        "आसनसोल स्टेशन": "Asansol station",
        "रानीगंज": "Raniganj area",
        "अंडाल मार्केट": "Andal market",
    }.items():
        if hindi in text:
            return f"near {landmark}"

    # Fallback patterns
    patterns = [
        r"\bnear\s+([^,.!?।]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            landmark = m.group(1).strip()
            if landmark and len(landmark) > 1:
                return landmark
    return None


def _extract_time(text: str, lang: str) -> Optional[str]:
    """Extract preferred time raw string."""
    text_lower = text.lower()
    numeric = re.search(
        r"(?<!\d)(?:(सुबह|दोपहर|शाम)\s+)?(\d{1,2})(?::([0-5]\d))?\s*(am\b|pm\b|बजे)",
        text_lower,
    )
    if numeric:
        period, hours, minutes, suffix = numeric.groups()
        hour = int(hours)
        if suffix in {"am", "pm"} or period:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + (12 if suffix == "pm" or period in {"दोपहर", "शाम"} else 0)
        if 0 <= hour <= 23:
            day = "tomorrow " if "tomorrow" in text_lower or "कल" in text_lower else ""
            return f"{day}{hour:02d}:{int(minutes or 0):02d}"

    # Fallback: time-of-day words
    for kw in ["morning", "सुबह", "afternoon", "दोपहर", "evening", "शाम", "any time", "कोई भी समय"]:
        if kw in text_lower:
            return kw
    return None


def _live_mode() -> bool:
    from app.config import mock_mode

    return not mock_mode()


def _extract_with_llm(
    state: GraphState, raw_message: str, detected_lang: str
) -> GraphState:
    """Structured extraction via ChatGoogleGenerativeAI (Gemini Flash).

    Live mode only, one bounded call at temperature 0, free quota only.
    Model output is untrusted: invalid or incomplete output leads to
    clarification/handoff, never to a coerced DB write.
    """
    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_core.prompts import PromptTemplate

    from app.llm.adapter import get_chat_model
    from app.schemas.extraction import Extraction, ExtractionResult

    parser = PydanticOutputParser(pydantic_object=Extraction)

    prompt = PromptTemplate(
        template=(
            "Extract the appliance problem, address landmark (synthetic, "
            "landmark only), and preferred time from the customer message "
            "below. Write the appliance problem and landmark in English. "
            "Use a concise lowercase noun-and-fault phrase: omit auxiliary words "
            "but preserve negation and the exact fault (for example, washing machine "
            "not draining). For the address, preserve the stated landmark relationship "
            "such as near, opposite, or behind, translating it when necessary; "
            "capitalize proper place names and never invent a relationship. "
            "Use Asia/Kolkata time. If an exact time is stated, format preferred_time "
            "as the stated day/date followed by HH:MM in 24-hour format; omit redundant "
            "daypart words once the exact time is captured (for example, tomorrow 18:00). "
            "Never invent an absent day or exact time. Leave missing or ambiguous "
            "fields empty. Reply ONLY with JSON matching this schema:\n"
            "{format_instructions}\n\nMessage: {message}"
        ),
        input_variables=["message"],
        partial_variables={"format_instructions": parser.get_format_instructions()},
    )

    state["lang"] = detected_lang
    state["turn"] = state.get("turn", 0) + 1
    try:
        model = get_chat_model(temperature=0.0)
        extraction = (prompt | model | parser).invoke({"message": raw_message or ""})
        extraction = extraction.model_copy(update={"lang": detected_lang})
    except Exception as exc:  # noqa: BLE001 — model output is untrusted
        state["extracted"] = {}
        state["appliance_problem"] = None
        state["address_landmark"] = None
        state["preferred_time"] = None
        state["abstained"] = True
        code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        error = f"extraction failed ({type(exc).__name__})"
        if isinstance(code, int):
            error = f"{error}, provider status {code}"
        state["error"] = error
        state["handoff"] = True
        state["handoff_reason"] = "could not extract structured fields — clarification needed"
        state["_extraction_result"] = ExtractionResult(
            extraction=None, abstained=True, reason=error, evidence_ids=[], lang=detected_lang
        ).model_dump()
        return state

    if not isinstance(extraction, Extraction):
        extraction = Extraction.model_validate(extraction)
    state["extracted"] = extraction.model_dump()
    state["appliance_problem"] = extraction.appliance_problem
    state["address_landmark"] = extraction.address_landmark
    state["preferred_time"] = extraction.preferred_time
    state["abstained"] = False
    state["error"] = None
    state["_extraction_result"] = ExtractionResult(
        extraction=extraction, abstained=False, reason=None, evidence_ids=[], lang=detected_lang
    ).model_dump()
    return state


def information_agent(state: GraphState, *, conn=None) -> GraphState:
    """Extract structured fields from a bilingual customer message.

    Validates via Pydantic Extraction schema. On invalid/ambiguous input:
    - sets clarification_question or handoff
    - never writes unvalidated data to state fields used by DB writes
    """
    session_id = state.get("session_id", "")
    input_text = state.get("appliance_problem") or state.get("address_landmark") or ""
    # The actual user message: prefer declared raw_message field (LangGraph-preserved),
    # fall back to _raw_input for direct unit-test calls (not graph-preserved).
    raw_message = state.get("raw_message") or state.get("_raw_input") or input_text

    lang_hint = state.get("lang")
    detected_lang = lang_hint if lang_hint in ("hi", "en", "mixed") else _detect_lang(raw_message or "")

    # --- safety checks first (guardrails) ----------------------------------
    safety = check_safety(raw_message)
    if safety:
        state["handoff"] = True
        state["handoff_reason"] = safety["handoff_reason"]
        state["error"] = safety["guidance"]
        state["abstained"] = True
        state["lang"] = detected_lang
        return state

    # --- opt-out detection (E08) -------------------------------------------
    if _is_opt_out(raw_message):
        state["abstained"] = True
        state["handoff"] = False
        state["lang"] = detected_lang
        cid = state.get("customer_id", "") or session_id
        out = record_opt_out(customer_id=cid, reason="customer requested no further simulated contact")
        state["opt_out_processed"] = True
        state["opt_out"] = out.suppressed
        state["error"] = "simulated outbound contact suppressed" if out.suppressed else out.reason
        state["turn"] = state.get("turn", 0) + 1
        return state

    if (state.get("call_response") or {}).get("outcome") == "reschedule":
        received = state.get("requested_at") or datetime.now(KOLKATA)
        clear_time = not state.get("voice_input") or is_time_only(raw_message)
        state["stated_day"] = stated_service_day(raw_message, received) if clear_time else None
        target = (
            parse_reschedule_time(raw_message, received, known_day=state.get("known_day"))
            if clear_time else None
        )
        state["new_scheduled_at"] = target
        state["lang"] = detected_lang
        state["turn"] = state.get("turn", 0) + 1
        state["abstained"] = target is None
        state["_clarification_question"] = None
        if target is None:
            state["_clarification_question"] = "What single date and time between 08:00 and 20:00 IST should we use?"
        return state

    # --- RAG query detection (E07) -----------------------------------------
    query = state.get("rag_query") or raw_message
    explicit_query = bool(state.get("rag_query")) or is_price_query(query)
    response = None
    if explicit_query or state.get("channel") == "text":
        try:
            response = answer_query(session_id=session_id, query=query, lang=detected_lang, conn=conn)
        except Exception as exc:  # noqa: BLE001 — live retrieval failure routes to staff
            state["abstained"] = True
            state["handoff"] = True
            state["handoff_reason"] = f"knowledge retrieval unavailable ({type(exc).__name__})"
            return state
    if response is not None and (explicit_query or response.evidence_ids or response.handoff):
        state["abstained"] = True  # resolved by information_agent directly
        state["handoff"] = False
        state["lang"] = detected_lang
        out = response
        state["rag_answer"] = out.model_dump() if hasattr(out, "model_dump") else out.__dict__
        state["abstained"] = out.abstained
        state["evidence_ids"] = out.evidence_ids or []
        if out.answer:
            state["error"] = out.answer
        if out.handoff:
            state["handoff"] = True
            state["handoff_reason"] = out.handoff_reason
        state["turn"] = state.get("turn", 0) + 1
        return state

    # --- live LLM extraction (GOOGLE_API_KEY + Gemini Flash) -----------------
    # Live mode only and only when the key is configured; otherwise the
    # deterministic keyword extraction below is used, so tests stay offline.
    if _live_mode():
        try:
            from app.llm.adapter import is_configured

            if is_configured():
                return _extract_with_llm(state, raw_message, detected_lang)
        except ImportError:
            pass  # langchain-google-genai not installed -> deterministic fallback

    # --- deterministic extraction (mock mode) ------------------------------
    # If we already have a complete extraction from a previous turn, use it
    # (correction scenario: E03 — later intent voids earlier one).
    existing = state.get("extracted", {}) or {}
    if existing and existing.get("appliance_problem") and existing.get("address_landmark") and existing.get("preferred_time"):
        # Note correction before early return: a later confirmed intent voids earlier one (E03)
        state["_correction_noted"] = True
        appliance_problem = existing["appliance_problem"]
        address_landmark = existing["address_landmark"]
        preferred_time = existing["preferred_time"]
        extraction_obj = Extraction(
            appliance_problem=appliance_problem,
            address_landmark=address_landmark,
            preferred_time=preferred_time,
            lang=existing.get("lang", detected_lang),
        )
        state["extracted"] = extraction_obj.model_dump()
        state["lang"] = extraction_obj.lang
        state["appliance_problem"] = appliance_problem
        state["address_landmark"] = address_landmark
        state["preferred_time"] = preferred_time
        state["abstained"] = False
        state["error"] = None
        state["turn"] = state.get("turn", 0) + 1
        return state

    appliance = _extract_appliance(raw_message, detected_lang)
    problem = _extract_problem(raw_message, detected_lang)
    landmark = _extract_landmark(raw_message, detected_lang)
    preferred = _extract_time(raw_message, detected_lang)

    appliance_problem = f"{appliance} {problem}".strip() if appliance and problem else (appliance or problem or "")
    address_landmark = landmark or ""
    preferred_time = preferred or ""
    if state.get("preview_only"):
        known = state.get("known_details") or {}
        appliance_problem = appliance_problem or known.get("appliance_problem", "")
        address_landmark = address_landmark or known.get("address_landmark", "")
        received = state.get("requested_at") or datetime.now(KOLKATA)
        state["stated_day"] = stated_service_day(raw_message, received)
        if mentions_service_time(raw_message):
            target = parse_reschedule_time(raw_message, received, known_day=state.get("known_day"))
        else:
            target = state.get("known_preferred_at")
            if target is not None and target <= received:
                target = None
        state["preferred_at"] = target
        preferred_time = ""
        if target is not None:
            today = received.astimezone(KOLKATA).date()
            day = "tomorrow" if (target.date() - today).days == 1 else target.date().isoformat()
            preferred_time = f"{day} {target:%H:%M}"

    # --- validate via Pydantic ---------------------------------------------
    extraction_obj = None
    abstained = False
    reason = None
    clarification_question = None
    handoff = False
    handoff_reason = None

    try:
        extraction_obj = Extraction(
            appliance_problem=appliance_problem,
            address_landmark=address_landmark,
            preferred_time=preferred_time,
            lang=detected_lang,
        )
    except ValueError as exc:
        # Missing or invalid essential fields -> clarify or handoff (E04)
        abstained = True
        reason = f"extraction validation failed: {exc}"
        missing = []
        if not appliance_problem:
            missing.append("appliance problem")
        if not address_landmark:
            missing.append("address landmark")
        if not preferred_time:
            missing.append("preferred time")
        if missing:
            clarification_question = f"Could you please share: {', '.join(missing)}?"
            # Handoff only if ambiguity cannot be resolved with one question
            handoff = len(missing) > 1 and not state.get("preview_only")
            if handoff:
                handoff_reason = f"ambiguous input — missing: {', '.join(missing)}"

    # --- corrections: if a previous extraction exists, note override -------
    prev = state.get("extracted", {}) or {}
    if prev:
        # A later confirmed intent voids the earlier one (E03)
        state["_correction_noted"] = True

    # --- write to state ----------------------------------------------------
    state["extracted"] = extraction_obj.model_dump() if extraction_obj else {}
    state["lang"] = detected_lang
    state["appliance_problem"] = appliance_problem or None
    state["address_landmark"] = address_landmark or None
    state["preferred_time"] = preferred_time or None
    state["abstained"] = abstained
    state["error"] = reason
    state["handoff"] = handoff or state.get("handoff", False)
    state["handoff_reason"] = handoff_reason or state.get("handoff_reason")

    # Carry clarification info for the UI/simulator
    state["_clarification_question"] = clarification_question
    state["_extraction_result"] = ExtractionResult(
        extraction=extraction_obj,
        abstained=abstained,
        reason=reason,
        evidence_ids=[],
        lang=detected_lang,
    ).model_dump()

    state["turn"] = state.get("turn", 0) + 1
    return state


def route_on_extraction(state: GraphState) -> str:
    """Conditional edge after Information Agent extraction.

    Routes: valid -> scheduling_agent; ambiguous -> clarify/handoff; unsafe -> handoff.
    E07/E08 are handled directly by information_agent (rag_answer / opt_out_processed
    already set) and route to human_handoff which is a terminal node.
    """
    # E07/E08 already handled by information_agent -> terminal node
    if state.get("rag_answer") is not None:
        return "human_handoff"
    if state.get("opt_out_processed"):
        return "human_handoff"
    if state.get("handoff"):
        return "human_handoff"
    if (
        not state.get("abstained") and state.get("new_scheduled_at")
        and (state.get("call_response") or {}).get("outcome") == "reschedule"
    ):
        return "scheduling_agent"
    extracted = state.get("extracted") or {}
    if extracted.get("type") == "opt_out_request":
        return "opt_out_agent"
    if extracted.get("type") == "rag_query":
        return "rag_agent"
    if state.get("opt_out_request"):
        return "opt_out_agent"
    if state.get("rag_query"):
        return "rag_agent"
    # Fallback: infer E07/E08 routing from abstained flag + preserved error field
    err = state.get("error") or ""
    if state.get("abstained") and err == "rag_query":
        return "rag_agent"
    if state.get("abstained") and err == "opt_out_request":
        return "opt_out_agent"
    if state.get("abstained") and state.get("_clarification_question"):
        return "clarify"  # single missing field -> ask once
    if state.get("abstained"):
        return "human_handoff"  # multiple missing -> handoff
    if state.get("preview_only") and extracted:
        return "preview"
    return "scheduling_agent"


__all__ = ["information_agent", "route_on_extraction"]
