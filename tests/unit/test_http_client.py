"""ClaudeCodeExecutor sends through a caller's httpx client and base_url."""
from __future__ import annotations

import json

import httpx

from axor_claude.executor import ClaudeCodeExecutor

_EVENTS = [
    {"type": "message_start", "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 7, "output_tokens": 0}}},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "hello from compat"}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
     "usage": {"output_tokens": 3}},
    {"type": "message_stop"},
]


def _client(seen: list[httpx.Request]) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in _EVENTS)
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=sse.encode())

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_run_goes_through_the_injected_client_and_base_url():
    from axor_core import CapabilityExecutor, GovernedSession

    seen: list[httpx.Request] = []
    http_client = _client(seen)
    executor = ClaudeCodeExecutor(
        api_key="sk-test", model="m",
        base_url="http://compat.test/anthropic", http_client=http_client,
    )
    session = GovernedSession(executor=executor, capability_executor=CapabilityExecutor())

    result = await session.run("say hello")

    assert "hello from compat" in result.output
    assert len(seen) == 1
    assert str(seen[0].url) == "http://compat.test/anthropic/v1/messages"
    assert seen[0].headers["x-api-key"] == "sk-test"
    assert json.loads(seen[0].content)["model"] == "m"
    await http_client.aclose()


def test_executor_uses_the_given_client_object():
    http_client = httpx.AsyncClient()
    executor = ClaudeCodeExecutor(api_key="sk-test", http_client=http_client)
    assert executor._client._client is http_client


def test_default_client_unchanged_without_arguments(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    executor = ClaudeCodeExecutor(api_key="sk-test")
    assert str(executor._client.base_url).startswith("https://api.anthropic.com")
