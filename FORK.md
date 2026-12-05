# This fork

Changes on top of [ethanplusai/sellbird](https://github.com/ethanplusai/sellbird) (AGPL-3.0, like the original):

- `brain.provider: ollama` (`sellbird/ollama.py`): Ollama Cloud pay as you go, a local Ollama, or another OpenAI-compatible endpoint. Text-only calls, no tools. `brain.max_daily_usd` stops calls once the Ollama account has spent that much in about 24 hours (cloud only; the account's other programs count too).
- `python -m sellbird.mcp_http`: the MCP server over HTTP with the agent token as bearer, for an agent in another container. No browser-pane tools; `SELLBIRD_NO_PANES=1` also refuses pane sign-in links.
- `umbrel/`: the umbrelOS app, copied to [tombino104-store](https://github.com/tombino104/tombino104-store).
- `web/auth.js` sends same-origin cookies, so API calls get past Umbrel's login in front of the app; the forwarder strips them before Sellbird.
- `.github/workflows/fork-image.yml`: merges upstream's newest release, tests, builds `ghcr.io/tombino104/sellbird-ollama`, starts it, then publishes. A merge conflict or failing check stops it.

Environment: `OLLAMA_API_KEY`.

## Hermes Agent

In Hermes' `config.yaml`:

```yaml
mcp_servers:
  sellbird:
    url: "http://tombino104-sellbird_sellbird_1:8765/mcp"
    headers:
      Authorization: "Bearer <content of data/state/data/agent-token>"
```
