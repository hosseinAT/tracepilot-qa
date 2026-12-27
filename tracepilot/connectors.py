"""Operator-only sync commands for specific, approved Jira issues and Confluence pages."""

import os
import re
from html.parser import HTMLParser

import httpx

from .domain import CASE, Source
from .privacy import safe


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def fetch(client: httpx.Client, kind: str, remote_id: str, case: str) -> Source:
    if not re.fullmatch(CASE, case):
        raise ValueError("Invalid incident")
    if kind == "ticket" and re.fullmatch(r"[A-Z]{2,8}-\d{1,8}", remote_id):
        response = client.get(f"/rest/api/3/issue/{remote_id}", params={"fields": "summary,status"})
        response.raise_for_status()
        data = response.json()["fields"]
        title = remote_id
        body = data["summary"] + " · " + data["status"]["name"]
        locator = "jira/" + remote_id
    elif kind == "page" and re.fullmatch(r"\d{1,16}", remote_id):
        response = client.get(f"/wiki/api/v2/pages/{remote_id}", params={"body-format": "storage"})
        response.raise_for_status()
        data = response.json()
        parser = TextOnly()
        parser.feed(data["body"]["storage"]["value"])
        title = data["title"]
        body = " ".join(" ".join(parser.parts).split())
        locator = "confluence/" + remote_id
    else:
        raise ValueError("Invalid item")
    return Source(
        key=f"{kind}:{remote_id}",
        kind=kind,
        case=case,
        title=safe(title)[:130],
        text=safe(body)[:1400],
        locator=locator,
        access="ops",
    )


def import_one(kind: str, remote_id: str, case: str) -> Source:
    site = os.environ["ATLASSIAN_SITE"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}\.atlassian\.net", site):
        raise ValueError("Use a site hostname")
    with httpx.Client(
        base_url="https://" + site,
        timeout=8,
        follow_redirects=False,
        trust_env=False,
        auth=(os.environ["ATLASSIAN_USER"], os.environ["ATLASSIAN_TOKEN"]),
    ) as client:
        return fetch(client, kind, remote_id, case)
