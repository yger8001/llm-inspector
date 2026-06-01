# LLM Inspector

> A floating HUD toolbar for monitoring local LLM token usage, cost, and task progress in real time.

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-blue" alt="platform">
  <img src="https://img.shields.io/badge/backend-Ollama-green" alt="ollama">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="license">
</p>

---

## What It Does

LLM Inspector puts a slim (36px) always-on-top toolbar above your editor or terminal. It shows:

- **Token Counts** — input / output / total, updated in real time
- **Inference Speed** — tok/s for your current model
- **Cost ($)** — auto-calculated from configurable pricing
- **Task Progress** — progress bar from any JSON file your script writes
- **Model Status** — which model is loaded, online/offline indicator

No API key needed. Works entirely locally with Ollama.

## Usage Guide

### Your Script

Once the inspector is running, change your Ollama endpoint from port `11434` to `11436`:

```python
# Before
url = "http://localhost:11434/api/generate"

# After — tokens are automatically counted
url = "http://localhost:11436/api/generate"
```

That's it. The proxy transparently forwards all requests and extracts token counts from Ollama's responses. Every Ollama feature (streaming, chat, embeddings, vision) works unchanged.

### Toolbar Window

- **Pin (📌)** — click to pin on top of all windows. Glows gold when active.
- **Close (✕)** — red button on the far right. Also: right-click anywhere → Close.
- **Drag** — grab any text or empty area to move the toolbar.
- **Status dot** — green = Ollama online, red = offline/error.

### Task Progress

Write a JSON file to display a progress bar on the toolbar:

```python
import json

# In your batch processing loop:
with open("task_progress.json", "w") as f:
    json.dump({"current": 150, "total": 218, "name": "OCR Batch"}, f)
```

Delete the file to hide the progress bar.

### Cost Tracking

Edit `inspector_config.json` to add pricing for your models:

```json
{
  "pricing": {
    "default": {"input": 0, "output": 0},
    "gpt-4o": {"input": 2.50, "output": 10.00}
  }
}
```

Local models (Ollama) cost $0 by default. API model pricing is in USD per 1M tokens.

### Manual Start

```bash
# Windows
powershell -ExecutionPolicy Bypass -File startup_inspector.ps1

# macOS / Linux
bash startup_inspector.sh
```

### Auto-Start with Claude Code

Add this to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "SessionStart": [{
      "matcher": "",
      "hooks": [{
        "type": "command",
        "command": "powershell -ExecutionPolicy Bypass -File \"/path/to/startup_inspector.ps1\"",
        "shell": "powershell",
        "async": true,
        "timeout": 30
      }]
    }]
  }
}
```

For macOS/Linux, change `shell` to `"bash"` and point to `startup_inspector.sh`.

### Stop

Close the toolbar window (✕), then:

```bash
# Kill all inspector services
pkill -f llm_inspector   # macOS/Linux
taskkill /f /im python.exe /fi "WINDOWTITLE eq LLM Inspector"  # Windows
```

## Architecture

```
Your Script (port 11436) ──→ llm_inspector_proxy.py ──→ Ollama (port 11434)
                                      │                        │
                                      │ counts tokens           │ responds
                                      ▼                        │
                              llm_inspector_data.json          │
                                      ▲                        │
                                      │ reads JSON             │
                              llm_inspector.html (HUD)  ◄──────┘
                                      ▲
                                      │ optional
                              task_progress.json (your script writes this)
