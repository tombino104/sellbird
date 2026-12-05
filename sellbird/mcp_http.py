"""Sellbird's MCP server over HTTP, for an agent in another container (such
as Hermes Agent on a home server). Added by this fork.

    python -m sellbird.mcp_http --host 0.0.0.0 --port 8765

It runs next to the dashboard (same machine or network namespace) and talks
to it with the agent's token, like the stdio server. Every HTTP request must
carry that token as ``Authorization: Bearer <token>`` (the file
``data/agent-token``). The agent gets the agent's rights and no more: the
dashboard enforces them (sellbird/agent_policy.py), and switching agent
access off in the dashboard cuts this off too.

The browser-pane tools (dashboard_open, the chat cards) are left out: a pane
sign-in would give a remote agent the user's own rights.
"""

from __future__ import annotations

import argparse
import logging
import sys

from sellbird.dashboard_auth import bearer_ok, load_or_create_token
from sellbird.mcp_server import AGENT_TOKEN_NAME, INSTRUCTIONS, build_server, default_client
from sellbird.paths import PROJECT_ROOT

REMOTE_NOTE = """
This connection is remote: dashboard_open and the show_* cards are not available.
When something needs the user, tell them to open Sellbird themselves.
"""


class BearerOnly:
    """ASGI middleware: no request reaches the MCP server without the agent
    token. The token is read per request, so a new one applies at once."""

    def __init__(self, app, token):
        self.app = app
        self.token = token  # () -> str

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return  # nothing else is served
        headers = [v.decode("latin-1") for k, v in scope.get("headers", [])
                   if k == b"authorization"]
        try:
            allowed = bearer_ok(headers, self.token())
        except Exception:
            allowed = False  # can't read the token: closed
        if not allowed:
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"text/plain"),
                                    (b"www-authenticate", b"Bearer")]})
            await send({"type": "http.response.body", "body": b"Unauthorized"})
            return
        return await self.app(scope, receive, send)


def build_app(token_path=None, client_factory=default_client, host: str = "0.0.0.0"):
    path = token_path or PROJECT_ROOT / "data" / AGENT_TOKEN_NAME
    server = build_server(client_factory, instructions=INSTRUCTIONS + REMOTE_NOTE,
                          panes=False)
    # host is passed on so the SDK doesn't limit the Host header to loopback
    # names; the bearer token is what protects this port.
    app = server.streamable_http_app(host=host, stateless_http=True, json_response=True)
    return BearerOnly(app, lambda: load_or_create_token(path))


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m sellbird.mcp_http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, force=True)

    import uvicorn

    path = PROJECT_ROOT / "data" / AGENT_TOKEN_NAME
    load_or_create_token(path)
    print(f"Sellbird MCP on http://{args.host}:{args.port}/mcp  (token file: {path})",
          flush=True)
    uvicorn.run(build_app(path, host=args.host), host=args.host, port=args.port,
                log_level="warning")


if __name__ == "__main__":
    main()
