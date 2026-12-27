"""Short-lived AutoGen team. Only the evidence analyst may request model inference."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from autogen_agentchat.agents import BaseChatAgent
from autogen_agentchat.base import Response
from autogen_agentchat.messages import TextMessage
from autogen_agentchat.teams import RoundRobinGroupChat
from openai import OpenAIError

from .domain import Answer, Principal, Question, Search, Source
from .llm import connect, invoke
from .privacy import safe
from .search import search
from .store import Store
from .telemetry import stage, trace_id


@dataclass
class Session:
    db: Store
    user: Principal
    question: str
    provider: str
    results: Search | None = None
    evidence: list[Source] = field(default_factory=list)
    focus: str = "log"
    mode: str = "extractive"
    answer: Answer | None = None
    tokens: tuple[int, int] = (0, 0)
    actions: list[str] = field(default_factory=list)

    def retrieve(self):
        self.results = search(self.db, self.user, self.question)
        self.actions.append("Zugriffsrechte, Volltext und Vektorsuche geprüft")
        return self.results.case or self.results.reason

    def analyse(self):
        if not self.results or not self.results.case:
            return "abstain"
        code = self.results.case

        def read():
            return self.db.timeline(self.user, code)

        q = self.question.lower()
        if re.search(r"prüfen|abgleich|vorgehen|what to do|check|investigate|schritt|beheben", q):
            self.focus = "guide"
        elif re.search(r"limit|toleranz|test|frist|wie (hoch|lange)|grenz|welche prüfung|expected", q):
            self.focus = "test"
        if self.provider != "extractive":
            try:
                with connect(self.provider) as client:
                    focus, rows, p, c = invoke(
                        client, os.environ["TRACE_MODEL"], self.question, code, read
                    )
                self.evidence = rows
                self.focus = focus
                self.tokens = (p, c)
                self.mode = self.provider
                self.actions.append("Modell hat read_case und die Quellenauswahl ausgeführt")
            except (OpenAIError, ValueError, TypeError, IndexError):
                self.mode = "fallback"
                self.actions.append("Modellantwort verworfen, lokale Quellenansicht aktiv")
        if self.mode in ("extractive", "fallback"):
            self.evidence = read()
            self.actions.append("Testlauf und Ereignis über Fallkennung verknüpft")
        return self.focus

    def review(self):
        result = self.results
        if result is None:
            raise RuntimeError("Missing retrieval")
        # A concurrent re-index must not swap the matched row between search and expansion.
        visible = [d for d in self.evidence if d.case == result.case and d.access in self.user.grants]
        present = {d.kind: d for d in visible}
        stable = bool(result.case and result.ranked and result.ranked[0].source in visible)
        aligned = (
            "log" in present
            and "test" in present
            and "guide" in present
            and present["log"].run is not None
            and present["log"].run == present["test"].run
        )
        status = "ambiguous" if result.reason == "ambiguous" else "insufficient"
        title = (
            "Bitte Fehlercode oder Testlauf ergänzen."
            if status == "ambiguous"
            else "Dazu fehlen belastbare Belege."
        )
        evidence = []
        if stable and aligned and self.focus in present:
            order = [self.focus, "log", "test", "guide", "ticket", "page"]
            evidence = sorted(visible, key=lambda d: order.index(d.kind))
            title = present["guide"].title
            status = "grounded"
            self.actions.append("Laufkennung und Originalstellen bestätigt")
        else:
            self.actions.append("Keine eindeutige oder vollständige Quellenkette")
        self.answer = Answer(
            state=status,
            case=result.case if evidence else None,
            headline=title,
            citations=evidence,
            hits=result.ranked[:5],
            actions=self.actions,
            engine=self.mode,
            input_tokens=self.tokens[0],
            output_tokens=self.tokens[1],
        )
        return status


class Specialist(BaseChatAgent):
    def __init__(self, name: str, predecessor: str, task: Callable[[], str]):
        super().__init__(name=name, description=task.__name__)
        self.predecessor = predecessor
        self.task = task

    @property
    def produced_message_types(self):
        return (TextMessage,)

    async def on_messages(self, messages, cancellation_token):
        if not messages or messages[-1].source != self.predecessor:
            raise RuntimeError("Unexpected handoff")
        if cancellation_token.is_cancelled():
            raise asyncio.CancelledError
        with stage("agent." + self.name):
            result = await asyncio.to_thread(self.task)
        return Response(chat_message=TextMessage(content=result, source=self.name))

    async def on_reset(self, cancellation_token):
        pass  # A new team and session are allocated for every request.


async def investigate(db: Store, who: Principal, q: Question, provider: str | None = None) -> Answer:
    start = time.perf_counter()
    with stage("investigate") as span:
        tag = trace_id(span)
        state = "error"
        keys = []
        try:
            session = Session(
                db, who, safe(q.question), provider or os.getenv("TRACE_PROVIDER", "extractive")
            )
            team = RoundRobinGroupChat(
                [
                    Specialist("retriever", "user", session.retrieve),
                    Specialist("analyst", "retriever", session.analyse),
                    Specialist("reviewer", "analyst", session.review),
                ],
                max_turns=3,
            )
            await team.run(task="investigate")
            answer = session.answer
            if answer is None:
                raise RuntimeError("Missing review")
            keys = [d.key for d in answer.citations]
            state = answer.state
            span.set_attribute("qa.decision", state)
            span.set_attribute("qa.source_count", len(keys))
        finally:
            ms = (time.perf_counter() - start) * 1000
            await asyncio.to_thread(db.audit, who, state, tag, ms, keys)
        return answer.model_copy(update={"trace_id": tag, "latency_ms": round(ms, 2)})
