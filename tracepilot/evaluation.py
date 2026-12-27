"""Retrieval ablation, withheld phrasings and end-to-end trials with distinct workloads."""

import asyncio
import json
import math
import statistics
import time
from pathlib import Path

from .agents import investigate
from .domain import DEMO, Question
from .search import search
from .store import Store

BASE = Path("benchmarks")
METHODS = ["fts", "vector", "rrf", "rerank"]


def cases():
    return json.loads((BASE / "questions.json").read_text("utf-8"))


def score(items, case):
    gold = {f"{kind}:{case}" for kind in ("log", "test", "guide")}
    ranks = [i for i, x in enumerate(items, 1) if x.source.key in gold]
    return (len([i for i in ranks if i <= 5]) / len(gold), 1 / ranks[0] if ranks else 0)


def stats(values):
    if not values:
        return {}
    return {
        "count": len(values),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 2),
    }


def measure(store: Store, questions):
    scores = {name: [] for name in METHODS}
    details = []
    times = []
    for expected, q in questions:
        start = time.perf_counter()
        result = search(store, DEMO, q)
        times.append((time.perf_counter() - start) * 1000)
        rows = result.ranked
        lists = {
            "fts": sorted([m for m in rows if m.keyword_rank], key=lambda m: m.keyword_rank),
            "vector": sorted([m for m in rows if m.vector_rank], key=lambda m: m.vector_rank),
            "rrf": sorted(rows, key=lambda m: (-m.rrf, m.source.key)),
            "rerank": rows,
        }
        if expected:
            for name in METHODS:
                scores[name].append(score(lists[name], expected))
        details.append(
            {
                "question": q,
                "expected": expected,
                "predicted": result.case,
                "reason": result.reason,
                "top5": [m.source.key for m in rows[:5]],
            }
        )
    return {
        "metrics": {
            k: {
                "recall_at_5": round(statistics.mean(s[0] for s in v), 4),
                "mrr": round(statistics.mean(s[1] for s in v), 4),
            }
            for k, v in scores.items()
        },
        "retrieval": stats(times),
        "positive": sum(bool(d["expected"]) for d in details),
        "correct": sum(bool(d["expected"]) and d["expected"] == d["predicted"] for d in details),
        "abstain_positive": sum(bool(d["expected"]) and not d["predicted"] for d in details),
        "out_of_scope": sum(not d["expected"] for d in details),
        "false_match": sum(not d["expected"] and bool(d["predicted"]) for d in details),
        "details": details,
    }


def benchmark(store: Store):
    search(store, DEMO, "Kamera und Belichtung")
    groups = {
        "development": [(c["case"], c[key]) for c in cases() for key in ("de", "en", "identifier")],
        "challenge": json.loads((BASE / "challenge.json").read_text("utf-8")),
    }
    return {name: measure(store, questions) for name, questions in groups.items()}


async def load_trial(store: Store, clients=12, rounds=40):
    """Closed-loop synthetic load in the Python process. No hosted model requests."""
    prompts = cases()

    async def client(number):
        series = []
        for i in range(rounds):
            row = prompts[(number + i * 5) % len(prompts)]
            q = Question(question=row[("identifier", "en", "de")[i % 3]])
            start = time.perf_counter()
            result = await investigate(store, DEMO, q, provider="extractive")
            series.append(
                ((time.perf_counter() - start) * 1000, result.case == row["case"], result.state)
            )
        return series

    start = time.perf_counter()
    batches = await asyncio.gather(*(client(i) for i in range(clients)))
    rows = [row for batch in batches for row in batch]
    return {
        "concurrent_coroutines": clients,
        "duration_s": round(time.perf_counter() - start, 2),
        "mode": "extractive-in-process",
        "correct": sum(match for _, match, _ in rows),
        "abstained": sum(state != "grounded" for _, _, state in rows),
        "latency": stats([ms for ms, _, _ in rows]),
    }


TRIALS = [
    ("CAM-104", "Was soll ich bei CAM-104 prüfen?", "guide"),
    ("PLC-307", "Welche Prüfung schlägt bei PLC-307 fehl?", "test"),
    ("NET-421", "Was meldet das Log bei NET-421?", "log"),
    ("CAL-216", "Which diameter does CAL-216 expect?", "test"),
    ("OCR-627", "Wie gehe ich bei OCR-627 zur Prüfung vor?", "guide"),
    ("CI-836", "Was ist bei CI-836 passiert?", "log"),
]


async def llm_trial(store: Store):
    rows = []
    for code, q, kind in TRIALS:
        result = await investigate(store, DEMO, Question(question=q), provider="local")
        if result.engine != "local":
            raise RuntimeError("Local LLM not available or contract rejected")
        first = result.citations[0].kind if result.citations else None
        rows.append(
            {
                "question": q,
                "case_matches": result.case == code,
                "preferred": kind,
                "chosen": first,
                "duration_ms": result.latency_ms,
                "prompt_tokens": result.input_tokens,
                "completion_tokens": result.output_tokens,
            }
        )
    return {
        "model": "Qwen3-0.6B-Q8_0",
        "first_choice_correct": sum(row["chosen"] == row["preferred"] for row in rows),
        "latency": stats([r["duration_ms"] for r in rows]),
        "results": rows,
    }
