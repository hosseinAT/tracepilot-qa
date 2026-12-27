"""Reciprocal rank fusion with a second pass that rewards independent source types."""

import re
from collections import defaultdict

from langchain_core.runnables import RunnableLambda
from langsmith import tracing_context

from .domain import Match, Principal, Search, identifiers
from .privacy import safe
from .store import VOCAB, Store

STOP = set(
    "der die das den dem des ein einer einen eine im in an auf von bei nach zum zur und oder wie welche welcher welchen was ist sind hat war es wird ist warum wo zu wir wie wird prüfen prüfen sie ich sich mit was wenn how which does from what and with this that the is a to of can why are after for should".split()
)


def tokens(q: str) -> list[str]:
    return [
        t for t in dict.fromkeys(re.findall(r"[^\W_]+", q.lower())) if t not in STOP and len(t) > 1
    ][:36]


def reciprocal(i: int | None) -> float:
    return 0 if not i else 1 / (24 + i)


def evaluate(inputs) -> Search:
    query, rows, labels = inputs
    codes = identifiers(query)
    if not rows:
        return Search(ranked=[], case=None, reason="no_evidence")
    terms = set(tokens(query))
    groups = defaultdict(list)
    pinned = set()
    candidates = []
    for d, sim, vr, kr in rows:
        meta = {d.case, d.run, d.title, d.key.split(":")[-1]}
        if codes & meta:
            pinned.add(d.case)
        overlap = len(terms.intersection(tokens(f"{d.title} {d.text}"))) / max(1, len(terms))
        rrf = reciprocal(vr) + reciprocal(kr)
        individual = 0.69 * sim + 3.1 * rrf + 0.17 * overlap
        groups[d.case].append(individual)
        candidates.append(
            Match(
                source=d,
                cosine=round(sim, 5),
                vector_rank=vr,
                keyword_rank=kr,
                rrf=round(rrf, 7),
                score=individual,
            )
        )
    if codes:
        known = {s for d, *_ in rows for s in (d.case, d.run, d.title, d.key.split(":")[-1])}
        if codes - known:
            return Search(ranked=[], case=None, reason="unknown_id")
    strength = {}
    for code, values in groups.items():
        best = sorted(values, reverse=True)[:3]
        specific = set(tokens(labels.get(code, "")))
        match = len(terms & specific) / max(1, len(terms))
        strength[code] = (
            0.42 * match + 0.7 * best[0] + 0.3 * sum(best) / len(best) + (1 if code in pinned else 0)
        )
    ranked = sorted(
        (
            m.model_copy(update={"score": round(0.43 * m.score + 0.57 * strength[m.source.case], 6)})
            for m in candidates
        ),
        key=lambda m: (-m.score, m.source.key),
    )
    top = ranked[0]
    runner = next((m for m in ranked if m.source.case != top.source.case), None)
    reason = "matched"
    if len(pinned) > 1:
        reason = "ambiguous"
    elif not pinned:
        if len(terms) < 2 or terms.issubset(
            {"kamera", "fehler", "problem", "aus", "fällt", "station", "defekt", "test", "hilfe"}
        ):
            reason = "ambiguous"
        elif top.cosine < 0.37 or (top.cosine < 0.5 and top.keyword_rank is None):
            reason = "no_evidence"
        elif runner and top.score - runner.score < 0.028:
            reason = "ambiguous"
    return Search(ranked=ranked, case=top.source.case if reason == "matched" else None, reason=reason)


def pipeline(store: Store, principal: Principal):
    def retrieve(cleaned: str):
        return (
            cleaned,
            store.candidates(principal, cleaned, " | ".join(tokens(cleaned))),
            VOCAB if principal.tenant == "training" else {},
        )

    return (
        RunnableLambda(safe, name="redact")
        | RunnableLambda(retrieve, name="pgvector_and_fts")
        | RunnableLambda(evaluate, name="rank_and_gate")
    )


def search(store: Store, who: Principal, question: str) -> Search:
    # Keep tracing with arbitrary inputs out of the retrieval chain.
    with tracing_context(enabled=False):
        return pipeline(store, who).invoke(safe(question))
