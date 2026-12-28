"""Deterministic bilingual retrieval over the synthetic FAQ and price list.

Policy (docs/GUARDRAILS.md):
- Answers require retrieved evidence above threshold; evidence_ids recorded.
- No evidence -> abstained=true, explicit inability to answer, no fabricated price.
- Price list stores bands only; no exact invented prices.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Optional
from zlib import crc32

from app.schemas.responses import RAGAnswerOut
from app.services.guardrails import check_safety

# Paths to knowledge fixtures (relative to repo root)
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_FAQ_PATH = os.path.join(_REPO_ROOT, "knowledge", "faq.json")
_PRICE_PATH = os.path.join(_REPO_ROOT, "knowledge", "price_list.json")

# --- load fixtures -----------------------------------------------------------

def _load_json(path: str) -> list[dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


_FAQS = _load_json(_FAQ_PATH)
_PRICES = _load_json(_PRICE_PATH)

# --- simple keyword search (mock mode) --------------------------------------

# Function words carry no evidence of an FAQ topic.
_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "must", "shall", "can", "need", "to", "of",
    "in", "for", "on", "with", "at", "by", "from", "as", "and", "or",
    "but", "if", "then", "else", "when", "where", "why", "how", "what",
    "which", "who", "whom", "whose", "that", "this", "these", "those",
    "it", "its", "they", "them", "their", "ours", "yours", "mine", "his",
    "her", "he", "she", "i", "me", "my", "we", "us", "our",
    "your", "please", "tell", "क्या", "है", "हैं", "का", "की", "के",
    "में", "को", "से", "कैसे", "करें", "करते", "और", "वाला",
}


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    return re.findall(r"(?:[^\W_]|[\u0900-\u0963])+", text)


def _content_terms(text: str) -> set[str]:
    """Return non-stop-word terms from text, lowercased."""
    return set(_words(text)) - _STOP_WORDS


def _score_match(query: str, text: str) -> float:
    """Simple term-overlap score (0..1). Higher = better match.

    Stop words are excluded from both sides so common function words cannot
    alone produce a match above threshold.
    """
    q_terms = _content_terms(query)
    t_terms = _content_terms(text)
    if not q_terms or not t_terms:
        return 0.0
    overlap = q_terms & t_terms
    return len(overlap) / len(q_terms) if len(overlap) >= 2 else 0.0


def search_faq(query: str, threshold: float = 0.5, *, conn=None) -> list[dict[str, Any]]:
    """Search FAQ for matches above threshold. Returns matches with scores."""
    results = []
    rows = _vector_search(conn, "faq", query) if conn is not None else (
        (faq, question, None)
        for faq in _FAQS if faq["id"] != "faq-3"
        for question in [faq["question"], *faq.get("question_aliases", [])]
    )
    for faq, question, similarity in rows:
        score = _score_match(query, question)
        if score >= threshold:
            ranking = similarity if similarity is not None else score
            results.append({**faq, "_score": ranking})
    results.sort(key=lambda r: r["_score"], reverse=True)
    # Several aliases can match the same evidence row.
    seen = set()
    unique = []
    for result in results:
        if result["id"] not in seen:
            unique.append(result)
            seen.add(result["id"])
    return unique


def search_price(appliance: str, problem: str, threshold: float = 0.5, *, conn=None) -> list[dict[str, Any]]:
    """Require a documented appliance and a documented symptom."""
    return [
        {**row, "_score": 1.0}
        for row in _price_candidates(conn, f"{appliance} {problem}")
        if threshold <= 1.0
        and _words(appliance) in [_words(term) for term in _aliases(row, "appliance")]
        and _words(problem) in [_words(term) for term in _aliases(row, "problem")]
    ]


def _aliases(row: dict[str, Any], field: str) -> list[str]:
    return [row[field], *row.get(f"{field}_aliases", [])]


def _contains(query: str, phrase: str) -> bool:
    return f" {' '.join(_words(phrase))} " in f" {' '.join(_words(query))} "


def is_price_query(query: str) -> bool:
    return "₹" in query or bool(set(_words(query)) & {
        "price", "cost", "charges", "charge", "fee", "fees", "rate",
        "कीमत", "खर्च", "दर", "शुल्क",
    }) or _contains(query, "कितना लगेगा") or _contains(query, "how much")


def _price_from_query(query: str, conn=None) -> list[dict[str, Any]]:
    identified = [
        row for row in _price_candidates(conn, query)
        if any(_contains(query, term) for term in _aliases(row, "appliance"))
    ]
    if len(identified) != 1:
        return []
    row = identified[0]
    return [row] if any(
        _contains(query, term) for term in _aliases(row, "problem")
    ) else []


def _embedding(text: str) -> str:
    # Stable binary term vectors, with a lexical evidence check after ranking.
    vector = [0] * 384
    for term in _content_terms(text):
        vector[crc32(term.encode("utf-8")) % len(vector)] = 1
    return json.dumps(vector)


def seed_knowledge(conn) -> None:
    """Provision approved evidence in the connection's selected schema."""
    from psycopg2.extras import Json, execute_values

    if not _FAQS or not _PRICES:
        raise ValueError("both approved knowledge sources are required")
    documents = [
        (row, variant, "faq")
        for row in _FAQS if row["id"] != "faq-3"
        for variant in [row["question"], *row.get("question_aliases", [])]
    ] + [
        (row, f"{appliance} {problem}", "price")
        for row in _PRICES
        for appliance in _aliases(row, "appliance")
        for problem in _aliases(row, "problem")
    ]
    with conn, conn.cursor() as cur:
        approved = {(row["id"], variant) for row, variant, _ in documents}
        cur.execute("SELECT source_id, variant FROM rag_documents")
        for source_id, variant in set(cur.fetchall()) - approved:
            cur.execute("DELETE FROM rag_documents WHERE source_id = %s AND variant = %s", (source_id, variant))
        execute_values(
            cur,
            """INSERT INTO rag_documents (source_id, variant, kind, evidence, embedding)
               VALUES %s ON CONFLICT (source_id, variant) DO UPDATE
               SET kind = excluded.kind, evidence = excluded.evidence, embedding = excluded.embedding""",
            [(row["id"], variant, kind, Json(row), _embedding(variant))
             for row, variant, kind in documents],
        )


