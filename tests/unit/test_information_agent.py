"""Information Agent unit tests (offline, deterministic).

Covers bilingual extraction (E03 corrections, E04 ambiguity), safety
detection (burning smell -> handoff), Pydantic validation.
"""

from __future__ import annotations

from app.agents.information_agent import (
    _extract_with_llm,
    information_agent,
    route_on_extraction,
)
from app.workflow.state import GraphState


def _make_state(
    session_id="s-1",
    raw_message="",
    appliance_problem=None,
    address_landmark=None,
    preferred_time=None,
    lang=None,
    extracted=None,
    handoff=False,
    handoff_reason=None,
):
    return GraphState(
        session_id=session_id,
        channel="text",
        turn=0,
        customer_id=None,
        visit_id=None,
        appliance_problem=appliance_problem,
        address_landmark=address_landmark,
        preferred_time=preferred_time,
        lang=lang or "en",
        extracted=extracted or {},
        call_response={},
        decision={},
        handoff=handoff,
        handoff_reason=handoff_reason,
        opt_out=False,
        evidence_ids=[],
        abstained=False,
        error=None,
        _raw_input=raw_message,
    )


# --- Bilingual extraction ---------------------------------------------------

def test_english_extraction_valid():
    state = _make_state(
        raw_message="My refrigerator is not cooling. I live near Durgapur Market. I prefer tomorrow morning 10 AM.",
        appliance_problem="refrigerator not cooling",
        address_landmark="near Durgapur Market",
        preferred_time="tomorrow morning 10 AM",
    )
    result = information_agent(state)
    ext = result["extracted"]
    assert ext.get("appliance_problem") == "refrigerator not cooling"
    assert ext.get("address_landmark") == "near Durgapur Market"
    assert result["abstained"] is False
    assert result["handoff"] is False
    assert result["lang"] == "en"


def test_hindi_extraction_valid():
    state = _make_state(
        raw_message="मेरा फ्रिज ठंडा नहीं कर रहा। मैं दुर्गापुर मार्केट के पास रहता हूं। कल सुबह 10 बजे सुविधाजनक है।",
        lang="hi",
    )
    result = information_agent(state)
    ext = result["extracted"]
    assert ext.get("appliance_problem") != ""
    assert ext.get("address_landmark") != ""
    assert result["lang"] == "hi"
    assert result["abstained"] is False


def test_hindi_extraction_parity_with_english():
    """X5: equivalent Hindi and English inputs produce equivalent structure."""
    en_state = _make_state(
        raw_message="My refrigerator is not cooling. I live near Durgapur Market. I prefer tomorrow morning 10 AM.",
    )
    hi_state = _make_state(
        raw_message="मेरा फ्रिज ठंडा नहीं कर रहा। मैं दुर्गापुर मार्केट के पास रहता हूं। कल सुबह 10 बजे सुविधाजनक है।",
        lang="hi",
    )
    en_result = information_agent(en_state)
    hi_result = information_agent(hi_state)
    for field, expected in {
        "appliance_problem": "refrigerator not cooling",
        "address_landmark": "near Durgapur Market",
        "preferred_time": "tomorrow 10:00",
    }.items():
        assert en_result["extracted"][field] == hi_result["extracted"][field] == expected
    assert en_result["extracted"].get("lang") == "en"
    assert hi_result["extracted"].get("lang") == "hi"


