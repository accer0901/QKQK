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
import os
import queue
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
    allow_reuse_address = True
    request_queue_size = 128


class HeadlessCombatEngine:
    """Reusable Playwright browser + local static server for synchronous batch matches."""

    def __init__(self, client_dir: Path, timeout_ms: int = 120_000, shared_base_url: str | None = None) -> None:
        self.client_dir = client_dir.resolve()
        self.timeout_ms = timeout_ms
        self._shared_base_url = shared_base_url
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

        if self._shared_base_url:
            self._base_url = self._shared_base_url
            port = int(self._base_url.split(":")[2].split("/", 1)[0])
        else:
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


class HeadlessCombatPool:
    """Multi-worker Playwright pool sharing one static server for parallel tick combat."""

    def __init__(self, client_dir: Path, workers: int = 0, timeout_ms: int = 120_000) -> None:
        self.client_dir = client_dir.resolve()
        cpu_n = os.cpu_count() or 4
        if workers <= 0:
            workers = min(6, max(2, cpu_n - 2 if cpu_n >= 4 else cpu_n))
        self.workers = max(1, workers)
        self.timeout_ms = timeout_ms
        self._httpd: _ThreadingHTTPServer | None = None
        self._http_thread: threading.Thread | None = None
        self._base_url: str = ""
        self._job_q: "queue.Queue[tuple[int, dict[str, Any], list[dict[str, Any] | None]] | None]" = queue.Queue()
        self._threads: list[threading.Thread] = []
        self._ready_errs: list[BaseException] = []
        self._ready_evt = threading.Event()
        self._ready_cnt = 0
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()

    def __enter__(self) -> "HeadlessCombatPool":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _worker_loop(self) -> None:
        eng: HeadlessCombatEngine | None = None
        try:
            with self._start_lock:
                eng = HeadlessCombatEngine(self.client_dir, timeout_ms=self.timeout_ms, shared_base_url=self._base_url)
                eng.start()
        except BaseException as exc:
            with self._lock:
                self._ready_errs.append(exc)
                self._ready_cnt += 1
                if self._ready_cnt >= self.workers:
                    self._ready_evt.set()
            if eng:
                eng.close()
            return

        with self._lock:
            self._ready_cnt += 1
            if self._ready_cnt >= self.workers:
                self._ready_evt.set()

        try:
            while True:
                item = self._job_q.get()
                if item is None:
                    self._job_q.task_done()
                    break
                idx, cfg, out_slots = item
                try:
                    out_slots[idx] = eng.run_match(cfg)
                except Exception as exc:
                    out_slots[idx] = {"ok": False, "error": str(exc)}
                finally:
                    self._job_q.task_done()
        finally:
            eng.close()

    def start(self) -> None:
        if not (self.client_dir / "index.html").exists():
            raise FileNotFoundError(f"找不到前端 client 入口 index.html: {self.client_dir}")
        handler = functools.partial(_QuietHandler, directory=str(self.client_dir))
        self._httpd = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = self._httpd.server_address[1]
        self._base_url = f"http://127.0.0.1:{port}/index.html?headless=1"
        self._http_thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._http_thread.start()

        for i in range(self.workers):
            t = threading.Thread(target=self._worker_loop, name=f"headless-pw-{i}", daemon=True)
            t.start()
            self._threads.append(t)
        self._ready_evt.wait(timeout=90)
        if self._ready_errs:
            raise RuntimeError(f"HeadlessCombatPool 啟動失敗: {self._ready_errs[0]}")

    def run_batch(self, cfgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not cfgs:
            return []
        slots: list[dict[str, Any] | None] = [None] * len(cfgs)
        for i, cfg in enumerate(cfgs):
            self._job_q.put((i, cfg, slots))
        self._job_q.join()
        return [s if isinstance(s, dict) else {"ok": False, "error": "missing_result"} for s in slots]

    def run_match(self, cfg: dict[str, Any]) -> dict[str, Any]:
        return self.run_batch([cfg])[0]

    def close(self) -> None:
        for _ in self._threads:
            self._job_q.put(None)
        for t in self._threads:
            t.join(timeout=10)
        self._threads.clear()
        try:
            if self._httpd:
                self._httpd.shutdown()
                self._httpd.server_close()
        except Exception:
            pass
        self._httpd = None
