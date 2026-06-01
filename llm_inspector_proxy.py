#!/usr/bin/env python3
"""LLM Inspector Proxy — transparent Ollama API interceptor with token counting.

Listens on localhost:11436, forwards to Ollama (localhost:11434).
Extracts eval_count / prompt_eval_count from every generate/chat response
and writes cumulative stats to llm_inspector_data.json.

Usage:
    python llm_inspector_proxy.py                # default ports
    python llm_inspector_proxy.py --port 11436   # custom proxy port
    python llm_inspector_proxy.py --ollama 11434 # custom ollama port
"""

import json
import time
import argparse
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "llm_inspector_data.json"
CONFIG_FILE = ROOT / "inspector_config.json"

# ── Accumulator ──────────────────────────────────────────────
class Stats:
    def __init__(self):
        self.session_start = time.time()
        self.total_input = 0
        self.total_output = 0
        self.total_tokens = 0
        self.request_count = 0
        self.model = ""

    def add(self, prompt_tokens: int, eval_tokens: int, model: str = ""):
        self.total_input += prompt_tokens
        self.total_output += eval_tokens
        self.total_tokens += prompt_tokens + eval_tokens
        self.request_count += 1
        if model:
            self.model = model

    def write(self):
        elapsed = max(1, time.time() - self.session_start)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "total_input": self.total_input,
                "total_output": self.total_output,
                "total_tokens": self.total_tokens,
                "requests": self.request_count,
                "avg_tps": round(self.total_output / elapsed, 1),
                "model": self.model,
                "uptime_min": round(elapsed / 60, 1),
                "timestamp": time.time(),
            }, f)

    def write_error(self, error: str):
        elapsed = max(1, time.time() - self.session_start)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "total_input": self.total_input,
                "total_output": self.total_output,
                "total_tokens": self.total_tokens,
                "requests": self.request_count,
                "avg_tps": round(self.total_output / elapsed, 1),
                "model": self.model,
                "error": error,
                "uptime_min": round(elapsed / 60, 1),
                "timestamp": time.time(),
            }, f)


stats = Stats()


# ── Config ───────────────────────────────────────────────────
def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def get_pricing(model_name: str) -> dict:
    """Return pricing per 1M tokens for known models. User can override in config."""
    config = load_config()
    pricing = config.get("pricing", {})

    # Built-in defaults for common Ollama models
    builtin = {
        "llama3":      {"input": 0.0, "output": 0.0},
        "llama3.1":    {"input": 0.0, "output": 0.0},
        "llama3.2":    {"input": 0.0, "output": 0.0},
        "qwen2.5":     {"input": 0.0, "output": 0.0},
        "qwen3":       {"input": 0.0, "output": 0.0},
        "deepseek":    {"input": 0.0, "output": 0.0},
        "gemma2":      {"input": 0.0, "output": 0.0},
        "mistral":     {"input": 0.0, "output": 0.0},
        "minicpm-v":   {"input": 0.0, "output": 0.0},
        "llava":       {"input": 0.0, "output": 0.0},
        "codellama":   {"input": 0.0, "output": 0.0},
    }

    for key, val in builtin.items():
        if key in model_name.lower() and key not in pricing:
            return val

    # Try partial match against pricing keys
    for price_key, price_val in pricing.items():
        if price_key.lower() in model_name.lower():
            return price_val

    # Default: free (local model)
    return {"input": 0.0, "output": 0.0}


# ── HTTP Proxy ───────────────────────────────────────────────
class ProxyHandler(BaseHTTPRequestHandler):

    @property
    def ollama_base(self):
        return f"http://localhost:{self.server.ollama_port}"

    def log_message(self, format, *args):
        pass  # suppress noise

    # ── routing ────────────────────────────────────────────
    def do_GET(self):
        self._forward("GET")

    def do_POST(self):
        self._forward("POST")

    def _forward(self, method):
        body = None
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            body = self.rfile.read(content_length)

        # Forward to Ollama
        import urllib.request as ur
        req = ur.Request(
            f"{self.ollama_base}{self.path}",
            data=body,
            method=method,
        )
        # Copy relevant headers
        for key in ("Content-Type", "Accept", "Authorization"):
            if key in self.headers:
                req.add_header(key, self.headers[key])

        try:
            with ur.urlopen(req, timeout=300) as resp:
                response_body = resp.read()
        except Exception as e:
            stats.write_error(str(e))
            self.send_error(502, f"Ollama unreachable: {e}")
            return

        # Count tokens from response
        self._count_tokens(body, response_body)

        # Return to client
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(response_body)
        stats.write()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _count_tokens(self, request_body, response_body):
        """Parse Ollama response for token counts."""
        if not response_body:
            return

        # Check if this is a generate/chat endpoint
        is_generate = "/api/generate" in self.path
        is_chat = "/api/chat" in self.path
        if not (is_generate or is_chat):
            return

        try:
            data = json.loads(response_body)
        except json.JSONDecodeError:
            # Might be streaming NDJSON — skip counting for now
            return

        eval_count = data.get("eval_count", 0)
        prompt_count = data.get("prompt_eval_count", 0)
        model = data.get("model", "")

        if eval_count > 0 or prompt_count > 0:
            stats.add(prompt_count, eval_count, model)


# ── Server ───────────────────────────────────────────────────
class ProxyServer(HTTPServer):
    allow_reuse_address = True

    def __init__(self, proxy_port: int, ollama_port: int):
        self.ollama_port = ollama_port
        super().__init__(("127.0.0.1", proxy_port), ProxyHandler)


def main():
    parser = argparse.ArgumentParser(description="LLM Inspector Proxy")
    parser.add_argument("--port", type=int, default=11436, help="Proxy listen port (default: 11436)")
    parser.add_argument("--ollama", type=int, default=11434, help="Ollama port (default: 11434)")
    args = parser.parse_args()

    # Write initial state
    stats.write()

    server = ProxyServer(args.port, args.ollama)
    print(f"LLM Inspector Proxy → http://127.0.0.1:{args.port}")
    print(f"Forwarding to Ollama at :{args.ollama}")
    print(f"Data file: {DATA_FILE}")
    print(f"Configure your scripts to use port {args.port} instead of {args.ollama}")
    print("Press Ctrl+C to stop")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.shutdown()


if __name__ == "__main__":
    main()
