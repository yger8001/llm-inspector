#!/usr/bin/env bash
# LLM Inspector — macOS/Linux startup script
# Launches: Inspector server + token proxy + heartbeat + floating toolbar
# Usage: bash startup_inspector.sh

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Load config
HTTP_PORT=$(python3 -c "import json; c=json.load(open('inspector_config.json')); print(c.get('http_port',8765))")
PROXY_PORT=$(python3 -c "import json; c=json.load(open('inspector_config.json')); print(c.get('proxy_port',11436))")
OLLAMA_PORT=$(python3 -c "import json; c=json.load(open('inspector_config.json')); print(c.get('ollama_port',11434))")

echo "=== LLM Inspector ==="

# 1. Inspector server (static files + pin API)
if ! lsof -i :$HTTP_PORT -sTCP:LISTEN >/dev/null 2>&1; then
    python3 inspector_server.py $HTTP_PORT &
    echo "Inspector server on :$HTTP_PORT"
else
    echo "Inspector server already on :$HTTP_PORT"
fi

# 2. Token proxy
python3 llm_inspector_proxy.py --port $PROXY_PORT --ollama $OLLAMA_PORT &
echo "Token proxy on :$PROXY_PORT -> Ollama :$OLLAMA_PORT"

# 3. Heartbeat tracker
python3 llm_inspector_tracker.py &
echo "Heartbeat started"

# 4. Floating toolbar
URL="http://localhost:$HTTP_PORT/llm_inspector.html"
if [[ "$OSTYPE" == "darwin"* ]]; then
    open -na "Google Chrome" --args --app="$URL" --new-window --window-size=820,42 --window-position=500,28 2>/dev/null || \
    open "$URL"
elif command -v google-chrome &>/dev/null; then
    google-chrome --app="$URL" --new-window --window-size=820,42 --window-position=500,28 &
elif command -v chromium &>/dev/null; then
    chromium --app="$URL" --new-window --window-size=820,42 --window-position=500,28 &
else
    echo "Opening $URL in default browser"
    xdg-open "$URL" 2>/dev/null || open "$URL" 2>/dev/null
fi

echo ""
echo "LLM Inspector is running."
echo "  Toolbar:  $URL"
echo "  Proxy:    http://localhost:$PROXY_PORT"
echo "  Pin API:  POST $URL/api/pin | POST $URL/api/unpin"
echo ""
echo "Press Ctrl+C to stop all services"
wait
