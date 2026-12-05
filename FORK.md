# This fork

Changes on top of [ethanplusai/sellbird](https://github.com/ethanplusai/sellbird) (AGPL-3.0, like the original).

**Using it on umbrelOS: read the guide, in Italian, [umbrel/GUIDA.md](umbrel/GUIDA.md).**

## What is different

| Change | Where | Why |
| --- | --- | --- |
| `brain.provider: ollama`: Ollama Cloud pay as you go, a local Ollama, or another OpenAI-compatible endpoint. Text-only calls, no tools. | `sellbird/ollama.py`, `brain.py`, `config.py`, `state.py` | Upstream thinks only with a Claude or Codex subscription. |
| `brain.max_daily_usd` stops calls once the Ollama account has spent that much in about 24 hours (cloud only; the account's other programs count too). If the spend can't be read, no call is made. | `sellbird/brain.py` | A spending cap for pay as you go. |
| MCP server over HTTP, with the agent token as bearer. No browser-pane tools. | `sellbird/mcp_http.py`, `mcp_server.py` | An agent in another container (Hermes) can connect. |
| `SELLBIRD_NO_PANES=1` refuses browser-pane sign-in links. | `sellbird/dashboard.py` | Those links carry the user's own rights. |
| API calls send same-origin cookies. | `sellbird/web/auth.js` | Umbrel's login sits in front; without its cookie the dashboard showed "Offline". The forwarder strips cookies before Sellbird. |
| The browser remembers the dashboard token (`localStorage`). Pane sessions stay per tab. | `sellbird/web/auth.js` | No pasting at every visit. Anyone using that browser profile, past the Umbrel login, can use the dashboard. |
| Database creation is safe with many callers at once, and a database left half upgraded recovers. | `sellbird/state.py` | On first start the dashboard's parallel requests left it stuck (`duplicate column name: email_status`, HTTP 500). |
| With `SELLBIRD_MCP_URL` set, **Your agent** shows the commands that connect Hermes Agent, instead of the Claude Connect buttons and the browser pane. | `sellbird/dashboard.py` (`/api/agents/hermes`, only your own sign-in), `web/app.js` | Those buttons write to programs that nobody runs inside the container. |
| umbrelOS app | `umbrel/` | |

Environment: `OLLAMA_API_KEY`, `SELLBIRD_NO_PANES`, `SELLBIRD_MCP_URL`.

Some screens and documents still describe the Claude subscription: that text is upstream's.

## How updates reach Umbrel

1. `.github/workflows/fork-image.yml` runs on every push to `main` and daily (04:30 UTC). It merges upstream's newest release, tests, builds `ghcr.io/tombino104/sellbird-ollama`, starts it, then publishes. A merge conflict or failing check stops it: nothing is published.
2. [tombino104-store](https://github.com/tombino104/tombino104-store) pins the new image digest daily and bumps the app version, so Umbrel offers the update.
3. Changes to `umbrel/` (compose, `nginx.conf`, manifest) are **not** copied by that bot: copy them to `tombino104-sellbird/` in the store by hand, keep the pinned digests, and bump `version` in `umbrel-app.yml`.

## Hermes Agent

In Hermes' `config.yaml`:

```yaml
mcp_servers:
  sellbird:
    url: "http://tombino104-sellbird_sellbird_1:8765/mcp"
    headers:
      Authorization: "Bearer <content of data/state/data/agent-token>"
```
