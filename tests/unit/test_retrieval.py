"""RAG retrieval unit tests (offline, deterministic, no external APIs).

Covers FAQ hit, price band hit, abstention (E07), safety handoff (E06).
"""

from __future__ import annotations

import pytest

from app.services.retrieval import answer_query, search_faq, search_price

# --- FAQ hit ----------------------------------------------------------------

def test_faq_hit_returns_answer_with_evidence():
    result = answer_query(
        session_id="s-r1",
        query="How do I book a repair visit?",
    )
    assert result.abstained is False
    assert result.answer is not None
    assert "pressing 1" in result.answer.lower() or "booking" in result.answer.lower()
    assert len(result.evidence_ids) > 0
    assert result.handoff is False


def test_faq_search_returns_matches():
    matches = search_faq("how do I book a repair visit")
    assert len(matches) > 0
    assert matches[0]["id"] == "faq-2"
    assert "_score" in matches[0]


# --- Price band hit ---------------------------------------------------------

def test_price_band_returns_band_not_exact_price():
    result = answer_query(
        session_id="s-r2",
        query="refrigerator cooling issue",
        appliance="refrigerator",
        problem="cooling issue",
    )
    assert result.abstained is False
    assert result.answer is not None
    assert "₹" in result.answer  # price band, not exact
    assert "band" in result.answer.lower()  # explicitly a band, not a quote
    assert len(result.evidence_ids) > 0


def test_price_search_returns_bands():
    matches = search_price("refrigerator", "cooling issue")
    assert len(matches) > 0
    assert matches[0]["id"] == "price-1"
    assert "price_band" in matches[0]


# --- E07: Abstention --------------------------------------------------------

def test_unknown_cost_abstains_no_fabricated_price():
    result = answer_query(
        session_id="s-r3",
        query="How much does a toaster repair cost?",
        appliance="toaster",
        problem="not heating",
    )
    assert result.abstained is True
    assert result.answer is not None
    assert "don't have" in result.answer.lower() or "don't know" in result.answer.lower()
    assert "₹" not in result.answer  # no fabricated price
    assert result.evidence_ids == []


def test_out_of_scope_query_abstains():
    """Out-of-scope natural-language query must not match any FAQ via stop words.

    "What is the meaning of life?" contains only stop words ("is", "the", "of")
    that overlap faq-6's answer; with stop-word filtering this must abstain.
    """
    result = answer_query(
        session_id="s-r4",
        query="What is the meaning of life?",
    )
    assert result.abstained is True
    assert result.answer is not None
    assert len(result.evidence_ids) == 0


# --- Safety: burning smell via RAG ------------------------------------------

def test_burning_smell_rag_handoff():
    """E06: RAG never answers burning smell with repair advice."""
    result = answer_query(
        session_id="s-r5",
        query="My heater smells like burning, what should I do?",
    )
    assert result.handoff is True
    assert result.abstained is True
    assert "switch off" in result.answer.lower() or "mains" in result.answer.lower()
    assert "repair yourself" not in result.answer.lower()
    assert "open it" not in result.answer.lower()


def test_gas_smell_rag_handoff():
    result = answer_query(
        session_id="s-r6",
        query="I smell gas near the stove",
    )
    assert result.handoff is True
    assert result.abstained is True
    assert "evacuate" in result.answer.lower()


# --- Positive retrieval controls ---------------------------------------------

def test_service_hours_matches_faq6():
    """Positive control: asking about service hours must match faq-6."""
    matches = search_faq("service hours")
    assert len(matches) > 0
    assert matches[0]["id"] == "faq-6"
    assert matches[0]["_score"] >= 0.5


def test_service_hours_answer_contains_window():
    """Positive control: service-hours answer states the 08:00–20:00 window."""
    result = answer_query(
        session_id="s-r7",
        query="What are your service hours?",
    )
    assert result.abstained is False
    assert "08:00" in result.answer
    assert "20:00" in result.answer
    assert "Asia/Kolkata" in result.answer
    assert len(result.evidence_ids) > 0
    assert result.evidence_ids[0] == "faq-6"


@pytest.mark.parametrize(("query", "evidence"), [
    ("सेवा समय क्या है?", ["faq-6"]),
    ("आपका service समय क्या है?", ["faq-6"]),
    ("जीवन का अर्थ क्या है?", []),
    ("फ्रिज ठंडा नहीं कर रहा, कितना खर्च होगा?", ["price-1"]),
    ("What does fridge not cooling cost?", ["price-1"]),
    ("फ्रिज compressor बदलने की कीमत क्या है?", []),
    ("What does toaster repair cost?", []),
    ("There is no cooling issue with the refrigerator. What will it cost?", []),
])
def test_bilingual_grounding_and_abstention(query, evidence):
    result = answer_query(session_id="s-r8", query=query)
    assert result.evidence_ids == evidence
    assert result.abstained is (not evidence)
