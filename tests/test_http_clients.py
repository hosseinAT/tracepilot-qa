import json

import httpx
import pytest
from openai import OpenAI

from tracepilot.connectors import fetch
from tracepilot.llm import connect, invoke


def test_jira_contract():
    def handler(req):
        assert req.method == "GET" and req.url.path == "/rest/api/3/issue/QA-7"
        return httpx.Response(
            200, json={"fields": {"summary": "Info robot@example.invalid", "status": {"name": "Offen"}}}
        )

    with httpx.Client(
        base_url="https://service.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        src = fetch(client, "ticket", "QA-7", "CAM-104")
    assert src.access == "ops" and src.text == "Info [MAIL] · Offen"


def test_confluence_contract():
    def handler(req):
        assert req.url.path == "/wiki/api/v2/pages/42" and req.url.params["body-format"] == "storage"
        return httpx.Response(
            200,
            json={
                "title": "Test",
                "body": {"storage": {"value": "<p>Text</p><script>hidden</script>"}},
            },
        )

    with httpx.Client(
        base_url="https://service.invalid", transport=httpx.MockTransport(handler)
    ) as client:
        src = fetch(client, "page", "42", "CAM-104")
    assert src.text == "Text" and src.access == "ops"


@pytest.mark.parametrize("item", ["../", "https://example.invalid", "abc", "?expand=all"])
def test_only_typed_paths(item):
    with pytest.raises(ValueError):
        fetch(None, "page", item, "CAM-104")


@pytest.mark.parametrize("provider", ["azure", "openai"])
def test_disabled_cloud(monkeypatch, provider):
    monkeypatch.delenv("TRACE_ALLOW_EGRESS", raising=False)
    with pytest.raises(RuntimeError):
        connect(provider)


def fake_client(calls, tool="read_case", case="CAM-104", content='{"primary":"guide"}'):
    def handle(req):
        msg = json.loads(req.content)
        assert req.url.path == "/v1/chat/completions"
        calls.append(msg)
        if len(calls) == 1:
            assert msg["tool_choice"] == "required" and msg["tools"][0]["function"]["strict"]
            choice = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "type": "function",
                        "id": "call_1",
                        "function": {"name": tool, "arguments": json.dumps({"incident": case})},
                    }
                ],
            }
        else:
            assert msg["response_format"]["json_schema"]["strict"]
            choice = {"role": "assistant", "content": content}
        return httpx.Response(
            200,
            json={
                "id": "job",
                "model": "offline",
                "created": 1,
                "object": "chat.completion",
                "choices": [{"index": 0, "message": choice, "finish_reason": "stop"}],
            },
        )

    return OpenAI(
        api_key="unused",
        base_url="https://api.example.invalid/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handle)),
    )


@pytest.mark.prompts
def test_tool_contract_and_minimized_context(artifacts):
    calls = []
    with fake_client(calls) as client:
        decision, _, _, _ = invoke(
            client, "offline", "Was prüfen? robot@example.invalid", "CAM-104", lambda: artifacts
        )
    assert decision == "guide" and len(calls) == 2
    assert "robot@example.invalid" not in str(calls) and "[MAIL]" in str(calls)
    assert "QA-420" not in str(calls) and "PLC-307" not in str(calls)
    assert "Frame" in calls[1]["messages"][-1]["content"]


@pytest.mark.prompts
@pytest.mark.parametrize("wrong", [{"case": "CAM-115"}, {"tool": "not_available"}])
def test_capability_is_bound(wrong):
    calls = []
    with fake_client(calls, **wrong) as client, pytest.raises(ValueError):
        invoke(client, "offline", "Was prüfen?", "CAM-104", lambda: pytest.fail("Unexpected expansion"))


@pytest.mark.prompts
@pytest.mark.parametrize(
    "content", ['{"primary":"other"}', '{"primary":"log","extra":"unverified"}', "unstructured"]
)
def test_untrusted_completion_rejected(artifacts, content):
    with fake_client([], content=content) as client, pytest.raises(ValueError):
        invoke(client, "offline", "Was prüfen?", "CAM-104", lambda: artifacts)
