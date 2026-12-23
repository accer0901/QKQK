// -*- coding: utf-8 -*-
/**
 * Pure Node.js V8 runner for real game.js headless combat simulation.
 *
 * Eliminates Chromium / Playwright launch & IPC overhead by running the exact
 * client scripts from `index.html` inside isolated `node:vm` contexts across
 * `node:worker_threads`.
 *
 * Usage:
 *   node node_combat.mjs --check <client_dir>
 *   node node_combat.mjs --client-dir <client_dir> [--workers <N>]
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';

const __filename = fileURLToPath(import.meta.url);

function makeStorageClass() {
  class Storage {}
  Storage.prototype.getItem = function (k) {
    const sk = String(k);
    return Object.prototype.hasOwnProperty.call(this, sk) ? String(this[sk]) : null;
  };
  Storage.prototype.setItem = function (k, v) {
    const sk = String(k);
    Object.defineProperty(this, sk, {
      value: String(v),
      enumerable: true,
      writable: true,
      configurable: true,
    });
  };
  Storage.prototype.removeItem = function (k) {
    delete this[String(k)];
  };
  Storage.prototype.clear = function () {
    for (const k of Object.keys(this)) delete this[k];
  };
  Storage.prototype.key = function (i) {
    const ks = Object.keys(this);
    return i >= 0 && i < ks.length ? ks[i] : null;
  };
  Object.defineProperty(Storage.prototype, 'length', {
    get() {
      return Object.keys(this).length;
    },
  });
  return Storage;
}

function makeCanvasCtx2D() {
  const gradStub = { addColorStop() {} };
  const imgDataStub = { data: new Uint8ClampedArray(4), width: 1, height: 1 };
  const base = {
    canvas: { width: 1280, height: 720 },
    fillStyle: '#000',
    strokeStyle: '#000',
    font: '12px sans-serif',
    textAlign: 'left',
    textBaseline: 'top',
    globalAlpha: 1,
    globalCompositeOperation: 'source-over',
    lineWidth: 1,
    measureText(s) {
      return { width: String(s || '').length * 8 };
    },
    createLinearGradient() {
      return gradStub;
    },
    createRadialGradient() {
      return gradStub;
    },
    createPattern() {
      return {};
    },
    getImageData() {
      return imgDataStub;
    },
  };
  const noop = () => {};
  return new Proxy(base, {
    get(target, prop) {
      if (prop in target) return target[prop];
      return noop;
    },
  });
}

function makeElement(tagName = 'div', id = '', ctx2d = null) {
  const clsSet = new Set();
  const attrs = Object.create(null);
  const el = {
    tagName: String(tagName || 'div').toUpperCase(),
    nodeName: String(tagName || 'div').toUpperCase(),
    id: id || '',
    className: '',
    value: '',
    checked: false,
    disabled: false,
    innerHTML: '',
    textContent: '',
    innerText: '',
    src: '',
    href: '',
    width: 1280,
    height: 720,
    offsetWidth: 1280,
    offsetHeight: 720,
    clientWidth: 1280,
    clientHeight: 720,
    scrollTop: 0,
    scrollHeight: 0,
    style: { setProperty() {}, removeProperty() {}, getPropertyValue() { return ''; } },
    dataset: {},
    children: new Proxy([], {
      get(target, prop, recv) {
        if (typeof prop === 'string' && /^\d+$/.test(prop)) {
          const i = Number(prop);
          while (target.length <= i && target.length < 32) {
            target.push(makeElement('div', '', ctx2d));
          }
          return target[i];
        }
        return Reflect.get(target, prop, recv);
      },
    }),
    childNodes: [],
    parentNode: null,
    get firstChild() {
      if (!el.children.length) el.children.push(makeElement('div', '', ctx2d));
      return el.children[0];
    },
    get firstElementChild() {
      return el.firstChild;
    },
    get lastChild() {
      return el.children.length ? el.children[el.children.length - 1] : el.firstChild;
    },
    get nextSibling() {
      return null;
    },
    classList: {
      add(...names) {
        for (const n of names) if (n) clsSet.add(String(n));
        el.className = [...clsSet].join(' ');
      },
      remove(...names) {
        for (const n of names) clsSet.delete(String(n));
        el.className = [...clsSet].join(' ');
      },
      toggle(name, force) {
        const s = String(name);
        if (force === undefined) {
          if (clsSet.has(s)) clsSet.delete(s);
          else clsSet.add(s);
        } else if (force) {
          clsSet.add(s);
        } else {
          clsSet.delete(s);
        }
        el.className = [...clsSet].join(' ');
        return clsSet.has(s);
      },
      contains(name) {
        return clsSet.has(String(name));
      },
    },
    getContext() {
      return ctx2d || makeCanvasCtx2D();
    },
    appendChild(child) {
      if (child && typeof child === 'object') {
        child.parentNode = el;
        el.children.push(child);
        el.childNodes.push(child);
        if (child.tagName === 'SCRIPT' && child.src && typeof globalThis.__nodeOnAppendScript === 'function') {
          globalThis.__nodeOnAppendScript(child);
        }
      }
      return child;
    },
    insertBefore(child) {
      return el.appendChild(child);
    },
    removeChild(child) {
      el.children = el.children.filter((c) => c !== child);
      el.childNodes = el.childNodes.filter((c) => c !== child);
      return child;
    },
    remove() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() {
      return true;
    },
    setAttribute(k, v) {
      attrs[String(k)] = String(v);
      if (k === 'id') el.id = String(v);
    },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrs, String(k)) ? attrs[String(k)] : null;
    },
    hasAttribute(k) {
      return Object.prototype.hasOwnProperty.call(attrs, String(k));
    },
    removeAttribute(k) {
      delete attrs[String(k)];
    },
    querySelector() {
      return makeElement('div', '', ctx2d);
    },
    querySelectorAll() {
      return [];
    },
    closest() {
      return null;
    },
    getBoundingClientRect() {
      return { left: 0, top: 0, right: 1280, bottom: 720, width: 1280, height: 720 };
    },
    focus() {},
    blur() {},
    select() {},
    click() {
      if (typeof el.onclick === 'function') el.onclick();
    },
    showModal() {},
    close() {},
    cloneNode() {
      return makeElement(tagName, '', ctx2d);
    },
  };
  return el;
}

const SKIP_UI_SCRIPTS = new Set([
  'assistant.js',
  'sim_world.js',
  'patchnotes.js',
  'save_transfer.js',
  'standalone_blacklist.js',
]);

function parseIndexScripts(indexHtml) {
  // Strip HTML comments first so commented-out scripts (e.g. <!-- <script src="assistant.js"> -->) never load!
  const uncommented = indexHtml.replace(/<!--[\s\S]*?-->/g, '');
  const startIdx = uncommented.indexOf('<script src="data.js');
  const bodySlice = startIdx >= 0 ? uncommented.slice(startIdx) : uncommented;
  const re = /<script\b([^>]*)>([\s\S]*?)<\/script>/gi;
  const out = [];
  let m;
  while ((m = re.exec(bodySlice)) !== null) {
    const attr = m[1] || '';
    const inline = m[2] || '';
    const srcM = attr.match(/\bsrc\s*=\s*["']([^"']+)["']/i);
    if (srcM) {
      const cleanSrc = srcM[1].split('?')[0];
      const baseName = cleanSrc.split('/').pop();
      if (SKIP_UI_SCRIPTS.has(cleanSrc) || SKIP_UI_SCRIPTS.has(baseName)) continue;
      out.push({ type: 'file', src: cleanSrc });
    } else if (inline.trim()) {
      out.push({ type: 'inline', code: inline });
    }
  }
  return out;
}

async function initGameContext(clientDir) {
  const headlessHtmlPath = path.join(clientDir, 'headless.html');
  const indexHtmlPath = fs.existsSync(headlessHtmlPath)
    ? headlessHtmlPath
    : path.join(clientDir, 'index.html');
  if (!fs.existsSync(indexHtmlPath)) {
    throw new Error(`headless.html / index.html not found in ${clientDir}`);
  }
  const indexHtml = fs.readFileSync(indexHtmlPath, 'utf8');
  const scripts = parseIndexScripts(indexHtml);

  const Storage = makeStorageClass();
  const localStorage = new Storage();
  const sessionStorage = new Storage();
  const ctx2d = makeCanvasCtx2D();
  const byId = new Map();
  const getEl = (id) => {
    const sid = String(id || '');
    if (!byId.has(sid)) {
      const tag = sid === 'cv' || sid === 'c' ? 'canvas' : 'div';
      byId.set(sid, makeElement(tag, sid, ctx2d));
    }
    return byId.get(sid);
  };

  const headEl = makeElement('head', 'head', ctx2d);
  const bodyEl = makeElement('body', 'body', ctx2d);
  const docEl = makeElement('html', 'html', ctx2d);

  const documentStub = {
    head: headEl,
    body: bodyEl,
    documentElement: docEl,
    readyState: 'complete',
    visibilityState: 'visible',
    hidden: false,
    title: '天堂倖存者',
    cookie: '',
    createElement(tag) {
      return makeElement(tag, '', ctx2d);
    },
    createTextNode(txt) {
      return { nodeType: 3, textContent: String(txt || '') };
    },
    createDocumentFragment() {
      return makeElement('fragment', '', ctx2d);
    },
    getElementById: getEl,
    querySelector(sel) {
      if (typeof sel === 'string' && sel.startsWith('#') && !/[ .>:\[]/.test(sel.slice(1))) {
        return getEl(sel.slice(1));
      }
      return makeElement('div', '', ctx2d);
    },
    querySelectorAll() {
      return [];
    },
    getElementsByTagName() {
      return [];
    },
    addEventListener() {},
    removeEventListener() {},
    write() {},
  };

  class ImageStub {
    constructor() {
      this._src = '';
      this.width = 32;
      this.height = 32;
      this.naturalWidth = 32;
      this.naturalHeight = 32;
      this.complete = true;
      this.onload = null;
      this.onerror = null;
    }
    get src() {
      return this._src;
    }
    set src(v) {
      this._src = String(v || '');
    }
    addEventListener() {}
  }

  class AudioStub {
    constructor() {
      this.volume = 0;
      this.loop = false;
      this.paused = true;
    }
    play() {
      return Promise.resolve();
    }
    pause() {}
    cloneNode() {
      return new AudioStub();
    }
    addEventListener() {}
  }

  class FakeAudioContext {
    createGain() {
      return { gain: { value: 0, setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} };
    }
    createOscillator() {
      return { type: 'sine', frequency: { value: 0, setValueAtTime() {} }, connect() {}, start() {}, stop() {} };
    }
    get destination() {
      return {};
    }
    get currentTime() {
      return 0;
    }
  }

  class FakeXHR {
    open() {}
    setRequestHeader() {}
    send() {
      this.status = 404;
      this.readyState = 4;
      this.responseText = '';
    }
    addEventListener() {}
  }

  const origConsoleError = console.error.bind(console);
  const vmConsole = {
    log() {},
    info() {},
    warn() {},
    debug() {},
    error(...args) {
      process.stderr.write('[VM_ERR] ' + args.map(String).join(' ') + '\n');
    },
  };

  // Run directly in this Worker thread's own isolated V8 globalThis (no vm.createContext proxy deopt!)
  Object.assign(globalThis, {
    Storage,
    localStorage,
    sessionStorage,
    document: documentStub,
    location: {
      search: '?headless=1',
      href: 'http://127.0.0.1/index.html?headless=1',
      pathname: '/index.html',
      protocol: 'http:',
      host: '127.0.0.1',
      hostname: '127.0.0.1',
      origin: 'http://127.0.0.1',
      hash: '',
      reload() {},
      replace() {},
    },
    history: { replaceState() {}, pushState() {} },
    innerWidth: 1280,
    innerHeight: 720,
    devicePixelRatio: 1,
    Image: ImageStub,
    Audio: AudioStub,
    AudioContext: FakeAudioContext,
    webkitAudioContext: FakeAudioContext,
    XMLHttpRequest: FakeXHR,
    WebSocket: class WebSocketStub {
      close() {}
      send() {}
      addEventListener() {}
    },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    fetch: () => Promise.resolve({ ok: false, status: 404, text: async () => '', json: async () => ({}) }),
    requestAnimationFrame: () => 0,
    cancelAnimationFrame: () => {},
    setInterval: () => 0,
    clearInterval: () => {},
    addEventListener() {},
    removeEventListener() {},
    getComputedStyle() {
      return {};
    },
    alert() {},
    confirm() {
      return false;
    },
    prompt() {
      return null;
    },
  });
  Object.defineProperty(globalThis, 'navigator', {
    value: {
      userAgent: 'Mozilla/5.0 (X11; Linux x86_64) NodeHeadless/1.0',
      platform: 'Linux x86_64',
      language: 'zh-TW',
      maxTouchPoints: 0,
    },
    configurable: true,
    writable: true,
  });
  const origSetTimeout = globalThis.setTimeout.bind(globalThis);
  globalThis.setTimeout = (fn, ms, ...args) => {
    if (typeof fn === 'function' && (ms == null || ms <= 250)) {
      const t = origSetTimeout(fn, ms, ...args);
      if (t && typeof t.unref === 'function') t.unref();
      return t;
    }
    return 0;
  };
  globalThis.console = vmConsole;
  globalThis.window = globalThis;
  globalThis.self = globalThis;
  globalThis.parent = globalThis;
  globalThis.top = globalThis;

  const ctx = globalThis;
  const loadedFiles = new Set();
  const runFile = (relPath) => {
    const norm = relPath.replace(/\\/g, '/').replace(/^\/+/, '');
    if (loadedFiles.has(norm)) return;
    const full = path.join(clientDir, norm);
    if (!fs.existsSync(full)) return;
    loadedFiles.add(norm);
    const code = fs.readFileSync(full, 'utf8');
    vm.runInThisContext(code, { filename: norm });
  };
  ctx.__nodeOnAppendScript = (child) => {
    const clean = String(child && child.src ? child.src : '').split('?')[0].split('#')[0].replace(/^\.\//, '');
    if (!clean || /^https?:\/\//i.test(clean)) return;
    runFile(clean);
    if (typeof child.onload === 'function') {
      try { child.onload(); } catch (_) {}
    }
  };

  // Extract map table T & HOOK from the inline script in index.html if present
  let mapLoaderReplaced = false;
  for (const sc of scripts) {
    if (sc.type === 'file') {
      runFile(sc.src);
    } else {
      vm.runInThisContext(sc.code, { filename: 'index.inline.js' });
      if (!mapLoaderReplaced && sc.code.includes('window.ensureMap') && sc.code.includes('var T=')) {
        mapLoaderReplaced = true;
        ctx.__nodeLoadRelScript = runFile;
        vm.runInThisContext(
          `(function(){
            var tMatch = ${JSON.stringify(sc.code)}.match(/var T=(\\{[\\s\\S]*?\\});/);
            var tbl = tMatch ? JSON.parse(tMatch[1]) : {};
            var hMatch = ${JSON.stringify(sc.code)}.match(/var HOOK=(\\{[^\\r\\n]*\\});/);
            var hookTbl = {};
            try { if (hMatch) hookTbl = (0, eval)('(' + hMatch[1] + ')'); } catch(e) {}
            var loadedM = new Set();
            var mKey = function(id){ return ((id>=4201&&id<=4203)||id===4301)?4201:id; };
            window.__mapReady = function(id){ id = mKey(id); return id===0||id===4100||tbl[id]==null||loadedM.has(id); };
            window.ensureMap = function(id, cb){
              id = mKey(id);
              if (!loadedM.has(id) && tbl[id]) {
                for (var i=0;i<tbl[id].length;i++) __nodeLoadRelScript(tbl[id][i]);
                try { if (hookTbl && hookTbl[id]) hookTbl[id](); else if (typeof HOOK !== 'undefined' && HOOK[id]) HOOK[id](); } catch(e) {}
                loadedM.add(id);
              }
              if (cb) cb(true);
            };
          })();`,
          { filename: 'node_map_shim.js' },
        );
      }
    }
  }

  for (let i = 0; i < 40; i++) {
    if (
      ctx.window.__HEADLESS_READY__ === true &&
      ctx.window.__AI_BRIDGE__ &&
      typeof ctx.window.__AI_BRIDGE__.runHeadlessMatch === 'function'
    ) {
      break;
    }
    await new Promise((r) => setImmediate(r));
  }

  if (
    ctx.window.__HEADLESS_READY__ !== true ||
    !ctx.window.__AI_BRIDGE__ ||
    typeof ctx.window.__AI_BRIDGE__.runHeadlessMatch !== 'function'
  ) {
    throw new Error('__HEADLESS_READY__ or __AI_BRIDGE__.runHeadlessMatch failed to initialize in Node vm');
  }
  return ctx;
}

if (!isMainThread) {
  let ctxPromise = initGameContext(workerData.clientDir);
  parentPort.on('message', async (msg) => {
    if (!msg || msg.type === 'close') {
      process.exit(0);
    }
    try {
      const ctx = await ctxPromise;
      const res = await ctx.window.__AI_BRIDGE__.runHeadlessMatch(msg.cfg);
      parentPort.postMessage({ id: msg.id, res: res && typeof res === 'object' ? res : { ok: false, error: 'invalid_result' } });
    } catch (err) {
      parentPort.postMessage({ id: msg.id, res: { ok: false, error: String(err && err.stack ? err.stack : err) } });
    }
  });
} else {
  const argv = process.argv.slice(2);
  let checkDir = '';
  let clientDir = '';
  let workersCount = Math.min(8, Math.max(4, (os.cpus() || []).length || 4));
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--check' && argv[i + 1]) checkDir = argv[++i];
    else if (a === '--client-dir' && argv[i + 1]) clientDir = argv[++i];
    else if (a === '--workers' && argv[i + 1]) workersCount = Math.max(1, parseInt(argv[++i], 10) || workersCount);
  }

  if (checkDir) {
    const ctx = await initGameContext(path.resolve(checkDir));
    console.log(`[NODE_READY] stages=${ctx.STAGES ? ctx.STAGES.length : 0} items=${ctx.ITEMS ? Object.keys(ctx.ITEMS).length : 0}`);
    process.exit(0);
  }

  if (!clientDir) {
    console.error('Missing --client-dir <path> or --check <path>');
    process.exit(2);
  }
  const absClient = path.resolve(clientDir);

  class NodeWorkerPool {
    constructor(dir, nWorkers) {
      this.dir = dir;
      this.nWorkers = nWorkers;
      this.inlineCtxPromise = nWorkers === 1 ? initGameContext(dir) : null;
      this.workers = [];
      this.free = [];
      this.waiters = [];
      this.nextJobId = 1;
      if (nWorkers > 1) {
        for (let i = 0; i < nWorkers; i++) {
          const w = new Worker(__filename, { workerData: { clientDir: dir } });
          this.workers.push(w);
          this.free.push(w);
        }
      }
    }
    acquire() {
      if (this.free.length > 0) return Promise.resolve(this.free.pop());
      return new Promise((res) => this.waiters.push(res));
    }
    release(w) {
      if (this.waiters.length > 0) {
        const res = this.waiters.shift();
        res(w);
      } else {
        this.free.push(w);
      }
    }
    async runOne(cfg) {
      if (this.inlineCtxPromise) {
        try {
          const ctx = await this.inlineCtxPromise;
          const res = await ctx.window.__AI_BRIDGE__.runHeadlessMatch(cfg);
          return res && typeof res === 'object' ? res : { ok: false, error: 'invalid_result' };
        } catch (err) {
          return { ok: false, error: String(err && err.stack ? err.stack : err) };
        }
      }
      const w = await this.acquire();
      return new Promise((resolve) => {
        const jobId = this.nextJobId++;
        const onMsg = (m) => {
          if (!m || m.id !== jobId) return;
          cleanup();
          this.release(w);
          resolve(m.res);
        };
        const onErr = (err) => {
          cleanup();
          this.release(w);
          resolve({ ok: false, error: String(err) });
        };
        const cleanup = () => {
          w.off('message', onMsg);
          w.off('error', onErr);
        };
        w.on('message', onMsg);
        w.on('error', onErr);
        w.postMessage({ id: jobId, cfg });
      });
    }
    async runBatch(cfgs) {
      if (this.inlineCtxPromise) {
        const out = [];
        for (const c of cfgs) out.push(await this.runOne(c));
        return out;
      }
      return Promise.all(cfgs.map((c) => this.runOne(c)));
    }
    async close() {
      await Promise.all(
        this.workers.map((w) => {
          try {
            w.postMessage({ type: 'close' });
          } catch (_) {}
          return w.terminate();
        }),
      );
    }
  }

  const origOutWrite = process.stdout.write.bind(process.stdout);
  const pool = new NodeWorkerPool(absClient, workersCount);
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  origOutWrite(JSON.stringify({ ready: true, workers: workersCount }) + '\n');

  for await (const line of rl) {
    const raw = line.trim();
    if (!raw) continue;
    let req;
    try {
      req = JSON.parse(raw);
    } catch (e) {
      origOutWrite(JSON.stringify({ id: null, error: 'bad_json' }) + '\n');
      continue;
    }
    if (req.cmd === 'close') {
      await pool.close();
      process.exit(0);
    }
    const cfgs = Array.isArray(req.cfgs) ? req.cfgs : [];
    try {
      const results = await pool.runBatch(cfgs);
      origOutWrite(JSON.stringify({ id: req.id, results }) + '\n');
    } catch (err) {
      origOutWrite(JSON.stringify({ id: req.id, error: String(err), results: cfgs.map(() => ({ ok: false, error: String(err) })) }) + '\n');
    }
  }
  await pool.close();
  process.exit(0);
}
