"""Fork: the commands that connect Hermes Agent."""

from fastapi.testclient import TestClient

import sellbird.dashboard as dash
from sellbird import agent_policy

URL = "http://tombino104-sellbird_sellbird_1:8765/mcp"


def _client():
    return TestClient(dash.app, base_url="http://127.0.0.1:5555")


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_only_you_get_the_commands_with_the_agent_token(monkeypatch):
    monkeypatch.setenv(dash.MCP_URL_ENV, URL)
    with _client() as client:
        mine = client.get("/api/agents/hermes", headers=_bearer(dash.token_store.get()))
        agent = client.get("/api/agents/hermes", headers=_bearer(dash.agent_token_store.get()))
        nobody = client.get("/api/agents/hermes")
    token = dash.agent_token_store.get()
    assert mine.status_code == 200
    assert URL in mine.json()["commands"] and f"Bearer {token}" in mine.json()["commands"]
    assert agent.status_code == 403 and token not in agent.text
    assert nobody.status_code == 401
    assert ("GET", r"/api/agents/hermes") not in agent_policy.AGENT_ROUTES


def test_an_address_that_could_run_a_command_is_refused(monkeypatch):
    monkeypatch.setenv(dash.MCP_URL_ENV, 'http://x"; rm -rf /; "')
    with _client() as client:
        r = client.get("/api/agents/hermes", headers=_bearer(dash.token_store.get()))
    assert r.status_code == 404
