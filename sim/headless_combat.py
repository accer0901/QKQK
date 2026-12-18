# -*- coding: utf-8 -*-
"""Headless real-engine combat driver for the 70-NPC world simulator.

Serves the static game client locally over 127.0.0.1, opens one headless Chromium
page with `?headless=1` (intercepting image/audio/external network traffic so zero
bandwidth or GPU rendering is spent), and executes real `game.js` combat loops
via `window.__AI_BRIDGE__.runHeadlessMatch(...)`.
"""

from __future__ import annotations

import functools
import http.server
import socketserver
import threading
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, Playwright, Route, sync_playwright

# Tiny 1x1 transparent PNG to satisfy any unavoidable <img src> instantaneously.
_BLANK_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
    b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class HeadlessCombatEngine:
    """Reusable Playwright browser + local static server for synchronous batch matches."""

    def __init__(self, client_dir: Path, timeout_ms: int = 120_000) -> None:
        self.client_dir = client_dir.resolve()
        self.timeout_ms = timeout_ms
        self._httpd: _ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._page: Page | None = None
        self._base_url: str = ""

    def __enter__(self) -> "HeadlessCombatEngine":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        if not (self.client_dir / "index.html").exists():
            raise FileNotFoundError(f"找不到前端 client 入口 index.html: {self.client_dir}")

        handler = functools.partial(_QuietHandler, directory=str(self.client_dir))
        self._httpd = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = self._httpd.server_address[1]
        self._base_url = f"http://127.0.0.1:{port}/index.html?headless=1"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
        )
        ctx = self._browser.new_context(viewport={"width": 1280, "height": 720})
        page = ctx.new_page()
        page.set_default_timeout(self.timeout_ms)
        page.on("pageerror", lambda err: print(f"[PAGEERROR] {err}", flush=True))

        def _route_handler(route: Route) -> None:
            url = route.request.url
            low = url.split("?", 1)[0].lower()
            if not url.startswith(f"http://127.0.0.1:{port}/"):
                route.abort()
                return
            if low.endswith((".png", ".webp", ".jpg", ".jpeg", ".gif", ".ico", ".svg")):
                route.fulfill(status=200, content_type="image/png", body=_BLANK_PNG)
                return
            if low.endswith((".mp3", ".wav", ".ogg", ".m4a", ".woff2", ".woff", ".ttf")):
                route.fulfill(status=204, body=b"")
                return
            route.continue_()

        page.route("**/*", _route_handler)
        page.goto(self._base_url, wait_until="domcontentloaded")
        page.wait_for_function(
            "() => window.__HEADLESS_READY__ === true && window.__AI_BRIDGE__ && typeof window.__AI_BRIDGE__.runHeadlessMatch === 'function'",
            timeout=60_000,
        )
        self._page = page

    def run_match(self, cfg: dict[str, Any]) -> dict[str, Any]:
        if not self._page:
            raise RuntimeError("HeadlessCombatEngine 尚未啟動")
        res = self._page.evaluate("(c) => window.__AI_BRIDGE__.runHeadlessMatch(c)", cfg)
        if not isinstance(res, dict):
            return {"ok": False, "error": "invalid_result"}
        return res

    def close(self) -> None:
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        try:
            if self._httpd:
                self._httpd.shutdown()
                self._httpd.server_close()
        except Exception:
            pass
        self._browser = None
        self._pw = None
        self._httpd = None
        self._page = None
