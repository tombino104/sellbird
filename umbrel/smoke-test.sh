#!/usr/bin/env bash
# Starts the app as Umbrel would (minus app_proxy) with the local :latest image.
set -euo pipefail
cd "$(dirname "$0")/.."
export APP_DATA_DIR="${RUNNER_TEMP:?}/app"
cp -r umbrel "$APP_DATA_DIR"
sudo chown -R 1000:1000 "$APP_DATA_DIR/data"
printf 'services:\n  app_proxy:\n    image: alpine\n  sellbird:\n    ports: ["8080:8080", "8765:8765"]\n' > "$RUNNER_TEMP/test.yml"
dc() { docker compose -f umbrel/docker-compose.yml -f "$RUNNER_TEMP/test.yml" "$@"; }
step=start
finish() {
  code=$?
  dc logs --no-color seed sellbird mcp forward | sed -E "s/token=[A-Za-z0-9_-]+/token=***/g" > "$RUNNER_TEMP/smoke.log"
  cat "$RUNNER_TEMP/smoke.log"
  if [ "$code" != 0 ]; then
    { echo "failed at: $step"; tail -n 30 "$RUNNER_TEMP/smoke.log"; } | python3 -c 'import sys; t=sys.stdin.read()[-3500:]; print("::error title=smoke test::" + t.replace("%", "%25").replace("\n", "%0A"))'
  fi
}
trap finish EXIT
dc up -d sellbird mcp forward
base=http://127.0.0.1:8080
h='Host: umbrel.local:8483'
for _ in $(seq 1 60); do curl -fsS -H "$h" "$base/" >/dev/null 2>&1 && break; sleep 2; done
curl -fsS -H "$h" "$base/" >/dev/null
token="$(dc exec -T sellbird cat /state/data/dashboard-token | tr -d '\r\n')"
echo "::add-mask::$token"
code() { curl -s -o /dev/null -w '%{http_code}' -H "$h" "$@"; }
check() { step="$1"; echo "$1: got $2, want $3"; test "$2" = "$3"; }
url="$base/api/stats"
check "no token" "$(code "$url")" 401
check "token" "$(code -H "Authorization: Bearer $token" "$url")" 200
check "same origin" "$(code -H "Authorization: Bearer $token" -H 'Origin: http://umbrel.local:8483' "$url")" 200
check "foreign origin" "$(code -H "Authorization: Bearer $token" -H 'Origin: http://evil.example' "$url")" 403
check "pane code blocked" "$(code -X POST -H "Authorization: Bearer $token" "$base/api/pane/code")" 403
step="default engine"
dc exec -T -w /state sellbird python -c 'from sellbird.config import load_brain_config as l; assert l().provider == "ollama", l()'
mcp=http://127.0.0.1:8765/mcp
init='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}'
for _ in $(seq 1 30); do curl -s -o /dev/null "$mcp" && break; sleep 2; done
agent="$(dc exec -T sellbird cat /state/data/agent-token | tr -d '\r\n')"
echo "::add-mask::$agent"
rpc() { curl -s -H 'Host: tombino104-sellbird_sellbird_1:8765' -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' "$@" "$mcp"; }
check "mcp without token" "$(rpc -o /dev/null -w '%{http_code}' -d "$init")" 401
check "mcp with token" "$(rpc -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $agent" -d "$init")" 200
step="mcp reaches the dashboard"
rpc -H "Authorization: Bearer $agent" -H 'MCP-Protocol-Version: 2025-06-18' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"today","arguments":{}}}' > "$RUNNER_TEMP/today.json"
head -c 400 "$RUNNER_TEMP/today.json"; echo
grep -q 'items' "$RUNNER_TEMP/today.json"