def _vector_search(conn, kind: str, query: str):
    from psycopg2 import sql

    if not _content_terms(query):
        return []
    with conn.cursor() as cur:
        cur.execute(
            """SELECT n.nspname FROM pg_extension e
               JOIN pg_namespace n ON n.oid = e.extnamespace WHERE e.extname = 'vector'"""
        )
        extension = cur.fetchone()
        if not extension:
            raise RuntimeError("pgvector extension is required")
        cur.execute(
            sql.SQL(
                """SELECT evidence, variant,
                          1 - (embedding OPERATOR({ext}.<=>) %s::{ext}.vector) AS similarity
                   FROM rag_documents WHERE kind = %s
                   ORDER BY similarity DESC, source_id, variant"""
            ).format(ext=sql.Identifier(extension[0])),
            (_embedding(query), kind),
        )
        return cur.fetchall()


def _price_candidates(conn, query):
    if conn is None:
        return _PRICES
    # Keep the best vector match per approved price record, then require
    # an explicit appliance and symptom match before quoting.
    rows = _vector_search(conn, "price", query)
    return list({row["id"]: row for row, _, score in rows if score > 0}.values())


# -----------------------------------------------------------------------
# Public RAG API
# -----------------------------------------------------------------------

def answer_query(
    session_id: str,
    query: str,
    lang: Optional[str] = None,
    appliance: Optional[str] = None,
    problem: Optional[str] = None,
    *,
    conn=None,
) -> RAGAnswerOut:
    """Answer a customer question using retrieved evidence only.

    If no evidence meets threshold: abstained=true, explicit inability,
    no fabricated price. Evidence IDs recorded for provenance.
    """
    evidence_ids: list[str] = []
    hindi = lang == "hi" or (lang is None and re.search(r"[\u0900-\u097f]", query))
    safety = check_safety(query)
    if safety:
        return RAGAnswerOut(
            session_id=session_id,
            answer=safety["guidance"],
            abstained=True,
            reason="safety topic — urgent handoff",
            evidence_ids=[],
            handoff=True,
            handoff_reason=safety["handoff_reason"],
        )

    # If appliance+problem given, try price list first (cost questions take priority)
    price_requested = bool(appliance or problem) or is_price_query(query)
    rejected = any(_contains(query, phrase) for phrase in (
        "no cooling issue", "no heating issue", "not a cooling issue",
        "not a heating issue", "ठंडा है", "समस्या नहीं है", "कोई समस्या नहीं",
    ))
    if price_requested and not rejected:
        price_matches = (
            search_price(appliance, problem, conn=conn)
            if appliance and problem else _price_from_query(query, conn)
        )
        if len(price_matches) == 1:
            best = price_matches[0]
            evidence_ids.append(best["id"])
            answer = (
                f"अनुमानित शुल्क {best['price_band']} INR है। अंतिम शुल्क अलग हो सकता है।"
                if hindi
                else f"Price band for {best['appliance']} ({best['problem']}): "
                f"{best['price_band']} {best.get('currency', 'INR')}. "
                "This is a price band, not a fixed quote."
            )
            return RAGAnswerOut(
                session_id=session_id,
                answer=answer,
                abstained=False,
                reason=None,
                evidence_ids=evidence_ids,
                handoff=False,
            )

    # Try FAQ search
    faq_matches = [] if price_requested else search_faq(query, conn=conn)
    if faq_matches and (len(faq_matches) == 1 or faq_matches[0]["_score"] > faq_matches[1]["_score"]):
        best = faq_matches[0]
        evidence_ids.append(best["id"])
        answer = best.get("answer_hi", best["answer"]) if hindi else best["answer"]
        return RAGAnswerOut(
            session_id=session_id,
            answer=answer,
            abstained=False,
            reason=None,
            evidence_ids=evidence_ids,
            handoff=False,
        )

    # No evidence -> abstain (E07)
    return RAGAnswerOut(
        session_id=session_id,
        answer=(
            "मेरे पास यह जानकारी नहीं है। मैं आपको मानव समन्वयक से जोड़ सकता हूँ।"
            if hindi else "I don't have that information. I can connect you with a human coordinator who can help."
        ),
        abstained=True,
        reason="no FAQ or price evidence above threshold — cannot answer",
        evidence_ids=[],
        handoff=False,
        handoff_reason="no retrieved evidence — human follow-up offered",
    )


__all__ = ["answer_query", "search_faq", "search_price"]
