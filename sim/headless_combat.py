# -*- coding: utf-8 -*-
"""Headless real-engine combat driver for the 70-NPC world simulator.

Defaults to the fast pure-V8 Node.js worker pool (`node_combat.mjs`, zero browser
overhead) when Node.js is available, with Playwright Chromium fallback.
"""

from __future__ import annotations

import asyncio
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.async_api import Browser, BrowserContext, Page, Route
    from playwright.sync_api import Browser as SyncBrowser
    from playwright.sync_api import Page as SyncPage
    from playwright.sync_api import Playwright as SyncPlaywright
    from playwright.sync_api import Route as SyncRoute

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
    """Single-worker Playwright browser for standalone synchronous matches."""

    def __init__(self, client_dir: Path, timeout_ms: int = 120_000, shared_base_url: str | None = None) -> None:
        self.client_dir = client_dir.resolve()
        self.timeout_ms = timeout_ms
        self._shared_base_url = shared_base_url
        self._httpd: _ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._pw: SyncPlaywright | None = None
        self._browser: SyncBrowser | None = None
        self._page: SyncPage | None = None
        self._base_url: str = ""

    def __enter__(self) -> "HeadlessCombatEngine":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        from playwright.sync_api import sync_playwright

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

        def _route_handler(route: SyncRoute) -> None:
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


