const MISSING_KV_PREFIX = 'miss:';
const _missMemCache = new Set();

function normalizeMissingPath(rawPath) {
  if (!rawPath) return '';
  let p = String(rawPath).split('?')[0].split('#')[0].trim();
  if (/^https?:\/\//i.test(p)) {
    try { p = new URL(p).pathname; } catch (e) {}
  }
  if (!p.startsWith('/')) p = '/' + p;
  if (p.length < 3 || p.length > 260 || p.includes('..')) return '';
  return p;
}

async function recordMissingAsset(kv, rawPath, meta) {
  if (!kv) return false;
  const cleanPath = normalizeMissingPath(rawPath);
  if (!cleanPath) return false;
  const dedupKey = (meta && meta.gfx) ? ('gfx:' + String(meta.gfx)) : cleanPath;
  if (_missMemCache.has(dedupKey)) return false;
  const cache = (typeof caches !== 'undefined' && caches.default) ? caches.default : null;
  const dedupReq = cache ? new Request('https://missing-dedup.local/' + encodeURIComponent(dedupKey)) : null;
  if (cache && dedupReq) {
    try {
      if (await cache.match(dedupReq)) {
        _missMemCache.add(dedupKey);
        return false;
      }
    } catch (e) {}
  }
  const key = MISSING_KV_PREFIX + dedupKey;
  let exists = null;
  try {
    exists = await kv.get(key, 'text');
  } catch (e) {}
  if (exists !== null) {
    _missMemCache.add(dedupKey);
    if (cache && dedupReq) {
      try { await cache.put(dedupReq, new Response('1', { headers: { 'Cache-Control': 'public, max-age=86400' } })); } catch (e) {}
    }
    return false;
  }
  const now = new Date().toISOString();
  const rec = {
    path: cleanPath,
    firstAt: now,
    source: (meta && meta.source) || 'worker_404',
    mapId: (meta && meta.mapId != null) ? meta.mapId : null,
    stage: (meta && meta.stage) || '',
    gfx: (meta && meta.gfx != null) ? meta.gfx : null,
    frame: (meta && meta.frame != null) ? meta.frame : null,
    referer: (meta && meta.referer) || ''
  };
  await kv.put(key, JSON.stringify(rec));
  _missMemCache.add(dedupKey);
  if (cache && dedupReq) {
    try {
      await cache.put(dedupReq, new Response('1', { headers: { 'Cache-Control': 'public, max-age=86400' } }));
    } catch (e) {}
  }
  return true;
}

async function listAllMissingAssets(kv) {
  const keys = [];
  let cursor = undefined;
  do {
    const page = await kv.list({ prefix: MISSING_KV_PREFIX, cursor, limit: 1000 });
    for (const k of page.keys) keys.push(k.name);
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  const items = [];
  for (let i = 0; i < keys.length; i += 25) {
    const batch = keys.slice(i, i + 25);
    const vals = await Promise.all(batch.map(k => kv.get(k, 'json').catch(() => null)));
    for (let j = 0; j < batch.length; j++) {
      items.push(vals[j] || { path: batch[j].slice(MISSING_KV_PREFIX.length), count: 1 });
    }
  }
  items.sort((a, b) => String(b.lastAt || b.firstAt || '').localeCompare(String(a.lastAt || a.firstAt || '')));
  return { keys, items };
}

const GATE_COOKIE_NAME = '__l1s_gate';
const _gateEnc = new TextEncoder();

async function gateSha256Hex(str) {
  const buf = await crypto.subtle.digest('SHA-256', _gateEnc.encode(String(str || '')));
  return Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, '0')).join('');
}

function gateTimingSafeEq(a, b) {
  const ba = _gateEnc.encode(String(a || ''));
  const bb = _gateEnc.encode(String(b || ''));
  const len = Math.max(ba.length, bb.length);
  let diff = ba.length ^ bb.length;
  for (let i = 0; i < len; i++) diff |= (ba[i] || 0) ^ (bb[i] || 0);
  return diff === 0;
}