def test_live_extraction_prompt_preserves_fault_and_landmark_relation(monkeypatch):
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda

    from app.llm import adapter

    def fake_model(prompt_value):
        prompt = prompt_value.to_string()
        assert "concise lowercase noun-and-fault phrase" in prompt
        assert "preserve negation" in prompt
        assert "preserve the stated landmark relationship" in prompt
        assert "never invent a relationship" in prompt
        assert "stated day/date followed by HH:MM in 24-hour format" in prompt
        assert "Never invent an absent day or exact time" in prompt
        return AIMessage(content=(
            '{"appliance_problem":"washing machine not draining",'
            '"address_landmark":"opposite Station Road",'
            '"preferred_time":"tomorrow 11:00","lang":"en"}'
        ))

    monkeypatch.setattr(adapter, "get_chat_model", lambda **kwargs: RunnableLambda(fake_model))
    result = _extract_with_llm(
        {"session_id": "offline"},
        "My washing machine is not draining opposite Station Road tomorrow at 11 AM.",
        "en",
    )
    assert not result.get("handoff")
    assert result["extracted"]["appliance_problem"] == "washing machine not draining"
    assert result["extracted"]["address_landmark"] == "opposite Station Road"


def test_provider_initialization_failure_hands_off_without_echoing_details(monkeypatch):
    from app.llm import adapter

    def unavailable(**kwargs):
        raise ValueError("synthetic internal provider detail")

    monkeypatch.setattr(adapter, "get_chat_model", unavailable)
    result = _extract_with_llm({"session_id": "offline"}, "Synthetic message", "en")
    assert result["handoff"] and result["abstained"]
    assert result["extracted"] == {}
    assert result["error"] == "extraction failed (ValueError)"


# --- E03: Corrections -------------------------------------------------------

def test_correction_noted_when_prior_extraction_exists():
    state = _make_state(
        raw_message="My refrigerator is not cooling.",
        appliance_problem="refrigerator not cooling",
        address_landmark="near Durgapur Market",
        preferred_time="tomorrow 10 AM",
        extracted={
            "appliance_problem": "washing machine won't drain",
            "address_landmark": "near Asansol station",
            "preferred_time": "tomorrow afternoon",
            "lang": "en",
        },
    )
    result = information_agent(state)
    # Correction flag should be set when a previous extraction exists
    assert result.get("_correction_noted") is True


# --- E04: Ambiguity ---------------------------------------------------------

def test_ambiguous_missing_fields_handoff():
    """Multiple missing fields -> handoff (E04)."""
    state = _make_state(
        raw_message="I need help.",  # no appliance, no landmark, no time
        appliance_problem="",
        address_landmark="",
        preferred_time="",
    )
    result = information_agent(state)
    assert result["abstained"] is True
    assert result["handoff"] is True
    assert result["handoff_reason"] is not None
    assert route_on_extraction(result) == "human_handoff"


def test_ambiguous_single_field_clarify():
    """Single missing field -> clarify, not handoff (E04)."""
    state = _make_state(
        raw_message="My refrigerator is not cooling near Durgapur Market.",  # no time
        appliance_problem="refrigerator not cooling",
        address_landmark="near Durgapur Market",
        preferred_time="",
    )
    result = information_agent(state)
    assert result["abstained"] is True
    assert result["_clarification_question"] is not None
    assert result["handoff"] is False  # single missing -> clarify
    assert route_on_extraction(result) == "clarify"


# --- Safety: burning smell --------------------------------------------------

def test_burning_smell_handoff_no_repair_advice():
    """E06: burning smell -> urgent handoff, safety guidance only."""
    state = _make_state(
        raw_message="My geyser smells like it's burning",
        appliance_problem="geyser burning smell",
        address_landmark="Raniganj area",
        preferred_time="tomorrow evening",
    )
    result = information_agent(state)
    assert result["handoff"] is True
    assert "burning" in result["handoff_reason"].lower()
    assert result["abstained"] is True
    assert route_on_extraction(result) == "human_handoff"
    # No repair advice in extracted fields
    assert "open" not in str(result["extracted"]).lower()
    assert "repair yourself" not in str(result["extracted"]).lower()


def test_turn_incremented():
    state = _make_state(raw_message="My refrigerator is not cooling near Durgapur Market tomorrow 10 AM.")
    state["turn"] = 3
    result = information_agent(state)
    assert result["turn"] == 4
