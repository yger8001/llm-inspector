#!/usr/bin/env python3
"""LLM Inspector heartbeat monitor.

Keeps llm_inspector_data.json fresh with Ollama status.
The real token counting is done by llm_inspector_proxy.py.
This script detects if Ollama is online and which model is loaded.

Usage:
    python llm_inspector_tracker.py
"""

import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "llm_inspector_data.json"
CONFIG_FILE = ROOT / "inspector_config.json"


def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def write_status(online: bool, model: str = "", error: str = ""):
    """Write a minimal status update, preserving token counts if they exist."""
    # Preserve existing counts ONLY if from current session (last modified < 60s ago)
    preserve = False
    if DATA_FILE.exists():
        try:
            mtime = DATA_FILE.stat().st_mtime
            if (time.time() - mtime) < 60:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    existing = json.load(f)
                    preserve = True
        except (json.JSONDecodeError, IOError):
            pass

    data = {
        "total_input": existing.get("total_input", 0) if preserve else 0,
        "total_output": existing.get("total_output", 0) if preserve else 0,
        "total_tokens": existing.get("total_tokens", 0) if preserve else 0,
        "requests": existing.get("requests", 0) if preserve else 0,
        "avg_tps": existing.get("avg_tps", 0) if preserve else 0,
        "model": model or (existing.get("model", "") if preserve else ""),
        "uptime_min": 0,
        "online": online,
        "error": error,
        "timestamp": time.time(),
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def main():
    config = load_config()
    ollama_port = config.get("ollama_port", 11434)
    proxy_port = config.get("proxy_port", 11436)

    print(f"LLM Inspector heartbeat — watching Ollama :{ollama_port}")
    print(f"Proxy port: :{proxy_port}")
    print(f"Data file: {DATA_FILE}")

    while True:
        try:
            # Check Ollama
            req = urllib.request.Request(f"http://127.0.0.1:{ollama_port}/api/ps")
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())

            model = ""
            if data.get("models"):
                model = data["models"][0].get("name", "")

            write_status(online=True, model=model)

        except Exception as e:
            write_status(online=False, error=str(e))

        time.sleep(3)


if __name__ == "__main__":
    main()
