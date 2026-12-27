"""Identifiers, trust boundaries and wire formats used by every transport."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CASE = r"[A-Z]{2,6}-[0-9]{3,5}"
Scope = Literal["qa", "ops"]
Kind = Literal["log", "test", "guide", "ticket", "page"]


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Principal(Frozen):
    tenant: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    role: Scope
    actor: str = Field(pattern=r"^[a-z0-9]{4,64}$")

    @property
    def grants(self) -> list[str]:
        return ["qa", "ops"] if self.role == "ops" else ["qa"]


DEMO = Principal(tenant="training", role="qa", actor="localdemo")


class Question(Frozen):
    question: str = Field(min_length=3, max_length=550)

    @field_validator("question")
    @classmethod
    def check(cls, value: str) -> str:
        if len(value.strip()) < 3 or "\x00" in value:
            raise ValueError("Invalid input")
        return value.strip()


class Source(Frozen):
    key: str = Field(pattern=r"^[a-z]+:[A-Z0-9-]{2,42}$")
    case: str = Field(pattern="^" + CASE + "$")
    kind: Kind
    title: str = Field(min_length=1, max_length=130)
    text: str = Field(min_length=1, max_length=1400)
    locator: str = Field(max_length=90, pattern=r"^[A-Za-z0-9./#:_-]+$")
    access: Scope = "qa"
    run: str | None = Field(default=None, pattern=r"^RUN-[0-9]{3,8}$")


class Match(Frozen):
    source: Source
    cosine: float
    vector_rank: int
    keyword_rank: int | None
    rrf: float
    score: float


class Search(Frozen):
    ranked: list[Match]
    case: str | None
    reason: str


class Answer(Frozen):
    state: Literal["grounded", "insufficient", "ambiguous"]
    case: str | None
    headline: str
    citations: list[Source]
    hits: list[Match]
    actions: list[str]
    engine: str
    latency_ms: float = 0
    trace_id: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


def identifiers(text: str) -> set[str]:
    return set(re.findall(r"(?<!\w)(?:[A-Z]{2,8}-\d{2,8})(?!\w)", text.upper()))
