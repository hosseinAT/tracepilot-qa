"""Package results from real queries in a self-contained, read-only browser demo."""

import json
from pathlib import Path

from .agents import investigate
from .api import UI
from .domain import DEMO, Question
from .store import Store


def summary():
    reports = Path("benchmarks")

    def load(name):
        return json.loads((reports / f"{name}.json").read_text("utf-8"))

    results = load("results")
    for group in results.values():
        group["misses"] = [
            item for item in group.pop("details") if item["expected"] != item["predicted"]
        ]
    return {
        **results,
        "load": load("load"),
        "llm": load("local-model"),
        "questions": json.loads((UI / "questions.json").read_text("utf-8")),
    }


async def build(db: Store):
    data = summary()
    results = []
    for _, q in data["questions"]:
        answer = await investigate(db, DEMO, Question(question=q), provider="extractive")
        if any(s.access != "qa" for s in answer.citations) or any(
            m.source.access != "qa" for m in answer.hits
        ):
            raise PermissionError("Restricted evidence")
        results.append(answer.model_dump())
    write_snapshot(data, results)


def write_snapshot(data, results):
    bundle = json.dumps({**data, "answers": results}, ensure_ascii=False).replace("<", r"\u003c")
    html = (
        (UI / "index.html")
        .read_text("utf-8")
        .replace(
            '<link rel="stylesheet" href="/assets/style.css">',
            "<style>" + (UI / "style.css").read_text("utf-8") + "</style>",
        )
        .replace(
            '<script src="/assets/app.js" defer></script>',
            "<script>window.SNAPSHOT="
            + bundle
            + ";</script>"
            + "<script>document.addEventListener('DOMContentLoaded',()=>{"
            + (UI / "app.js").read_text("utf-8")
            + "\n});</script>",
        )
    )
    if "/assets/" in html:
        raise RuntimeError("Unpacked external asset")
    target = Path("runtime/TracePilot-Demo.html")
    target.parent.mkdir(exist_ok=True)
    target.write_text(html, encoding="utf-8")
    print(target)
