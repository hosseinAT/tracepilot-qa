"""Map individual log events, failed assertions and runbook sections to cited chunks."""

import json
import re
from pathlib import Path

from defusedxml.ElementTree import fromstring

from .domain import CASE, Source
from .privacy import safe


def load_sources(root: Path) -> list[Source]:
    result = []

    def read(name):
        p = root / name
        if p.stat().st_size > 4_000_000:
            raise ValueError("File size limit")
        return p.read_text("utf-8")

    for line, row in enumerate(read("station.jsonl").splitlines(), 1):
        item = json.loads(row)
        if item["level"] not in {"WARN", "ERROR"}:
            continue
        code = item["code"]
        result.append(
            Source(
                key=f"log:{code}",
                case=code,
                kind="log",
                title=safe(item["component"]),
                text=safe(f"{item['time']} · {item['level']} · {item['message']}"),
                run=item["run"],
                locator=f"station.jsonl#L{line}",
            )
        )
    for n, test in enumerate(fromstring(read("acceptance.xml")).iter("testcase"), 1):
        failure = test.find("failure")
        if failure is None:
            failure = test.find("error")
        if failure is None:
            continue
        code = test.attrib["classname"]
        result.append(
            Source(
                key=f"test:{code}",
                case=code,
                kind="test",
                title=safe(test.attrib["name"]),
                text=safe(failure.text or failure.get("message", "")),
                run=test.attrib["run"],
                locator=f"acceptance.xml#test-{n}",
            )
        )
    for section in re.split(r"(?m)^## ", read("runbooks.md"))[1:]:
        header, body = section.split("\n", 1)
        code, title = header.split(" | ", 1)
        result.append(
            Source(
                key=f"guide:{code}",
                case=code,
                kind="guide",
                title=safe(title),
                text=safe(body),
                locator=f"runbooks.md#{code}",
            )
        )
    for item in json.loads(read("issues.json")):
        code = item["case"]
        if not re.fullmatch(CASE, item["key"]):
            raise ValueError("Invalid issue")
        result.append(
            Source(
                key="ticket:" + item["key"],
                case=code,
                kind="ticket",
                title=item["key"],
                text=safe(item["summary"]),
                locator="issues.json#" + item["key"],
                access="ops",
            )
        )
    if not result or len({d.key for d in result}) != len(result):
        raise ValueError("Expected distinct sources")
    logs = {d.case: d.run for d in result if d.kind == "log"}
    if any(d.kind == "test" and d.run != logs.get(d.case) for d in result):
        raise ValueError("Mismatched test and log run")
    return result
