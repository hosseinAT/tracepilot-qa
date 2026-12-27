"""Tenant and role restrictions are mandatory in both retrieval and case expansion."""

import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .domain import Principal, Source
from .encoder import Encoder
from .privacy import safe

VOCAB = json.loads(Path(__file__).with_name("vocabulary.json").read_text("utf-8"))
UPSERT = """INSERT INTO tp_source(tenant,key,incident,kind,access,record,document,embedding)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector)
ON CONFLICT (tenant,key) DO UPDATE SET incident=excluded.incident,kind=excluded.kind,
access=excluded.access,record=excluded.record,document=excluded.document,embedding=excluded.embedding"""

# An exact scan on a small, already scoped corpus avoids post-filter loss from ANN.
DENSE = """SELECT record, 1-(embedding <=> %s::vector) AS sim FROM tp_source
WHERE tenant=%s AND access=ANY(%s) ORDER BY sim DESC,key LIMIT 32"""
LEXICAL = """WITH q AS (
 SELECT to_tsquery('simple',%s) || to_tsquery('german',%s) AS terms
)
SELECT s.key FROM tp_source s CROSS JOIN q
WHERE s.tenant=%s AND s.access=ANY(%s) AND s.terms @@ q.terms
ORDER BY ts_rank_cd(s.terms,q.terms,32) DESC,s.key LIMIT 32"""
CASE_ROWS = """SELECT record FROM tp_source
WHERE tenant=%s AND access=ANY(%s) AND incident=%s ORDER BY key LIMIT 16"""


def migrate():
    with psycopg.connect(os.environ["TRACE_DB"]) as conn:
        conn.execute(Path(__file__).with_name("schema.sql").read_text())


class Store:
    def __init__(self, encoder: Encoder):
        self.encoder = encoder
        self.pool = ConnectionPool(
            os.environ["TRACE_DB"],
            min_size=1,
            max_size=8,
            timeout=5,
            kwargs={"connect_timeout": 4, "options": "-c statement_timeout=5000"},
            open=False,
        )
        self.pool.open(wait=True, timeout=10)

    def close(self):
        self.pool.close()

    def index(self, who: Principal, docs: list[Source], *, replace_demo=False):
        if not docs or any(d.access not in who.grants for d in docs):
            raise PermissionError("Ingestion denied")
        if replace_demo and who.tenant != "training":
            raise PermissionError("Demo only")
        clean = []
        for d in docs:
            clean.append(
                Source.model_validate({**d.model_dump(), "title": safe(d.title), "text": safe(d.text)})
            )
        bodies = [
            f"{d.case} {d.run or ''} {d.title.replace('_', ' ')} {d.text} {VOCAB.get(d.case, '') if d.kind == 'guide' and who.tenant == 'training' else ''}"
            for d in clean
        ]
        embeddings = self.encoder.encode(bodies)
        rows = [
            (who.tenant, d.key, d.case, d.kind, d.access, Jsonb(d.model_dump()), b, str(e.tolist()))
            for d, b, e in zip(clean, bodies, embeddings, strict=True)
        ]
        with self.pool.connection() as conn, conn.cursor() as cur:
            if replace_demo:
                cur.execute("DELETE FROM tp_source WHERE tenant=%s", (who.tenant,))
            cur.executemany(UPSERT, rows)
        return len(rows)

    def candidates(self, who: Principal, query: str, terms: str):
        vector = str(self.encoder.encode([query])[0].tolist())
        scope = (who.tenant, who.grants)
        with self.pool.connection() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            sparse = conn.execute(LEXICAL, (terms, terms, *scope)).fetchall() if terms else []
            dense = conn.execute(DENSE, (vector, *scope)).fetchall()
            ranks = {key: n for n, (key,) in enumerate(sparse, 1)}
            seen = {d["key"] for d, _ in dense}
            extras = sorted(set(ranks) - seen)
            if extras:
                dense += conn.execute(
                    """SELECT record,1-(embedding <=> %s::vector) AS sim
                FROM tp_source WHERE tenant=%s AND access=ANY(%s) AND key=ANY(%s)
                ORDER BY sim DESC,key""",
                    (vector, *scope, extras),
                ).fetchall()
        return [
            (Source.model_validate(d), float(sim), i if i <= 32 else 0, ranks.get(d["key"]))
            for i, (d, sim) in enumerate(dense, 1)
        ]

    def timeline(self, who: Principal, incident: str) -> list[Source]:
        with self.pool.connection() as conn:
            records = conn.execute(CASE_ROWS, (who.tenant, who.grants, incident)).fetchall()
        return [Source.model_validate(row[0]) for row in records]

    def audit(self, who: Principal, action: str, trace: str, elapsed: float, keys: list[str]):
        with self.pool.connection() as conn:
            conn.execute(
                """INSERT INTO tp_audit(tenant,actor,role,action,trace_id,duration_ms,sources)
              VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (who.tenant, who.actor, who.role, action, trace, elapsed, keys),
            )

    def ready(self):
        with self.pool.connection() as conn:
            return conn.execute("SELECT 1 FROM tp_source LIMIT 1").fetchone() is not None