function gateB64UrlEncode(bytes) {
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function gateB64UrlDecode(str) {
  const pad = str.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((str.length + 3) % 4);
  const bin = atob(pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function parseGateCookies(cookieHeader) {
  const out = Object.create(null);
  if (!cookieHeader) return out;
  for (const part of String(cookieHeader).split(';')) {
    const idx = part.indexOf('=');
    if (idx <= 0) continue;
    const k = part.slice(0, idx).trim();
    const v = part.slice(idx + 1).trim();
    if (k) out[k] = v;
  }
  return out;
}

async function gateHmacKey(secret) {
  return crypto.subtle.importKey('raw', _gateEnc.encode(String(secret)), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
}

async function signGateToken(secret, passVer) {
  const payload = gateB64UrlEncode(_gateEnc.encode(JSON.stringify({
    v: passVer,
    exp: Date.now() + 30 * 24 * 3600 * 1000
  })));
  const key = await gateHmacKey(secret);
  const sig = new Uint8Array(await crypto.subtle.sign('HMAC', key, _gateEnc.encode(payload)));
  return `${payload}.${gateB64UrlEncode(sig)}`;
}

async function verifyGateToken(secret, token, expectedVer) {
  if (!secret || !token || !expectedVer) return false;
  const dot = token.indexOf('.');
  if (dot <= 0) return false;
  const payloadB64 = token.slice(0, dot);
  const sigB64 = token.slice(dot + 1);
  try {
    const key = await gateHmacKey(secret);
    const ok = await crypto.subtle.verify('HMAC', key, gateB64UrlDecode(sigB64), _gateEnc.encode(payloadB64));
    if (!ok) return false;
    const data = JSON.parse(new TextDecoder().decode(gateB64UrlDecode(payloadB64)));
    return Boolean(data && data.v === expectedVer && Number(data.exp || 0) > Date.now());
  } catch (e) {
    return false;
  }
}

function isGateIpAllowed(request, url, env) {
  const clientIp = String(request.headers.get('CF-Connecting-IP') || '').trim();
  if (!clientIp && (url.hostname === '127.0.0.1' || url.hostname === 'localhost')) return true;
  if (!clientIp) return false;
  const rawList = String((env && env.ALLOWED_IPS) || '').trim();
  if (!rawList) return false;
  const allowed = rawList.split(/[\s,;]+/).map(s => s.trim()).filter(Boolean);
  return allowed.includes(clientIp);
}

async function getGateStatus(request, url, env) {
  if (isGateIpAllowed(request, url, env)) return { ok: true, by: 'ip' };
  const sitePass = String((env && env.SITE_PASS) || '').trim();
  const sitePassHash = String((env && env.SITE_PASS_HASH) || '').trim().toLowerCase();
  const hasPass = Boolean(sitePass || sitePassHash);
  if (!hasPass) return { ok: false, hasPass: false };
  const gateSecret = String((env && (env.GATE_SECRET || env.SITE_PASS || env.SITE_PASS_HASH || env.SUPABASE_SERVICE_KEY)) || '');
  const passVer = (await gateSha256Hex(sitePass || sitePassHash)).slice(0, 12);
  const cookies = parseGateCookies(request.headers.get('Cookie'));
  const token = cookies[GATE_COOKIE_NAME] || '';
  if (await verifyGateToken(gateSecret, token, passVer)) {
    return { ok: true, by: 'cookie', hasPass: true, gateSecret, passVer };
  }
  return { ok: false, hasPass: true, sitePass, sitePassHash, gateSecret, passVer };
}

function safeGateRedirect(rawTarget) {
  const s = String(rawTarget || '/').trim();
  if (!s.startsWith('/') || s.startsWith('//') || s.startsWith('/__gate')) return '/';
  return s;
}

function renderGateClosedHtml({ hasPass, errorMsg = '', nextPath = '/' }) {
  const safeNext = safeGateRedirect(nextPath).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
  const errHtml = errorMsg ? `<p class="err">${errorMsg}</p>` : '';
  const formHtml = hasPass
    ? `<form method="post" action="/__gate" class="gate-form">
        <input type="hidden" name="next" value="${safeNext}">
        <label for="gate-pass">管理員通行密碼</label>
        <input id="gate-pass" name="pass" type="password" autocomplete="current-password" required autofocus placeholder="請輸入通行密碼">
        <button type="submit">驗證進入</button>
      </form>`
    : '<p class="muted">本系統目前已關閉對外開放，僅限授權管理員使用。</p>';
  const html = `<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>系統未對外開放</title>
<style>
  :root{color-scheme:dark;--bg:#0b0f17;--card:#141b26;--bd:#283548;--tx:#e8edf5;--mu:#94a3b8;--ac:#f59e0b;--er:#f87171}
  *{box-sizing:border-box}
  body{margin:0;min-height:100dvh;display:grid;place-items:center;padding:20px;background:var(--bg);color:var(--tx);font-family:"Microsoft JhengHei",system-ui,-apple-system,sans-serif}
  main{width:min(400px,100%);background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:24px;box-shadow:0 18px 48px rgba(0,0,0,.55)}
  h1{margin:0 0 8px;font-size:1.25rem;color:var(--ac)}
  p{margin:0 0 14px;line-height:1.55;font-size:.94rem}
  .muted{color:var(--mu)}
  .err{color:var(--er);font-weight:700}
  .gate-form{display:grid;gap:10px}
  label{font-size:.86rem;color:var(--mu)}
  input[type=password]{width:100%;padding:10px 12px;border-radius:8px;border:1px solid var(--bd);background:var(--bg);color:var(--tx);font-size:1rem}
  button{padding:10px 14px;border-radius:8px;border:0;background:var(--ac);color:#111;font-weight:700;font-size:.95rem;cursor:pointer}
</style>
</head>
<body>
  <main>
    <h1>私人系統 · 未對外開放</h1>
    <p class="muted">目前不開放外部玩家連線。</p>
    ${errHtml}
    ${formHtml}
  </main>
</body>
</html>`;
  return new Response(html, {
    status: 403,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Robots-Tag': 'noindex, nofollow'
    }
  });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    // -2. 整站對外封閉閘門（預設 Fail-Closed：僅允許 ALLOWED_IPS 白名單或通過 SITE_PASS 驗證的瀏覽器）
    if (url.pathname === '/__gate/logout') {
      const secureFlag = url.protocol === 'https:' ? '; Secure' : '';
      return new Response(null, {
        status: 303,
        headers: {
          'Location': '/',
          'Set-Cookie': `${GATE_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax${secureFlag}`,
          'Cache-Control': 'no-store'
        }
      });
    }

    if (url.pathname === '/__gate' && request.method === 'POST') {
      const gatePre = await getGateStatus(request, url, env);
      if (!gatePre.hasPass && !gatePre.ok) {
        return renderGateClosedHtml({ hasPass: false });
      }
      let inputPass = '';
      let nextPath = '/';
      try {
        const ct = (request.headers.get('content-type') || '').toLowerCase();
        if (ct.includes('application/json')) {
          const j = await request.json();
          inputPass = String((j && j.pass) || '');
          nextPath = safeGateRedirect(j && j.next);
        } else {
          const fd = await request.formData();
          inputPass = String(fd.get('pass') || '');
          nextPath = safeGateRedirect(fd.get('next'));
        }
      } catch (e) {}
      const sp = String((env && env.SITE_PASS) || '').trim();
      const sph = String((env && env.SITE_PASS_HASH) || '').trim().toLowerCase();
      let matched = false;
      if (sp) matched = gateTimingSafeEq(inputPass, sp);
      else if (sph) matched = gateTimingSafeEq(await gateSha256Hex(inputPass), sph);
      if (!matched) {
        return renderGateClosedHtml({ hasPass: Boolean(sp || sph), errorMsg: '密碼錯誤，無法進入。', nextPath });
      }
      const gateSecret = String((env && (env.GATE_SECRET || env.SITE_PASS || env.SITE_PASS_HASH || env.SUPABASE_SERVICE_KEY)) || '');
      const passVer = (await gateSha256Hex(sp || sph)).slice(0, 12);
      const token = await signGateToken(gateSecret, passVer);
      const secureFlag = url.protocol === 'https:' ? '; Secure' : '';
      return new Response(null, {
        status: 303,
        headers: {
          'Location': nextPath,
          'Set-Cookie': `${GATE_COOKIE_NAME}=${token}; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax${secureFlag}`,
          'Cache-Control': 'no-store'
        }
      });
    }

    const gate = await getGateStatus(request, url, env);
    if (!gate.ok) {
      if (url.pathname.startsWith('/api/')) {
        return new Response(JSON.stringify({ ok: false, error: '本系統目前未對外開放' }), {
          status: 403,
          headers: {
            'Content-Type': 'application/json; charset=utf-8',
            'Cache-Control': 'no-store',
            'X-Robots-Tag': 'noindex, nofollow'
          }
        });
      }
      return renderGateClosedHtml({ hasPass: gate.hasPass, nextPath: url.pathname + url.search });
    }

    // 處理 CORS 預檢請求
    if (request.method === 'OPTIONS') {
      return new Response(null, {
        headers: {
          'Access-Control-Allow-Origin': '*',
          'Access-Control-Allow-Methods': 'GET, HEAD, POST, PUT, DELETE, OPTIONS',
          'Access-Control-Allow-Headers': '*'
        }
      });
    }

    // -1. AI 專用帳號登入與 Supabase 雲端存檔／戰報同步 API（僅於 ?ai=1 且輸入指定 AI 帳號時觸發）
    if (url.pathname.startsWith('/api/ai/')) {
      const AI_ACCT_HASHES = [
        'b0dd22d63367566d627e54d28031453cc19558239fc419e869f513efd6f8653c',
        '16e236299198b153d69166ff20c8014b0839b29121bb223aebef96ebb17be858',
        '5512473c10d8f7b5d18f49302f480746b503f2c65bd6ddc07fb441fe2154e14e',
        '3560164f9c5e089c12efc06f04ba38535f38d8990c64ef34cfb7e53e059b25c2',
        '07669f147274fc35e1340158845875a8f788901d5d879080f122f6c4e0073c70',
        '1396778741bbfadbc65f5d09ac5d094c6967626ed9a8f0be8559a34d7f8fd9b9',
        '862ecf48c8b11b3597823fb15fb876eed99b3ab2b163bd5e8e3d8fd3cf498e2f'
      ];
      const AI_PASS_HASH = '0ec0721d71a7ce1021615bf7de2fccb4b94ed6d0434bf8a3b93c1ae2357ef2c5';
      const AI_PASS_SALT = ':qkqk_ai_v1';
      const AI_CORS = {
        'Content-Type': 'application/json; charset=utf-8',
        'Access-Control-Allow-Origin': '*',
        'Cache-Control': 'no-store'
      };
      const aiJson = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: AI_CORS });
      const enc = new TextEncoder();
      const sha256Hex = async (str) => {
        const buf = await crypto.subtle.digest('SHA-256', enc.encode(String(str)));
        return Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, '0')).join('');
      };
      const timingSafeEq = (a, b) => {
        const ba = enc.encode(String(a));
        const bb = enc.encode(String(b));
        const len = Math.max(ba.length, bb.length);
        let diff = ba.length ^ bb.length;
        for (let i = 0; i < len; i++) diff |= (ba[i] || 0) ^ (bb[i] || 0);
        return diff === 0;
      };
      const toB64Url = (bytes) => {
        let bin = '';
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
      };
      const fromB64Url = (str) => {
        const pad = str.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((str.length + 3) % 4);
        const bin = atob(pad);
        const out = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
        return out;
      };
      const getTokenKey = async () => {
        const secret = String(env.AI_TOKEN_SECRET || env.SUPABASE_SERVICE_KEY || AI_PASS_HASH);
        return crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
      };
      const signAiToken = async (acct) => {
        const payload = toB64Url(enc.encode(JSON.stringify({ acct, exp: Date.now() + 7 * 24 * 3600 * 1000 })));
        const key = await getTokenKey();
        const sig = new Uint8Array(await crypto.subtle.sign('HMAC', key, enc.encode(payload)));
        return `${payload}.${toB64Url(sig)}`;
      };
      const checkAccountMatch = async (username) => {
        if (!username) return false;
        const envAccts = env.AI_ACCOUNT ? String(env.AI_ACCOUNT).split(',').map(s => s.trim()).filter(Boolean) : null;
        if (envAccts && envAccts.length) {
          let hit = 0;
          for (const a of envAccts) hit |= timingSafeEq(username, a) ? 1 : 0;
          return hit === 1;
        }
        const h = await sha256Hex(username);
        let hit = 0;
        for (const ah of AI_ACCT_HASHES) hit |= timingSafeEq(h, ah) ? 1 : 0;
        return hit === 1;
      };
      const checkCreds = async (username, password) => {
        const acctMatched = await checkAccountMatch(username);
        if (!acctMatched) return { acctMatched: false, passMatched: false };
        if (!password) return { acctMatched: true, passMatched: false };
        const passMatched = env.AI_PASSWORD
          ? timingSafeEq(password, String(env.AI_PASSWORD))
          : timingSafeEq(await sha256Hex(String(password) + AI_PASS_SALT), AI_PASS_HASH);
        return { acctMatched: true, passMatched };
      };
      const verifyBearer = async () => {
        const auth = request.headers.get('Authorization') || '';
        if (!auth.startsWith('Bearer ')) return null;
        const token = auth.slice(7).trim();
        const dot = token.indexOf('.');
        if (dot <= 0) return null;
        const payloadB64 = token.slice(0, dot);
        const sigB64 = token.slice(dot + 1);
        try {
          const key = await getTokenKey();
          const ok = await crypto.subtle.verify('HMAC', key, fromB64Url(sigB64), enc.encode(payloadB64));
          if (!ok) return null;
          const data = JSON.parse(new TextDecoder().decode(fromB64Url(payloadB64)));
          if (!data || !data.acct || !data.exp || data.exp < Date.now()) return null;
          if (!(await checkAccountMatch(data.acct))) return null;
          return String(data.acct);
        } catch (e) {
          return null;
        }
      };
      const sbReady = () => Boolean(env.SUPABASE_URL && env.SUPABASE_SERVICE_KEY);
      const sbFetch = async (path, init = {}) => {
        if (!sbReady()) return { ok: false, status: 503, error: 'Supabase env not configured' };
        const base = String(env.SUPABASE_URL).replace(/(\/rest\/v1)?\/+$/, '');
        const key = String(env.SUPABASE_SERVICE_KEY).trim();
        const baseHeaders = {
          'apikey': key,
          'Content-Type': 'application/json'
        };
        if (!key.startsWith('sb_secret_')) {
          baseHeaders['Authorization'] = `Bearer ${key}`;
        }
        const headers = Object.assign(baseHeaders, init.headers || {});
        const resp = await fetch(`${base}/rest/v1/${path}`, { ...init, headers });
        const text = await resp.text();
        let json = null;
        try { json = text ? JSON.parse(text) : null; } catch (e) { }
        return { ok: resp.ok, status: resp.status, data: json, raw: text };
      };

      if (url.pathname === '/api/ai/login' && request.method === 'POST') {
        let body;
        try { body = await request.json(); } catch (e) { return aiJson({ ok: false, error: 'Invalid JSON' }, 400); }
        const username = String((body && body.username) || '');
        const password = String((body && body.password) || '');
        const { acctMatched, passMatched } = await checkCreds(username, password);
        if (!acctMatched) return aiJson({ ok: true, matched: false });
        if (!passMatched) return aiJson({ ok: false, matched: true, error: '密碼錯誤，請重新輸入。' }, 401);
        const token = await signAiToken(username);
        let save = null;
        let syncError = null;
        if (sbReady()) {
          const r = await sbFetch(`ai_saves?account=eq.${encodeURIComponent(username)}&select=account,char_name,cls,perm_level,gold,save_blob,updated_at&limit=1`);
          if (r.ok && Array.isArray(r.data)) save = r.data[0] || null;
          else if (!r.ok) syncError = `Supabase ${r.status}`;
        }
        return aiJson({ ok: true, matched: true, token, supabaseConfigured: sbReady(), save, syncError });
      }

      if (url.pathname === '/api/ai/save' && request.method === 'GET') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        const r = await sbFetch(`ai_saves?account=eq.${encodeURIComponent(acct)}&select=account,char_name,cls,perm_level,gold,save_blob,updated_at&limit=1`);
        if (!r.ok) return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        return aiJson({ ok: true, account: acct, save: Array.isArray(r.data) ? (r.data[0] || null) : null });
      }

      if (url.pathname === '/api/ai/save' && request.method === 'POST') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        let body;
        try { body = await request.json(); } catch (e) { return aiJson({ ok: false, error: 'Invalid JSON' }, 400); }
        if (!body || typeof body.saveBlob !== 'object' || !body.saveBlob) {
          return aiJson({ ok: false, error: 'Missing saveBlob' }, 400);
        }
        const row = {
          account: acct,
          char_name: body.charName ? String(body.charName).slice(0, 64) : null,
          cls: body.cls ? String(body.cls).slice(0, 32) : null,
          perm_level: Number.isFinite(Number(body.permLevel)) ? Math.floor(Number(body.permLevel)) : null,
          gold: Number.isFinite(Number(body.gold)) ? Math.floor(Number(body.gold)) : null,
          save_blob: body.saveBlob,
          updated_at: new Date().toISOString()
        };
        const r = await sbFetch('ai_saves?on_conflict=account', {
          method: 'POST',
          headers: { 'Prefer': 'resolution=merge-duplicates,return=minimal' },
          body: JSON.stringify(row)
        });
        if (!r.ok) return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        return aiJson({ ok: true });
      }

      if (url.pathname === '/api/ai/run' && request.method === 'POST') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        let b;
        try { b = await request.json(); } catch (e) { return aiJson({ ok: false, error: 'Invalid JSON' }, 400); }
        const nInt = (v, d = null) => Number.isFinite(Number(v)) ? Math.round(Number(v)) : d;
        const nStr = (v, max = 120) => (v == null ? null : String(v).slice(0, max));
        const row = {
          account: acct,
          char_name: nStr(b.charName, 64),
          cls: nStr(b.cls, 32),
          route: nStr(b.route, 120),
          map: nStr(b.map, 120),
          difficulty: nStr(b.difficulty, 32),
          result: nStr(b.result, 32),
          death_reason: nStr(b.deathReason, 160),
          time_sec: nInt(b.timeSec, 0),
          battle_lv: nInt(b.battleLv, 0),
          perm_lv_before: nInt(b.permLvBefore, null),
          perm_lv_after: nInt(b.permLvAfter, null),
          pxp: b.pxp != null ? nInt(b.pxp, null) : null,
          kills: nInt(b.kills, 0),
          elite_kills: nInt(b.eliteKills, 0),
          boss_kills: nInt(b.bossKills, 0),
          gold_gain: nInt(b.goldGain, 0),
          dps_avg: nInt(b.dpsAvg, 0),
          dodge: nInt(b.dodge, 0),
          hp_in: nInt(b.hpIn, 0),
          shield_in: nInt(b.shieldIn, 0),
          hp_healed: nInt(b.hpHealed, 0),
          pots_used: nInt(b.potsUsed, 0),
          revive_used: Boolean(b.reviveUsed),
          ai_level: nInt(b.aiLevel, null),
          ai_mode: nStr(b.aiMode, 32),
          build_preset: nStr(b.buildPreset, 32),
          top_skills: Array.isArray(b.topSkills) ? b.topSkills.slice(0, 10) : null,
          hurt_by: (b.hurtBy && typeof b.hurtBy === 'object') ? b.hurtBy : null,
          picked_cards: Array.isArray(b.pickedCards) ? b.pickedCards.slice(0, 30) : null,
          drops: (b.drops && typeof b.drops === 'object') ? b.drops : null,
          boss_splits: Array.isArray(b.bossSplits) ? b.bossSplits.slice(0, 10) : null,
          hp_min: b.hpMin != null ? nInt(b.hpMin, null) : null,
          shield_min: b.shieldMin != null ? nInt(b.shieldMin, null) : null,
          dodge_eva: b.dodgeEva != null ? nInt(b.dodgeEva, null) : null,
          dodge_blk: b.dodgeBlk != null ? nInt(b.dodgeBlk, null) : null,
          dodge_zone: b.dodgeZone != null ? nInt(b.dodgeZone, null) : null,
          auto_pot_pct: b.autoPotPct != null ? nInt(b.autoPotPct, null) : null,
          pots_left: b.potsLeft != null ? nInt(b.potsLeft, null) : null,
          revive_at_sec: b.reviveAtSec != null ? nInt(b.reviveAtSec, null) : null,
          ult_mode: nStr(b.ultMode, 24),
          is_resumed: Boolean(b.isResumed),
          game_ver: nStr(b.gameVer, 64),
          last_hits: Array.isArray(b.lastHits) ? b.lastHits.slice(-5) : null,
          build_snapshot: (b.buildSnapshot && typeof b.buildSnapshot === 'object') ? b.buildSnapshot : null
        };
        const r = await sbFetch('ai_runs', {
          method: 'POST',
          headers: { 'Prefer': 'return=minimal' },
          body: JSON.stringify(row)
        });
        if (!r.ok) return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        return aiJson({ ok: true });
      }

      if (url.pathname === '/api/ai/runs' && request.method === 'GET') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        const limit = Math.min(100, Math.max(1, parseInt(url.searchParams.get('limit') || '20', 10) || 20));
        const r = await sbFetch(`ai_runs?account=eq.${encodeURIComponent(acct)}&order=created_at.desc&limit=${limit}`);
        if (!r.ok) return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        return aiJson({ ok: true, runs: Array.isArray(r.data) ? r.data : [] });
      }

      if (url.pathname === '/api/ai/sim-claims' && request.method === 'GET') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        const fetchAllPending = async () => {
          const all = [];
          let lastId = 0;
          for (let page = 0; page < 20; page++) {
            const q = `sim_trades?status=eq.pending&select=id,direction,npc_id,listing_id,price&order=id.asc&limit=1000${lastId > 0 ? `&id=gt.${lastId}` : ''}`;
            const r = await sbFetch(q);
            if (!r.ok) return { ok: false, status: r.status, raw: r.raw, data: all };
            const rows = Array.isArray(r.data) ? r.data : [];
            if (!rows.length) break;
            for (const row of rows) all.push(row);
            const maxId = rows.reduce((mx, row) => Math.max(mx, Number(row && row.id) || 0), 0);
            if (rows.length < 1000 || maxId <= lastId) break;
            lastId = maxId;
          }
          return { ok: true, status: 200, raw: '', data: all };
        };
        const [pendR, appR] = await Promise.all([
          fetchAllPending(),
          sbFetch('sim_trades?direction=eq.buy_from_npc&status=eq.applied&select=listing_id&order=id.desc&limit=300')
        ]);
        if (!pendR.ok) {
          if (pendR.status === 404 || (pendR.raw && pendR.raw.includes('sim_trades'))) {
            return aiJson({ ok: true, tableReady: false, claimedListingIds: [], npcSpent: {} });
          }
          return aiJson({ ok: false, error: pendR.raw || `Supabase ${pendR.status}` }, pendR.status);
        }
        const claimed = new Set();
        const npcSpent = {};
        for (const row of (Array.isArray(pendR.data) ? pendR.data : [])) {
          if (row.direction === 'buy_from_npc' && row.listing_id) claimed.add(String(row.listing_id));
          if (row.direction === 'sell_to_npc' && row.npc_id) {
            npcSpent[row.npc_id] = (npcSpent[row.npc_id] || 0) + Math.max(0, Number(row.price || 0));
          }
        }
        for (const row of (appR.ok && Array.isArray(appR.data) ? appR.data : [])) {
          if (row && row.listing_id) claimed.add(String(row.listing_id));
        }
        return aiJson({ ok: true, tableReady: true, claimedListingIds: Array.from(claimed), npcSpent });
      }

      if (url.pathname === '/api/ai/sim-buy' && request.method === 'POST') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        let b;
        try { b = await request.json(); } catch (e) { return aiJson({ ok: false, error: 'Invalid JSON' }, 400); }
        const npcId = b && b.npcId ? String(b.npcId).slice(0, 64) : '';
        const listingId = b && b.listingId ? String(b.listingId).slice(0, 96) : '';
        const price = Math.round(Number(b && b.price));
        const qty = Math.max(1, Math.round(Number((b && b.qty) || 1)));
        if (!npcId || !listingId || !Number.isFinite(price) || price <= 0) {
          return aiJson({ ok: false, error: 'Missing trade fields' }, 400);
        }
        const row = {
          direction: 'buy_from_npc',
          status: 'pending',
          ai_account: acct,
          ai_char_name: b.charName ? String(b.charName).slice(0, 64) : acct,
          npc_id: npcId,
          npc_name: b.npcName ? String(b.npcName).slice(0, 64) : null,
          listing_id: listingId,
          item_id: Number.isFinite(Number(b.itemId)) ? Math.round(Number(b.itemId)) : null,
          mcard_id: b.mcardId != null ? String(b.mcardId).slice(0, 32) : null,
          mcard_star: Number.isFinite(Number(b.mcardStar)) ? Math.round(Number(b.mcardStar)) : null,
          ench: Math.max(0, Math.round(Number(b.ench || 0))),
          qty,
          price,
          aff: (b.aff && typeof b.aff === 'object') ? b.aff : null,
          wx: (b.wx && typeof b.wx === 'object') ? b.wx : null,
          ref_price: (Number.isFinite(Number(b.refPrice)) && Number(b.refPrice) > 0) ? Math.round(Number(b.refPrice)) : null,
          npc_tier: b.npcTier ? String(b.npcTier).slice(0, 24) : null,
          item_kind: b.itemKind ? String(b.itemKind).slice(0, 24) : null,
          world_ver: b.worldVer ? String(b.worldVer).slice(0, 64) : null
        };
        const r = await sbFetch('sim_trades', {
          method: 'POST',
          headers: { 'Prefer': 'return=representation' },
          body: JSON.stringify(row)
        });
        if (!r.ok) {
          const isDup = r.status === 409 || (r.raw && r.raw.includes('23505'));
          if (isDup) {
            return aiJson({ ok: false, conflict: true, error: '這件物品剛剛被其他雲端角色買走了！' }, 409);
          }
          return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        }
        return aiJson({ ok: true, id: Array.isArray(r.data) && r.data[0] ? r.data[0].id : null });
      }

      if (url.pathname === '/api/ai/sim-sell' && request.method === 'POST') {
        const acct = await verifyBearer();
        if (!acct) return aiJson({ ok: false, error: 'Unauthorized' }, 401);
        if (!sbReady()) return aiJson({ ok: false, error: 'Supabase env not configured' }, 503);
        let b;
        try { b = await request.json(); } catch (e) { return aiJson({ ok: false, error: 'Invalid JSON' }, 400); }
        const list = Array.isArray(b && b.trades) ? b.trades.slice(0, 60) : (b && b.npcId ? [b] : []);
        if (!list.length) return aiJson({ ok: false, error: 'Empty trades' }, 400);
        const rows = [];
        for (const t of list) {
          const npcId = t && t.npcId ? String(t.npcId).slice(0, 64) : '';
          const itemId = Math.round(Number(t && t.itemId));
          const price = Math.round(Number(t && t.price));
          const qty = Math.max(1, Math.round(Number((t && t.qty) || 1)));
          if (!npcId || !Number.isFinite(itemId) || itemId <= 0 || !Number.isFinite(price) || price <= 0) {
            return aiJson({ ok: false, error: 'Invalid sell trade item' }, 400);
          }
          rows.push({
            direction: 'sell_to_npc',
            status: 'pending',
            ai_account: acct,
            ai_char_name: (t.charName || (b && b.charName)) ? String(t.charName || b.charName).slice(0, 64) : acct,
            npc_id: npcId,
            npc_name: t.npcName ? String(t.npcName).slice(0, 64) : null,
            listing_id: null,
            item_id: itemId,
            mcard_id: null,
            mcard_star: null,
            ench: Math.max(0, Math.round(Number(t.ench || 0))),
            qty,
            price,
            aff: (t.aff && typeof t.aff === 'object') ? t.aff : null,
            wx: (t.wx && typeof t.wx === 'object') ? t.wx : null,
            ref_price: (Number.isFinite(Number(t.refPrice)) && Number(t.refPrice) > 0) ? Math.round(Number(t.refPrice)) : null,
            npc_tier: t.npcTier ? String(t.npcTier).slice(0, 24) : null,
            item_kind: t.itemKind ? String(t.itemKind).slice(0, 24) : null,
            world_ver: (t.worldVer || (b && b.worldVer)) ? String(t.worldVer || b.worldVer).slice(0, 64) : null
          });
        }
        const r = await sbFetch('sim_trades', {
          method: 'POST',
          headers: { 'Prefer': 'return=minimal' },
          body: JSON.stringify(rows)
        });
        if (!r.ok) return aiJson({ ok: false, error: r.raw || `Supabase ${r.status}` }, r.status);
        return aiJson({ ok: true, count: rows.length });
      }

      return aiJson({ ok: false, error: 'Not found' }, 404);
    }

    // 0. 缺圖回報／查詢／清除 API（需於 Pages 設定 KV Binding: MISSING_ASSETS_KV）
    if (url.pathname === '/api/missing-assets' || url.pathname === '/api/missing-assets/clear') {
      const kv = env && env.MISSING_ASSETS_KV;
      const cors = { 'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' };
      if (!kv) {
        return new Response(JSON.stringify({ ok: false, bound: false, error: '尚未綁定 KV Namespace: MISSING_ASSETS_KV', items: [] }), { status: 200, headers: cors });
      }
      if (url.pathname === '/api/missing-assets/clear' || request.method === 'DELETE' || (request.method === 'GET' && url.searchParams.get('clear') === '1')) {
        const { keys } = await listAllMissingAssets(kv);
        for (let i = 0; i < keys.length; i += 25) {
          await Promise.all(keys.slice(i, i + 25).map(k => kv.delete(k)));
        }
        return new Response(JSON.stringify({ ok: true, cleared: keys.length }), { headers: cors });
      }
      if (request.method === 'POST') {
        try {
          const data = await request.json();
          const list = Array.isArray(data && data.items) ? data.items : [data];
          for (const entry of list.slice(0, 20)) {
            if (!entry || !entry.path) continue;
            const p = recordMissingAsset(kv, entry.path, {
              source: entry.source || 'client',
              mapId: entry.mapId,
              stage: entry.stage || '',
              gfx: entry.gfx,
              frame: entry.frame,
              referer: request.headers.get('referer') || ''
            });
            if (ctx && ctx.waitUntil) ctx.waitUntil(p);
            else await p;
          }
          return new Response(JSON.stringify({ ok: true, bound: true }), { headers: cors });
        } catch (err) {
          return new Response(JSON.stringify({ ok: false, error: err.message }), { status: 400, headers: cors });
        }
      }
      if (request.method === 'GET') {
        const { items } = await listAllMissingAssets(kv);
        if (url.searchParams.get('format') === 'txt') {
          const lines = items.map(x => `${x.path}${x.stage ? `  # ${x.stage}(map:${x.mapId ?? ''})` : ''}`).join('\n');
          return new Response(lines, { headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' } });
        }
        return new Response(JSON.stringify({ ok: true, bound: true, count: items.length, items }, null, 2), { headers: cors });
      }
    }

    // 1. 轉移碼同網域邊緣代理 (使用 paste.rs + dpaste.org，不封鎖 Cloudflare 機房 IP)
    if (url.pathname === '/api/transfer') {
      if (request.method === 'POST') {
        try {
          const body = await request.text();
          if (!body || body.length < 5) {
            return new Response(JSON.stringify({ ok: false, error: '存檔內容不可為空' }), {
              status: 400,
              headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
            });
          }

          let code = null;
          const errors = [];

          // 方案 1: paste.rs
          try {
            const res1 = await fetch('https://paste.rs', {
              method: 'POST',
              body: body,
              headers: {
                'Content-Type': 'text/plain; charset=utf-8',
                'User-Agent': 'curl/7.88.1'
              }
            });
            if (res1.ok) {
              const text1 = (await res1.text()).trim();
              const slug = text1.replace(/\/+$/, '').split('/').pop().trim();
              if (slug && /^[a-zA-Z0-9_-]{3,32}$/.test(slug)) {
                code = slug;
              } else {
                errors.push('paste.rs 格式異常: ' + text1.slice(0, 60));
              }
            } else {
              errors.push('paste.rs HTTP ' + res1.status);
            }
          } catch (e1) {
            errors.push('paste.rs ' + e1.message);
          }

          // 方案 2: dpaste.org 備援 (保留 7 天)
          if (!code) {
            try {
              const params = new URLSearchParams();
              params.append('content', body);
              params.append('expiry_days', '7');
              params.append('syntax', 'json');
              const res2 = await fetch('https://dpaste.org/api/', {
                method: 'POST',
                body: params.toString(),
                headers: {
                  'Content-Type': 'application/x-www-form-urlencoded',
                  'User-Agent': 'curl/7.88.1'
                }
              });
              if (res2.ok) {
                const text2 = (await res2.text()).trim().replace(/^"|"$/g, '');
                const slug = text2.replace(/\/+$/, '').split('/').pop().trim();
                if (slug && /^[a-zA-Z0-9_-]{3,32}$/.test(slug)) {
                  code = slug;
                } else {
                  errors.push('dpaste 格式異常: ' + text2.slice(0, 60));
                }
              } else {
                errors.push('dpaste HTTP ' + res2.status);
              }
            } catch (e2) {
              errors.push('dpaste ' + e2.message);
            }
          }

          if (code) {
            return new Response(JSON.stringify({ ok: true, code: code }), {
              headers: {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
              }
            });
          }

          return new Response(JSON.stringify({ ok: false, error: errors.join('; ') || '上游服務無法連線' }), {
            status: 500,
            headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
          });
        } catch (err) {
          return new Response(JSON.stringify({ ok: false, error: err.message }), {
            status: 500,
            headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
          });
        }
      } else if (request.method === 'GET') {
        const code = (url.searchParams.get('code') || '').trim();
        if (!code || !/^[a-zA-Z0-9_-]{3,32}$/.test(code)) {
          return new Response(JSON.stringify({ ok: false, error: '請輸入有效的轉移代碼' }), {
            status: 400,
            headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
          });
        }

        // 依序嘗試讀取：paste.rs -> dpaste.org -> litter.catbox.moe
        try {
          const r1 = await fetch(`https://paste.rs/${code}`, {
            headers: { 'User-Agent': 'curl/7.88.1' }
          });
          if (r1.ok) {
            const data1 = JSON.parse(await r1.text());
            return new Response(JSON.stringify({ ok: true, data: data1 }), {
              headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
            });
          }
        } catch (e1) {}

        try {
          const r2 = await fetch(`https://dpaste.org/${code}/raw`, {
            headers: { 'User-Agent': 'curl/7.88.1' }
          });
          if (r2.ok) {
            const data2 = JSON.parse(await r2.text());
            return new Response(JSON.stringify({ ok: true, data: data2 }), {
              headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
            });
          }
        } catch (e2) {}

        try {
          const r3 = await fetch(`https://litter.catbox.moe/${code.toLowerCase()}.json`, {
            headers: { 'User-Agent': 'Mozilla/5.0' }
          });
          if (r3.ok) {
            const data3 = await r3.json();
            return new Response(JSON.stringify({ ok: true, data: data3 }), {
              headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
            });
          }
        } catch (e3) {}

        return new Response(JSON.stringify({ ok: false, error: '代碼不存在或已過期，請確認大小寫或改用檔案匯入' }), {
          status: 404,
          headers: { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' }
        });
      }
    }

    // 2. 靜態資源、地圖與貼圖（僅提供站內本地檔案並設定長快取；本地缺檔時嚴禁連線原網站，直接記錄警告並回傳 404 破圖）
    const isResource = url.pathname.startsWith('/assets/') ||
                       url.pathname.startsWith('/maps/') ||
                       /\.(png|webp|jpe?g|gif|svg|ico|mp3|ogg|wav|woff2?)$/i.test(url.pathname);

    if (isResource) {
      const ccVal = 'public, max-age=2592000';
      const cache = (typeof caches !== 'undefined' && caches.default) ? caches.default : null;
      const canCache = cache && (request.method === 'GET' || request.method === 'HEAD');

      if (canCache) {
        const hit = await cache.match(request);
        if (hit) return hit;
      }

      const localRes = await env.ASSETS.fetch(request);
      const ct = (localRes.headers.get('content-type') || '').toLowerCase();

      if (localRes.ok && !ct.includes('text/html')) {
        const headers = new Headers(localRes.headers);
        headers.set('Access-Control-Allow-Origin', '*');
        headers.set('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS');
        headers.set('Cache-Control', ccVal);
        headers.delete('Pragma');
        headers.delete('Expires');
        const out = new Response(localRes.body, {
          status: localRes.status,
          headers: headers
        });
        if (cache && request.method === 'GET' && ctx && ctx.waitUntil) {
          ctx.waitUntil(cache.put(request, out.clone()));
        }
        return out;
      }

      console.warn('[缺檔警告] 本地找不到資源:', url.pathname);
      if (env && env.MISSING_ASSETS_KV) {
        const pMiss = recordMissingAsset(env.MISSING_ASSETS_KV, url.pathname, {
          source: 'worker_404',
          referer: request.headers.get('referer') || ''
        });
        if (ctx && ctx.waitUntil) ctx.waitUntil(pMiss);
        else await pMiss;
      }
      return new Response('Not Found', {
        status: 404,
        headers: {
          'Content-Type': 'text/plain; charset=utf-8',
          'Access-Control-Allow-Origin': '*',
          'Cache-Control': 'no-store',
          'X-Missing-Asset': '1'
        }
      });
    }

    return env.ASSETS.fetch(request);
  }
};