class NodeCombatPool:
    """Persistent Node.js worker_threads V8 pool running game.js without a browser."""

    engine_name = "Node.js V8"

    def __init__(self, client_dir: Path, workers: int = 0, timeout_ms: int = 120_000) -> None:
        self.client_dir = client_dir.resolve()
        cpu_n = os.cpu_count() or 4
        if workers <= 0:
            workers = min(8, max(4, cpu_n))
        self.workers = max(1, workers)
        self.timeout_ms = timeout_ms
        self._proc: subprocess.Popen[str] | None = None
        self._err_thread: threading.Thread | None = None
        self._seq = 0
        self._lock = threading.Lock()

    def __enter__(self) -> "NodeCombatPool":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        if not (self.client_dir / "index.html").exists():
            raise FileNotFoundError(f"找不到前端 client 入口 index.html: {self.client_dir}")
        mjs = Path(__file__).resolve().parent / "node_combat.mjs"
        if not mjs.exists():
            raise FileNotFoundError(f"找不到 Node.js 模擬引擎: {mjs}")
        node_bin = shutil.which("node")
        if not node_bin:
            raise RuntimeError("系統找不到 node 執行檔")

        self._proc = subprocess.Popen(
            [node_bin, str(mjs), "--client-dir", str(self.client_dir), "--workers", str(self.workers)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

        def _drain_err() -> None:
            assert self._proc and self._proc.stderr
            for line in self._proc.stderr:
                txt = line.rstrip("\r\n")
                if txt:
                    print(f"[NODE] {txt}", flush=True)

        self._err_thread = threading.Thread(target=_drain_err, name="node-combat-stderr", daemon=True)
        self._err_thread.start()

        assert self._proc.stdout
        ready_line = self._proc.stdout.readline()
        if not ready_line:
            rc = self._proc.poll()
            raise RuntimeError(f"NodeCombatPool 啟動失敗 (exit={rc})")
        try:
            info = json.loads(ready_line)
        except Exception as exc:
            raise RuntimeError(f"NodeCombatPool 啟動回應異常: {ready_line!r}") from exc
        if not info.get("ready"):
            raise RuntimeError(f"NodeCombatPool 未就緒: {info}")

    def run_batch(self, cfgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not cfgs:
            return []
        with self._lock:
            if not self._proc or self._proc.poll() is not None or not self._proc.stdin or not self._proc.stdout:
                raise RuntimeError("NodeCombatPool 尚未啟動或已終止")
            self._seq += 1
            req_id = self._seq
            self._proc.stdin.write(json.dumps({"id": req_id, "cfgs": cfgs}, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            while True:
                line = self._proc.stdout.readline()
                if not line:
                    rc = self._proc.poll()
                    raise RuntimeError(f"NodeCombatPool 執行中斷 (exit={rc})")
                resp = json.loads(line)
                if resp.get("id") != req_id:
                    continue
                res = resp.get("results")
                if not isinstance(res, list):
                    return [{"ok": False, "error": str(resp.get("error") or "invalid_batch_result")} for _ in cfgs]
                return [r if isinstance(r, dict) else {"ok": False, "error": "invalid_result"} for r in res]

    def run_match(self, cfg: dict[str, Any]) -> dict[str, Any]:
        return self.run_batch([cfg])[0]

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.write(json.dumps({"cmd": "close"}) + "\n")
                proc.stdin.flush()
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=8)
        except Exception:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


class _PlaywrightCombatPool:
    """Multi-browser async Playwright pool so each worker gets an isolated Chromium Renderer/V8 OS process."""

    engine_name = "Chromium"

    def __init__(self, client_dir: Path, workers: int = 0, timeout_ms: int = 120_000) -> None:
        self.client_dir = client_dir.resolve()
        cpu_n = os.cpu_count() or 4
        if workers <= 0:
            workers = min(8, max(4, cpu_n))
        self.workers = max(1, workers)
        self.timeout_ms = timeout_ms
        self._httpd: _ThreadingHTTPServer | None = None
        self._http_thread: threading.Thread | None = None
        self._base_url: str = ""
        self._port: int = 0
        self._loop_thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ready_evt = threading.Event()
        self._start_err: BaseException | None = None
        self._stop_evt: asyncio.Event | None = None

    def __enter__(self) -> "HeadlessCombatPool":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    async def _create_worker_browser(self, pw: Any) -> tuple[Browser, BrowserContext, Page]:
        browser = await pw.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--mute-audio",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
            ],
        )
        ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        page = await ctx.new_page()
        page.set_default_timeout(self.timeout_ms)
        page.on("pageerror", lambda err: print(f"[PAGEERROR] {err}", flush=True))

        async def _route_handler(route: Route) -> None:
            url = route.request.url
            low = url.split("?", 1)[0].lower()
            if not url.startswith(f"http://127.0.0.1:{self._port}/"):
                await route.abort()
                return
            if low.endswith((".png", ".webp", ".jpg", ".jpeg", ".gif", ".ico", ".svg")):
                await route.fulfill(status=200, content_type="image/png", body=_BLANK_PNG)
                return
            if low.endswith((".mp3", ".wav", ".ogg", ".m4a", ".woff2", ".woff", ".ttf")):
                await route.fulfill(status=204, body=b"")
                return
            await route.continue_()

        await page.route("**/*", _route_handler)
        await page.goto(self._base_url, wait_until="domcontentloaded")
        await page.wait_for_function(
            "() => window.__HEADLESS_READY__ === true && window.__AI_BRIDGE__ && typeof window.__AI_BRIDGE__.runHeadlessMatch === 'function'",
            timeout=60_000,
        )
        return browser, ctx, page

    async def _runner_main(self) -> None:
        from playwright.async_api import async_playwright

        pw = None
        browsers: list[Browser] = []
        contexts: list[BrowserContext] = []
        pages: list[Page] = []
        try:
            pw = await async_playwright().start()
            created = await asyncio.gather(*(self._create_worker_browser(pw) for _ in range(self.workers)))
            for br, ctx, pg in created:
                browsers.append(br)
                contexts.append(ctx)
                pages.append(pg)
            self._pages = pages
            self._stop_evt = asyncio.Event()
        except BaseException as exc:
            self._start_err = exc
            self._ready_evt.set()
            return

        self._ready_evt.set()
        await self._stop_evt.wait()

        for ctx in contexts:
            try:
                await ctx.close()
            except Exception:
                pass
        for br in browsers:
            try:
                await br.close()
            except Exception:
                pass
        if pw:
            try:
                await pw.stop()
            except Exception:
                pass

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._runner_main())
        finally:
            loop.close()

    def start(self) -> None:
        from playwright.sync_api import sync_playwright

        if not (self.client_dir / "index.html").exists():
            raise FileNotFoundError(f"找不到前端 client 入口 index.html: {self.client_dir}")
        handler = functools.partial(_QuietHandler, directory=str(self.client_dir))
        self._httpd = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._port = self._httpd.server_address[1]
        self._base_url = f"http://127.0.0.1:{self._port}/index.html?headless=1"
        self._http_thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._http_thread.start()

        self._ready_evt.clear()
        self._start_err = None
        self._pages: list[Page] = []
        self._loop_thread = threading.Thread(target=self._thread_main, name="headless-pw-loop", daemon=True)
        self._loop_thread.start()
        self._ready_evt.wait(timeout=90)
        if self._start_err:
            raise RuntimeError(f"HeadlessCombatPool 啟動失敗: {self._start_err}")

    async def _run_batch_async(self, cfgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = [{"ok": False, "error": "missing_result"} for _ in cfgs]
        q: asyncio.Queue[tuple[int, dict[str, Any]] | None] = asyncio.Queue()
        for i, cfg in enumerate(cfgs):
            q.put_nowait((i, cfg))
        for _ in self._pages:
            q.put_nowait(None)

        async def _worker(page: Page) -> None:
            while True:
                item = await q.get()
                if item is None:
                    q.task_done()
                    break
                idx, cfg = item
                try:
                    res = await page.evaluate("(c) => window.__AI_BRIDGE__.runHeadlessMatch(c)", cfg)
                    results[idx] = res if isinstance(res, dict) else {"ok": False, "error": "invalid_result"}
                except Exception as exc:
                    results[idx] = {"ok": False, "error": str(exc)}
                finally:
                    q.task_done()

        await asyncio.gather(*(_worker(pg) for pg in self._pages))
        return results

    def run_batch(self, cfgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not cfgs:
            return []
        if not self._loop or not self._pages:
            raise RuntimeError("HeadlessCombatPool 尚未啟動")
        fut = asyncio.run_coroutine_threadsafe(self._run_batch_async(cfgs), self._loop)
        return fut.result()

    def run_match(self, cfg: dict[str, Any]) -> dict[str, Any]:
        return self.run_batch([cfg])[0]

    def close(self) -> None:
        if self._loop and self._stop_evt:
            try:
                self._loop.call_soon_threadsafe(self._stop_evt.set)
            except Exception:
                pass
        if self._loop_thread:
            self._loop_thread.join(timeout=15)
            self._loop_thread = None
        try:
            if self._httpd:
                self._httpd.shutdown()
                self._httpd.server_close()
        except Exception:
            pass
        self._httpd = None
        self._loop = None
        self._stop_evt = None


def _can_use_node_engine() -> bool:
    pref = (os.environ.get("HEADLESS_ENGINE") or "auto").strip().lower()
    if pref == "playwright":
        return False
    mjs = Path(__file__).resolve().parent / "node_combat.mjs"
    return bool(shutil.which("node") and mjs.exists())


class HeadlessCombatPool:
    """Unified combat pool: prefers pure Node.js V8 worker_threads, falls back to Chromium."""

    def __init__(self, client_dir: Path, workers: int = 0, timeout_ms: int = 120_000) -> None:
        self._impl: NodeCombatPool | _PlaywrightCombatPool
        if _can_use_node_engine():
            self._impl = NodeCombatPool(client_dir, workers=workers, timeout_ms=timeout_ms)
        else:
            self._impl = _PlaywrightCombatPool(client_dir, workers=workers, timeout_ms=timeout_ms)
        self.workers = self._impl.workers
        self.engine_name = self._impl.engine_name

    def __enter__(self) -> "HeadlessCombatPool":
        self._impl.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._impl.__exit__(exc_type, exc, tb)

    def start(self) -> None:
        self._impl.start()

    def run_batch(self, cfgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return self._impl.run_batch(cfgs)

    def run_match(self, cfg: dict[str, Any]) -> dict[str, Any]:
        return self._impl.run_match(cfg)

    def close(self) -> None:
        self._impl.close()