```

The proxy transparently intercepts all Ollama API calls. It extracts `eval_count` and `prompt_eval_count` from every response — zero overhead, 100% accurate counts.

## Quick Start

### Prerequisites

- Python 3.9+
- [Ollama](https://ollama.com) running locally
- A Chromium-based browser (Edge, Chrome) or any modern browser

### 1. Clone

```bash
git clone https://github.com/YOUR_USERNAME/llm-inspector.git
cd llm-inspector
```

### 2. Start Everything

**Windows:**

```powershell
powershell -ExecutionPolicy Bypass -File startup_inspector.ps1
```

**macOS / Linux:**

```bash
bash startup_inspector.sh
```

This launches four lightweight services:

| Service | Port | Purpose |
|---------|------|---------|
| HTTP server | `:8765` | Serves the toolbar HTML |
| Token proxy | `:11436` | Intercepts Ollama API, counts tokens |
| Heartbeat | — | Monitors Ollama status |
| Toolbar window | — | Floating HUD (Edge/Chrome app mode) |

### 3. Point Your Scripts at the Proxy

Change your Ollama endpoint from `:11434` to `:11436`:

```python
# Before
url = "http://localhost:11434/api/generate"

# After — tokens are now counted automatically
url = "http://localhost:11436/api/generate"
```

That's it. The proxy forwards everything transparently. All Ollama features work unchanged.

### 4. Close

Close the toolbar browser window. Stop background processes with:

```bash
# Windows
taskkill /f /im python.exe /fi "WINDOWTITLE eq *inspector*"

# macOS/Linux
pkill -f llm_inspector
```

## Configuration

Edit `inspector_config.json`:

```json
{
  "proxy_port": 11436,
  "ollama_port": 11434,
  "http_port": 8765,
  "pricing": {
    "default": {"input": 0, "output": 0},
    "gpt-4o": {"input": 2.50, "output": 10.00}
  }
}
```

| Key | Description |
|-----|-------------|
| `proxy_port` | Port the token proxy listens on |
| `ollama_port` | Port Ollama is running on |
| `http_port` | Port for the toolbar HTTP server |
| `pricing` | USD per 1M tokens. Local models = 0 |

## Task Progress (Optional)

The toolbar can display a progress bar for your long-running task. Just write a JSON file:

```python
import json

# In your processing loop:
with open("task_progress.json", "w") as f:
    json.dump({"current": 150, "total": 218, "name": "OCR batch"}, f)
```

The toolbar auto-detects `task_progress.json` and shows the progress bar.

## Claude Code Auto-Start

Add this to `~/.claude/settings.json` to launch automatically:

```json
{
  "hooks": {
    "SessionStart": [{
      "matcher": "",
      "hooks": [{
        "type": "command",
        "command": "powershell -ExecutionPolicy Bypass -File \"/path/to/startup_inspector.ps1\"",
        "shell": "powershell",
        "async": true,
        "timeout": 15
      }]
    }]
  }
}
```

For macOS/Linux, use `bash /path/to/startup_inspector.sh` with `"shell": "bash"`.

## Files

```
llm-inspector/
├── llm_inspector.html          # Floating toolbar UI
├── llm_inspector_proxy.py      # API proxy — intercepts & counts tokens
├── llm_inspector_tracker.py    # Heartbeat — monitors Ollama online/offline
├── inspector_config.json       # User configuration
├── startup_inspector.ps1       # Windows one-click launcher
├── startup_inspector.sh        # macOS/Linux one-click launcher
├── launch_inspector.ps1        # Toolbar-only launcher (services already up)
└── README.md
```

## FAQ

**Q: Does this slow down inference?**
No. The proxy adds <1ms latency — it reads the response, extracts two integers, and forwards unchanged.

**Q: Can I use this with OpenAI / Anthropic API?**
The proxy currently only intercepts Ollama's JSON response format. Multi-provider support is on the roadmap. PRs welcome.

**Q: My toolbar shows "offline".**
Make sure Ollama is running (`ollama serve`). The heartbeat checks every 3 seconds.

**Q: Token counts don't update.**
Verify your script is calling port `11436` (the proxy), not `11434` (Ollama directly).

## Roadmap

- [ ] Multi-provider support (OpenAI, Anthropic, vLLM)
- [ ] System tray mode (minimize to icon)
- [ ] Session history with export
- [ ] WebSocket push for instant updates (no polling)

## License

MIT © 2026
