#!/usr/bin/env python3
"""LLM Inspector HTTP server — serves static files + pin/unpin API."""
import ctypes
import json
import sys
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler

ROOT = Path(__file__).resolve().parent
TITLE_PREFIX = "LLM Inspector"

# Win32
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002


def find_inspector_window():
    """Find the Edge/Chrome window hosting LLM Inspector by title prefix."""
    hwnds = []
    def enum_callback(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if title and title.startswith(TITLE_PREFIX):
                hwnds.append(hwnd)
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows(WNDENUMPROC(enum_callback), 0)
    return hwnds[0] if hwnds else None


def set_topmost(pin: bool) -> bool:
    hwnd = find_inspector_window()
    if not hwnd:
        return False
    after = HWND_TOPMOST if pin else HWND_NOTOPMOST
    return bool(user32.SetWindowPos(hwnd, after, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE))


class InspectorHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_POST(self):
        if self.path == "/api/pin":
            ok = set_topmost(True)
            self._ok("pinned" if ok else "pin_failed")
        elif self.path == "/api/unpin":
            ok = set_topmost(False)
            self._ok("unpinned" if ok else "unpin_failed")
        else:
            self.send_error(404)

    def _ok(self, state):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps({"state": state, "prefix": TITLE_PREFIX}).encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    HTTPServer.allow_reuse_address = True
    server = HTTPServer(("127.0.0.1", port), InspectorHandler)
    print(f"Inspector server on http://127.0.0.1:{port}")
    print(f"  Pin:   POST /api/pin")
    print(f"  Unpin: POST /api/unpin")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
