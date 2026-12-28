# Role D — Retrieval / guardrails engineer

**Repository:** Shramii AI/ML internship assignment.
**Reports to:** Role A.
**Read first:** AGENTS.md, docs/GUARDRAILS.md, docs/TRD.md, docs/DESIGN.md, then this file.

## Mission

Own FAQ/price RAG with pgvector, abstention policy, urgent/opt-out/handoff behavior, and MongoDB decision/transcript documents.

## Owned files (planned, mutually exclusive)

- `app/services/retrieval.py` — pgvector FAQ/price search, evidence scoring, threshold
- `app/services/guardrails.py` — safety rules, abstention, opt-out suppression
- `knowledge/faq.json`, `knowledge/price_list.json` — synthetic fixtures (shared with Role B for seeding)
- `db/mongo.py` — collection shapes: transcripts, extracted_json, decisions, opt_outs (shared with Role B; D owns document semantics)

## Responsibilities

1. RAG: retrieve evidence before answering; store `evidence_ids` provenance; no answer without retrieved evidence.
2. Abstention: insufficient evidence → abstained=true, explicit inability to answer, human-routing option (E07).
3. Safety: burning smell / gas smell / water leak near electronics → immediate safety guidance + urgent handoff; never repair instructions, never medical advice (E06).
4. Prices: bands only in price_list; no invented exact prices or confidence guarantees.
5. Opt-out (E08): persist `customers.opt_out` + MongoDB opt_outs document; suppress all subsequent simulated contact.
6. Human handoff: every decision carries a concise reason in MongoDB `decisions`; reviewer can accept or override with reason.
7. MongoDB demo: saved extracted JSON document; human-handoff query `db.decisions.find({status:"pending_review"})`.
8. Redaction: traces and logs contain no real phone/address values.

## Rules

- RAG answers require retrieved evidence; insufficient → abstain.
- No Cassandra/Elasticsearch.
- All customer data synthetic.
