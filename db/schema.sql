-- Shramii assignment — PostgreSQL schema (canonical booking truth).
-- Created Phase 1. To be loaded into a local PostgreSQL instance.
-- All timestamps are stored with time zone; application assumes Asia/Kolkata.

-- Locations (Paschim Bardhaman service area — synthetic mock locations)
CREATE TABLE locations (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,        -- Durgapur, Asansol, Raniganj, Andal
    area          TEXT NOT NULL,                -- Paschim Bardhaman
    timezone      TEXT NOT NULL DEFAULT 'Asia/Kolkata'
);

-- Repair skills
CREATE TABLE skills (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE                  -- refrigerator, washing machine, geyser, …
);

-- Technicians (locations/skills stored relationally, not per-tech JSON files)
CREATE TABLE technicians (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    location_id INTEGER NOT NULL REFERENCES locations(id),
    active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Technician <> skills (many-to-many)
CREATE TABLE technician_skills (
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    skill_id      INTEGER NOT NULL REFERENCES skills(id),
    PRIMARY KEY (technician_id, skill_id)
);

-- Customers (synthetic data only; opt-out flag suppresses simulated contact)
CREATE TABLE customers (
    id         SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    phone_syn  TEXT NOT NULL,        -- synthetic phone number
    address_landmark TEXT NOT NULL,  -- landmark-only address, synthetic
    opt_out    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Visits / bookings (canonical booking truth)
CREATE TABLE visits (
    id              SERIAL PRIMARY KEY,
    customer_id     INTEGER NOT NULL REFERENCES customers(id),
    technician_id   INTEGER NOT NULL REFERENCES technicians(id),
    scheduled_at    TIMESTAMPTZ NOT NULL,          -- Asia/Kolkata
    status          TEXT NOT NULL DEFAULT 'available',  -- available|held|confirmed|cancelled|completed
    hold_expires_at TIMESTAMPTZ,                   -- authoritative DB time
    idempotency_key TEXT UNIQUE,                   -- safe retries / idempotency
    reason          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- No overlapping active bookings per technician per time slot.
CREATE UNIQUE INDEX visits_no_overlap_active
    ON visits (technician_id, scheduled_at)
    WHERE status IN ('held', 'confirmed');

-- Keep request results independently of the visit lifecycle.
CREATE TABLE IF NOT EXISTS booking_requests (
    request_key TEXT PRIMARY KEY,
    operation TEXT NOT NULL,
    arguments JSONB NOT NULL,
    result JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Call responses (simulated DTMF outcomes; invalid / no_answer persist without booking mutation)
CREATE TABLE call_responses (
    id         SERIAL PRIMARY KEY,
    visit_id   INTEGER REFERENCES visits(id),
    dtmf       TEXT,                    -- '1' | '2' | '3' | other | NULL
    outcome    TEXT NOT NULL,           -- confirmed | cancelled | reschedule | invalid | no_answer
    raw_input  TEXT,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE call_responses ADD COLUMN IF NOT EXISTS request_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS call_responses_request_key
    ON call_responses (request_key) WHERE request_key IS NOT NULL;

-- Waitlist (eligibility + deterministic ranking)
CREATE TABLE waitlist (
    id          SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    skill_id    INTEGER NOT NULL REFERENCES skills(id),
    eligible    BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Schedules (per technician/day summary for demo queries)
CREATE TABLE schedules (
    id         SERIAL PRIMARY KEY,
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    visit_date DATE NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end   TIMESTAMPTZ NOT NULL,
    status     TEXT NOT NULL DEFAULT 'available'
);

-- FAQ (pgvector RAG store — synthetic only)
CREATE TABLE faqs (
    id          SERIAL PRIMARY KEY,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL,
    embedding   vector(384),              -- pgvector; dimension depends on embedding model
    evidence_url TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Price list (price bands only — no invented exact prices)
CREATE TABLE price_list (
    id          SERIAL PRIMARY KEY,
    appliance   TEXT NOT NULL,
    problem     TEXT NOT NULL,
    price_band  TEXT NOT NULL,            -- e.g. "₹500–₹1,500"
    currency    TEXT NOT NULL DEFAULT 'INR',
    valid_from  DATE NOT NULL DEFAULT CURRENT_DATE
);

-- One vector per bilingual question or appliance/symptom alias combination.
CREATE TABLE IF NOT EXISTS rag_documents (
    source_id TEXT NOT NULL,
    variant TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('faq', 'price')),
    evidence JSONB NOT NULL,
    embedding vector(384) NOT NULL,
    PRIMARY KEY (source_id, variant)
);

-- Indexes for scheduling lookups
CREATE INDEX idx_visits_tech_time ON visits (technician_id, scheduled_at);
CREATE INDEX idx_visits_status    ON visits (status);
CREATE INDEX idx_visits_customer  ON visits (customer_id);
CREATE INDEX idx_call_responses_visit ON call_responses (visit_id);
CREATE INDEX idx_waitlist_loc_skill_eligible
    ON waitlist (location_id, skill_id, eligible);
CREATE INDEX idx_faqs_embedding ON faqs USING ivfflat (embedding vector_cosine_ops);
