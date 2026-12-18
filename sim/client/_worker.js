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

export default {
  async fetch(request, env, ctx) {
    // 處理 CORS 預檢請求
    if (request.method === 'OPTIONS') {
      return new Response(null, {
        headers: {
          'Access-Control-Allow-Origin': '*',
          'Access-Control-Allow-Methods': 'GET, HEAD, POST, DELETE, OPTIONS',
          'Access-Control-Allow-Headers': '*'
        }
      });
    }

    const url = new URL(request.url);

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
