# Skill: grounded RAG and structured extraction

**Type:** Portable repository-local skill definition (markdown spec).
**Purpose:** Verify RAG answers require retrieved evidence, abstention without evidence, structured validated extraction, provenance, and bilingual parity.
**Applies to:** app/services/retrieval.py, app/services/guardrails.py, app/schemas/extraction.py, knowledge/faq.json, knowledge/price_list.json (planned).

## Input
- Retrieval + guardrails code, FAQ/price fixtures, extraction schema, sample inputs (Hindi/English).

## Steps
1. Confirm RAG search runs against pgvector before any answer; `evidence_ids` recorded with answered traces.
2. Confirm no-hit → abstained=true, explicit inability to answer, human-routing option; no fabricated price (E07).
3. Confirm burning smell / gas smell → safety guidance only + urgent handoff; no repair instructions, no medical advice (E06).
4. Confirm price_list stores bands only; no exact invented prices; no confidence guarantees anywhere.
5. Confirm extraction output validated by Pydantic (appliance_problem, address_landmark, preferred_time Asia/Kolkata, lang) before any DB write.
6. Confirm bilingual parity: equivalent Hindi and English inputs produce equivalent structured JSON (extra X5).
7. Report: grounded / abstains / unsafe pattern found / parity gap.

## Output
RAG/extraction verification note. Any unsafe pattern (repair advice for burning smell, fabricated price) is a blocking finding reported to Role G.
