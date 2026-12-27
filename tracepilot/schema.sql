CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS tp_source (
 tenant text NOT NULL,
 key text NOT NULL,
 incident text NOT NULL,
 kind text NOT NULL,
 access text NOT NULL CHECK (access IN ('qa','ops')),
 record jsonb NOT NULL,
 document text NOT NULL,
 embedding vector(384) NOT NULL,
 terms tsvector GENERATED ALWAYS AS
 (to_tsvector('german',document) || to_tsvector('simple',document)) STORED,
 PRIMARY KEY (tenant,key)
);
CREATE INDEX IF NOT EXISTS tp_terms ON tp_source USING gin(terms);
CREATE INDEX IF NOT EXISTS tp_case ON tp_source (tenant,incident,access);
CREATE TABLE IF NOT EXISTS tp_audit (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 created timestamptz NOT NULL DEFAULT now(),
 tenant text NOT NULL, actor text NOT NULL, role text NOT NULL,
 action text NOT NULL, trace_id text NOT NULL, duration_ms real NOT NULL,
 sources text[] NOT NULL
);
CREATE INDEX IF NOT EXISTS tp_audit_time ON tp_audit(created);
