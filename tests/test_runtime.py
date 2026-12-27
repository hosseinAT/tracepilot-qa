import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tracepilot import agents, api, auth, telemetry
from tracepilot.agents import investigate
from tracepilot.domain import DEMO, Question
from tracepilot.llm import connect
from tracepilot.mcp_server import create_server
from tracepilot.offline import build

pytestmark = pytest.mark.integration


async def test_offline_bundle(db, monkeypatch, tmp_path):
    root = Path.cwd()
    (tmp_path / "benchmarks").symlink_to(root / "benchmarks", target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    await build(db)
    html = (tmp_path / "runtime/TracePilot-Demo.html").read_text()
    assert "window.SNAPSHOT=" in html and "ticket:QA-" not in html and 'src="/assets/' not in html


async def test_protocol(db):
    server = create_server(db)
    assert len(await server.list_tools()) == 3
    for tool, args in [
        ("search_evidence", {"question": "CAL-216"}),
        ("read_case", {"incident": "CAL-216"}),
        ("investigate_failure", {"question": "CAL-216"}),
    ]:
        response = await server.call_tool(tool, args)
        assert "CAL-216" in str(response) and "ticket:" not in str(response)


async def test_trace_fields(db):
    exporter = InMemorySpanExporter()
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON

    sdk = telemetry.TracerProvider(sampler=ALWAYS_ON)
    sdk.add_span_processor(SimpleSpanProcessor(exporter))
    from unittest.mock import patch

    with patch.object(telemetry, "tracer", return_value=sdk.get_tracer("test")):
        result = await investigate(db, DEMO, Question(question="ML-714 robot@example.invalid"))
    spans = exporter.get_finished_spans()
    assert len(spans) == 4
    assert {telemetry.trace_id(span) for span in spans} == {result.trace_id}
    assert "robot" not in repr([s.attributes for s in spans])
    sdk.shutdown()


async def test_enforced_oidc_api(db, monkeypatch):
    def grant(value):
        if value != "issued":
            raise PermissionError
        return DEMO.model_copy(update={"role": "ops"})

    def fake():
        return SimpleNamespace(authenticate=grant)

    monkeypatch.setattr(api, "verifier", fake)
    monkeypatch.setattr(auth, "verifier", fake)
    monkeypatch.setenv("TRACE_AUTH", "oidc")
    service = api.create_app(db)
    async with (
        service.router.lifespan_context(service),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=service), base_url="https://test.invalid"
        ) as client,
    ):
        for headers in [{}, {"Authorization": "Bearer wrong"}]:
            assert (
                await client.post("/v1/investigate", json={"question": "CAM-104"}, headers=headers)
            ).status_code == 401
        result = await client.post(
            "/v1/investigate", json={"question": "CAM-104"}, headers={"Authorization": "Bearer issued"}
        )
        assert any(d["kind"] == "ticket" for d in result.json()["citations"])
        assert (await client.get("/docs")).status_code == 404


@pytest.mark.prompts
@pytest.mark.parametrize(
    "reply,engine", [("guide", "local"), ("fail", "fallback"), ("insufficient", "local")]
)
async def test_model_review(db, reply, engine, monkeypatch):
    from contextlib import nullcontext

    def model(_client, _model, _q, _code, read):
        if reply == "fail":
            raise ValueError("Invalid answer")
        return reply, read(), 20, 6

    monkeypatch.setattr(agents, "connect", lambda _: nullcontext())
    monkeypatch.setattr(agents, "invoke", model)
    monkeypatch.setenv("TRACE_MODEL", "offline")
    answer = await investigate(db, DEMO, Question(question="Was soll ich bei CAM-104 prüfen?"), "local")
    assert answer.engine == engine
    if reply == "insufficient":
        assert answer.state == "insufficient" and not answer.citations
    else:
        assert answer.citations[0].kind == "guide"


def test_local_model_is_loopback():
    with connect("local") as client:
        assert str(client.base_url) == "http://127.0.0.1:18777/v1/"


def test_bound_cloud_endpoints(monkeypatch):
    import azure.identity

    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", lambda **kw: object())
    monkeypatch.setattr(azure.identity, "get_bearer_token_provider", lambda *a: lambda: "unused")
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TRACE_ALLOW_EGRESS", "yes")
    monkeypatch.setenv("TRACE_AZURE_RESOURCE", "synthetic")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    with connect("azure") as client:
        assert client.base_url.host == "synthetic.openai.azure.com"
    with connect("openai") as client:
        assert client.base_url.host == "api.openai.com"
    monkeypatch.setenv("TRACE_AZURE_RESOURCE", "https://example.invalid/")
    with pytest.raises(ValueError):
        connect("azure")


def test_config_contract():
    import yaml

    for path in ["compose.yaml", ".gitlab-ci.yml", ".github/workflows/tracepilot.yml"]:
        assert yaml.safe_load(Path(path).read_text())
    assert (
        json.loads(Path("docs/openapi.json").read_text())["components"]["securitySchemes"][
            "HTTPBearer"
        ]["scheme"]
        == "bearer"
    )
