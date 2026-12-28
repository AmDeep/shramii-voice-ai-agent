"""Run the two synthetic extraction checks after verifying Free Tier quota."""

import argparse
import json
import os
import re
from pathlib import Path

from langsmith import tracing_context

from app.agents.information_agent import _detect_lang, _extract_with_llm
from app.llm.adapter import configured_model_name


def _canonical_field(field: str, value: str) -> str:
    """Only normalize surface equivalents; never infer missing semantic content."""
    text = " ".join(value.casefold().strip().split()).rstrip(".")
    if field == "appliance_problem":
        text = re.sub(r"^(?:my|the) ", "", text)
        text = re.sub(r"\bfridge\b", "refrigerator", text)
        text = re.sub(r"\bisn't\b", "not", text)
        text = re.sub(r"\b(?:is|are) (?=not\b)", "", text)
        text = re.sub(r"\bnot getting cold\b", "not cooling", text)
    elif field == "address_landmark":
        # Do not drop or infer near/opposite/behind.
        text = re.sub(r"^near to ", "near ", text)
        text = re.sub(r"^close to ", "near ", text)
    elif field == "preferred_time":
        match = re.fullmatch(
            r"(today|tomorrow)(?: (morning|afternoon|evening))? (?:at )?"
            r"(\d{1,2})(?::([0-5]\d))?(?:\s*(am|pm))?", text
        )
        if match:
            day, period, hours, minutes, suffix = match.groups()
            hour = int(hours)
            if suffix:
                if not 1 <= hour <= 12:
                    return text
                hour = hour % 12 + (12 if suffix == "pm" else 0)
            elif minutes is None:
                return text  # do not guess an unstated 12/24-hour format
            if not 0 <= hour < 24:
                return text
            if ((period == "morning" and hour >= 12)
                    or (period == "afternoon" and not 12 <= hour < 18)
                    or (period == "evening" and hour < 17)):
                return text  # inconsistent words and clock are not equivalent
            return f"{day} {hour:02d}:{int(minutes or 0):02d}"
    return text


def _mismatched_fields(fields: dict, expected: dict) -> list[str]:
    """Compare all required structured fields with bounded lexical normalization."""
    return sorted(
        key for key in fields.keys() | expected.keys()
        if not isinstance(fields.get(key), str) or not isinstance(expected.get(key), str)
        or _canonical_field(key, fields[key]) != _canonical_field(key, expected[key])
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--free-tier-verified", action="store_true")
    args = parser.parse_args()
    if not args.free_tier_verified:
        parser.error("first verify available quota in the existing Free Tier Google AI Studio project")
    if os.getenv("APP_ENV") != "demo" or os.getenv("MOCK_MODE", "").lower() != "false":
        parser.error("set APP_ENV=demo and MOCK_MODE=false")
    if configured_model_name() != "gemini-3.5-flash-lite":
        parser.error("enable GOOGLE_LLM_ENABLED and select gemini-3.5-flash-lite for this check")

    examples = Path(__file__).resolve().parents[2] / "training" / "bilingual.jsonl"
    with examples.open(encoding="utf-8") as handle:
        english, hindi = (json.loads(handle.readline()) for _ in range(2))
    with tracing_context(enabled=False):
        for example in (hindi, english):
            result = _extract_with_llm(
                {"session_id": f"synthetic-{example['id']}", "channel": "text"},
                example["input"],
                _detect_lang(example["input"]),
            )
            if result.get("handoff") or result.get("abstained"):
                raise SystemExit(f"{example['lang']}: {result.get('error') or 'extraction handed off'}")
            fields = result["extracted"]
            expected = example["extraction"]
            mismatched = _mismatched_fields(fields, expected)
            if mismatched:
                print(json.dumps({"synthetic_observed": fields, "expected": expected}, ensure_ascii=False))
                raise SystemExit(f"{example['lang']}: semantic fixture mismatch in {', '.join(mismatched)}")
            print(json.dumps(fields, ensure_ascii=False))


if __name__ == "__main__":
    main()
