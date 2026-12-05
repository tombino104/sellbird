"""This fork's Ollama brain and HTTP MCP server. Offline: httpx mocks only."""

import json

import httpx
import pytest

from sellbird.brain import Brain
from sellbird.config import BrainConfig
from sellbird.mcp_http import build_app
from sellbird.ollama import OllamaClient
from sellbird.state import StateManager


class Cloud:
    def __init__(self, spent=0.0, status=200, message=None, usage_status=200):
        self.spent, self.status, self.usage_status = spent, status, usage_status
        self.message = message or {"role": "assistant", "content": "hello"}
        self.seen = []

    def __call__(self, request):
        self.seen.append(request)
        path = request.url.path
        if path == "/api/usage":
            return httpx.Response(self.usage_status, json={"totals": {"usage_usd": self.spent}})
        if path == "/api/balance":
            return httpx.Response(self.status, json={})
        return httpx.Response(self.status, json={
            "model": "m", "choices": [{"message": self.message}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3}})

    def chats(self):
        return [r for r in self.seen if r.url.path.endswith("/chat/completions")]


async def make(tmp_path, cloud, **config):
    state = StateManager(str(tmp_path / "t.db"))
    await state.init_db()
    brain = Brain(state, BrainConfig(provider="ollama", model="m", **config))
    brain.ollama._transport = httpx.MockTransport(cloud)
    return brain, state


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")


@pytest.mark.asyncio
async def test_call_is_text_only_and_counted(tmp_path):
    cloud = Cloud()
    brain, state = await make(tmp_path, cloud)
    assert await brain.preflight() == ""
    assert await brain.think("hi", session_id="sellbird-writer-x") == "hello"
    [request] = cloud.chats()
    assert str(request.url) == "https://ollama.com/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key"
    assert set(json.loads(request.content)) == {"model", "stream", "messages"}
    assert await state.get_usage_today("ollama") == 1
    assert await state.get_usage_today("claude") == 0
    assert await brain.is_within_budget(10, max_percent=80)
    assert not await brain.is_within_budget(1, max_percent=80)


@pytest.mark.asyncio
async def test_spending_cap_stops_calls(tmp_path):
    cloud = Cloud(spent=2.5)
    brain, _ = await make(tmp_path, cloud, max_daily_usd=2.0)
    assert not await brain.is_within_budget(100)
    assert await brain.think("hi") == ""
    assert cloud.chats() == []
    assert "spending cap" in brain.paused_reason


@pytest.mark.asyncio
async def test_unreadable_spend_closes_a_capped_brain_only(tmp_path):
    cloud = Cloud(usage_status=500)
    brain, _ = await make(tmp_path, cloud)
    assert await brain.think("hi") == ""
    assert cloud.chats() == []
    open_brain, _ = await make(tmp_path, cloud, max_daily_usd=0)
    assert await open_brain.think("hi") == "hello"


@pytest.mark.asyncio
@pytest.mark.parametrize("status,words", [(401, "API key"), (402, "credit"), (404, "model")])
async def test_refusals_pause(tmp_path, status, words):
    cloud = Cloud(status=status)
    brain, _ = await make(tmp_path, cloud)
    assert await brain.think("hi") == ""
    assert words in brain.paused_reason
    assert len(cloud.chats()) == 1


@pytest.mark.asyncio
async def test_tool_request_is_never_an_answer(tmp_path, monkeypatch):
    monkeypatch.setattr("sellbird.brain.RETRY_BASE_DELAY", 0)
    cloud = Cloud(message={"content": "ok", "tool_calls": [{"id": "1"}]})
    brain, _ = await make(tmp_path, cloud)
    assert await brain.think("hi", max_retries=1) == ""


@pytest.mark.asyncio
async def test_missing_key_pauses_without_a_request(tmp_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_API_KEY")
    cloud = Cloud()
    brain, _ = await make(tmp_path, cloud)
    assert "OLLAMA_API_KEY" in await brain.preflight()
    assert cloud.seen == []


@pytest.mark.asyncio
async def test_local_ollama_needs_no_key_and_has_no_cap(tmp_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_API_KEY")
    cloud = Cloud()
    brain, _ = await make(tmp_path, cloud, base_url="http://ollama:11434/v1")
    assert await brain.think("hi") == "hello"
    assert [r.url.path for r in cloud.seen] == ["/v1/chat/completions"]
    assert "authorization" not in cloud.seen[0].headers


@pytest.mark.parametrize("bad", ["ftp://x", "https://u:p@ollama.com/v1", "ollama.com", "https://x/v1?a=1"])
def test_bad_addresses_are_refused(bad):
    with pytest.raises(ValueError):
        BrainConfig(provider="ollama", base_url=bad)


def test_the_cloud_is_only_ollama_over_https():
    assert OllamaClient().is_cloud
    assert not OllamaClient(base_url="https://ollama.com.evil.example/v1").is_cloud
    assert not OllamaClient(base_url="http://ollama.com/v1").is_cloud


@pytest.mark.asyncio
async def test_http_mcp_needs_the_agent_token(tmp_path):
    path = tmp_path / "agent-token"
    app = build_app(path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://sellbird:8765") as http:
        assert (await http.post("/mcp", json={})).status_code == 401
        wrong = {"Authorization": "Bearer nope"}
        assert (await http.post("/mcp", json={}, headers=wrong)).status_code == 401
