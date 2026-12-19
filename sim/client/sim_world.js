/* global ITEMS, ITEMUSE, CKEYS, ENCH, ENCH_HARD, ENCH_HARD_W, ENCH_MAX */
(function (global) {
  'use strict';

  const STORAGE_KEY = 'l1s_sim_world_local';
  const SIM_NPC_ACCT = '__sim_world__';
  const RESALE_TTL_MS = 12 * 3600 * 1000;
  const REMOTE_WORLD_URL = 'https://accer0901.github.io/QKQK/world_state.json';
  const PLAYER_BUYBACK_MULT = 0.5; // 玩家賣給 NPC 收購金額砍半，防止玩家現金過快通膨
  const TIER_LABEL = {
    whale: '重課肝帝',
    regular: '一般冒險者',
    casual: '新手探險家',
    scalper: '奇岩商人',
  };
  const AFFIX_MAP = {
    atk: { k: 'atk', name: '勇猛', desc: '傷害 +3%' },
    hit: { k: 'hit', name: '精準', desc: '命中 +2' },
    hp: { k: 'hp', name: '體魄', desc: 'HP +35' },
    dr: { k: 'dr', name: '守護', desc: '減傷 +1' },
    spd: { k: 'spd', name: '迅捷', desc: '攻速 +3%' },
    crit: { k: 'crit', name: '必殺', desc: '暴擊 +2%' },
  };
  const TWO_HAND_SET = new Set(['tohandsword', 'tohandblunt', 'bow', 'spear', 'claw', 'edoryu']);

  let _world = null;
  let _npcMap = new Map();
  let _loading = false;
  let _lastFetchAt = 0;
  let _activeIds = [];
  let _lastRotateAt = 0;
  let _ledgerCache = null;
  let _remoteClaimedSet = new Set();
  let _remoteNpcSpent = {};
  let _remoteClaimsAt = 0;
  let _remoteClaimsFetching = null;

  function emptyLedger() {
    return {
      lastWorldVer: '',
      boughtIds: [],
      resaleByNpc: {},
      npcSpent: {},
    };
  }

  function readLedger(forceFresh) {
    if (_ledgerCache && !forceFresh) return _ledgerCache;
    try {
      const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
      if (raw && typeof raw === 'object') {
        _ledgerCache = {
          lastWorldVer: typeof raw.lastWorldVer === 'string' ? raw.lastWorldVer : '',
          boughtIds: Array.isArray(raw.boughtIds) ? raw.boughtIds.map(String) : [],
          resaleByNpc: (raw.resaleByNpc && typeof raw.resaleByNpc === 'object') ? raw.resaleByNpc : {},
          npcSpent: (raw.npcSpent && typeof raw.npcSpent === 'object') ? raw.npcSpent : {},
        };
        return _ledgerCache;
      }
    } catch (e) { }
    _ledgerCache = emptyLedger();
    return _ledgerCache;
  }

  function writeLedger(led) {
    _ledgerCache = led;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(led));
    } catch (e) { }
  }

  function pruneLedger(world) {
    if (!world || !Array.isArray(world.npcs)) return;
    const led = readLedger(true);
    const liveIds = new Set();
    for (const n of world.npcs) {
      if (Array.isArray(n.shop)) {
        for (const s of n.shop) if (s && s.id) liveIds.add(String(s.id));
      }
    }
    const now = Date.now();
    // 僅在成功取得有效遠端清單時修剪過期已購 ID，避免斷網導致商品復活
    led.boughtIds = led.boughtIds.filter(id => {
      if (id.startsWith('w_')) return liveIds.has(id);
      // 本地轉售 ID 只保留還存在於 resaleByNpc 內的（其實買走就會移出，以防殘留）
      return false;
    });
    if (world.version && led.lastWorldVer !== world.version) {
      led.lastWorldVer = world.version;
      led.npcSpent = {};
    }
    for (const nid of Object.keys(led.resaleByNpc)) {
      const arr = Array.isArray(led.resaleByNpc[nid]) ? led.resaleByNpc[nid] : [];
      const clean = arr.filter(x => x && x.id && (!x.createdAt || (now - x.createdAt) < RESALE_TTL_MS)).slice(-8);
      if (clean.length) led.resaleByNpc[nid] = clean;
      else delete led.resaleByNpc[nid];
    }
    writeLedger(led);
  }

  function setWorldData(data) {
    if (!data || !Array.isArray(data.npcs)) return false;
    _world = data;
    _npcMap = new Map();
    for (const n of data.npcs) {
      if (n && n.id) _npcMap.set(n.id, n);
    }
    pruneLedger(data);
    if (!_activeIds.length) rotateRoster(true);
    try {
      if (typeof global.__onSimWorldUpdate === 'function') global.__onSimWorldUpdate(data);
    } catch (e) { }
    return true;
  }

  async function refresh(force) {
    if (typeof window !== 'undefined' && window.L1S_API) return null; // 連線版不使用本機模擬
    const now = Date.now();
    if (_loading) return _world;
    if (!force && _world && now - _lastFetchAt < 60000) return _world;
    _loading = true;
    try {
      const urls = [REMOTE_WORLD_URL + '?v=' + now, 'world_state.json?v=' + now];
      for (const url of urls) {
        try {
          const resp = await fetch(url, { cache: 'no-store' });
          if (resp && resp.ok) {
            const data = await resp.json();
            if (data && Array.isArray(data.npcs) && data.npcs.length) {
              _lastFetchAt = Date.now();
              setWorldData(data);
              try {
                const ses = typeof global.__getAiCloudSession === 'function' ? global.__getAiCloudSession() : null;
                if (ses && ses.token) syncRemoteClaims(ses.token, true);
              } catch (_) { }
              break;
            }
          }
        } catch (err) { }
      }
    } finally {
      _loading = false;
    }
    return _world;
  }

  function shuffleCopy(arr) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const t = a[i]; a[i] = a[j]; a[j] = t;
    }
    return a;
  }

  function rotateRoster(force, keepNames, limitOverride) {
    if (!_world || !Array.isArray(_world.npcs) || !_world.npcs.length) return [];
    const now = Date.now();
    const targetCount = Math.max(4, Math.min(24, limitOverride || 12));
    if (!force && _activeIds.length >= Math.min(targetCount, _world.npcs.length) && _activeIds.length <= targetCount && now - _lastRotateAt < 20000) {
      return getActiveRoster();
    }
    const keepSet = new Set(Array.isArray(keepNames) ? keepNames : []);
    const vilPool = _world.npcs.filter(n => n.state === 'village');
    const batPool = _world.npcs.filter(n => n.state !== 'village');

    const picked = [];
    const seen = new Set();

    // 保留已在隊伍的 NPC，其餘保留約 70%（桌機 12 位留 8 換 4；手機 6 位留 4 換 2）
    if (_activeIds.length && !force) {
      const prev = _activeIds.map(id => _npcMap.get(id)).filter(Boolean);
      const keepKeepers = prev.filter(n => keepSet.has(n.name));
      const others = shuffleCopy(prev.filter(n => !keepSet.has(n.name)));
      const retainBase = Math.max(1, Math.floor(targetCount * 0.72));
      const retain = keepKeepers.concat(others.slice(0, Math.max(0, retainBase - keepKeepers.length)));
      for (const n of retain) {
        if (picked.length >= targetCount) break;
        if (!seen.has(n.id)) { seen.add(n.id); picked.push(n); }
      }
    } else {
      for (const n of _world.npcs) {
        if (keepSet.has(n.name) && !seen.has(n.id)) { seen.add(n.id); picked.push(n); }
      }
    }

    for (const n of shuffleCopy(vilPool).concat(shuffleCopy(batPool))) {
      if (picked.length >= targetCount) break;
      if (!seen.has(n.id)) { seen.add(n.id); picked.push(n); }
    }
    _activeIds = picked.slice(0, targetCount).map(n => n.id);
    _lastRotateAt = now;
    return getActiveRoster();
  }

  function swapSome(count, keepNames, limitOverride) {
    if (!_world || !Array.isArray(_world.npcs) || !_world.npcs.length) return { removedIds: [], addedNpcs: [] };
    const targetCount = Math.max(4, Math.min(24, limitOverride || 12));
    if (!_activeIds.length) {
      rotateRoster(true, keepNames, targetCount);
      return { removedIds: [], addedNpcs: getActiveRoster() };
    }
    const keepSet = new Set(Array.isArray(keepNames) ? keepNames : []);
    const activeSet = new Set(_activeIds);
    const removable = shuffleCopy(_activeIds.filter(id => {
      const n = _npcMap.get(id);
      return n && !keepSet.has(n.name);
    }));
    const candidates = shuffleCopy(_world.npcs.filter(n => n.state === 'village' && !activeSet.has(n.id)))
      .concat(shuffleCopy(_world.npcs.filter(n => n.state !== 'village' && !activeSet.has(n.id))));
    const nSwap = Math.min(count || 2, removable.length, candidates.length);
    if (nSwap <= 0) return { removedIds: [], addedNpcs: [] };

    const removedIds = removable.slice(0, nSwap);
    const remSet = new Set(removedIds);
    const addedNpcs = candidates.slice(0, nSwap);
    _activeIds = _activeIds.filter(id => !remSet.has(id)).concat(addedNpcs.map(n => n.id)).slice(0, targetCount);
    _lastRotateAt = Date.now();
    return { removedIds, addedNpcs };
  }

  function getActiveRoster() {
    if (!_world) return [];
    if (!_activeIds.length) rotateRoster(true);
    return _activeIds.map(id => _npcMap.get(id)).filter(Boolean);
  }

  function getNpc(idOrName) {
    if (!_world) return null;
    if (_npcMap.has(idOrName)) return _npcMap.get(idOrName);
    return _world.npcs.find(n => n.name === idOrName) || null;
  }

  function getNpcShop(npcId) {
    const npc = getNpc(npcId);
    if (!npc) return [];
    const led = readLedger();
    const bought = new Set(led.boughtIds);
    const out = [];
    if (Array.isArray(npc.shop)) {
      for (const s of npc.shop) {
        if (!s) continue;
        const sid = String(s.id);
        if (bought.has(sid) || _remoteClaimedSet.has(sid)) continue;
        out.push(Object.assign({}, s, { npcId: npc.id, seller: npc.name, local: false }));
      }
    }
    const localRows = Array.isArray(led.resaleByNpc[npc.id]) ? led.resaleByNpc[npc.id] : [];
    for (const r of localRows) {
      if (!r || bought.has(String(r.id))) continue;
      out.push(Object.assign({}, r, { npcId: npc.id, seller: npc.name, local: true }));
    }
    return out;
  }

  function validateBuyFromNpc(npcId, listingId, buyerGold, bagRoomFn, opts) {
    const npc = getNpc(npcId);
    if (!npc) return { ok: false, error: '找不到該冒險者資料。' };
    const led = readLedger(true);
    const idStr = String(listingId);
    const skipRemote = Boolean(opts && opts.skipRemoteClaimCheck);
    if (led.boughtIds.includes(idStr) || (!skipRemote && _remoteClaimedSet.has(idStr))) {
      return { ok: false, error: '這件物品剛剛被其他角色買走了！' };
    }
    let found = null;
    let isLocal = false;
    if (Array.isArray(npc.shop)) {
      found = npc.shop.find(s => String(s.id) === idStr) || null;
    }
    if (!found && Array.isArray(led.resaleByNpc[npc.id])) {
      const idx = led.resaleByNpc[npc.id].findIndex(s => String(s.id) === idStr);
      if (idx >= 0) { found = led.resaleByNpc[npc.id][idx]; isLocal = true; }
    }
    if (!found) return { ok: false, error: '商品已下架或已售出。' };

    const cost = Math.max(1, found.price | 0);
    const qty = Math.max(1, found.n | 0);
    if (buyerGold < cost) return { ok: false, error: '金幣不足，無法購買。' };
    if (found.mcard == null && typeof bagRoomFn === 'function' && bagRoomFn(found.item) < qty) {
      return { ok: false, error: '背包空間不足！' };
    }
    return { ok: true, npc, led, idStr, found, isLocal };
  }

  function buyFromNpc(npcId, listingId, buyerGold, bagRoomFn, opts) {
    const v = validateBuyFromNpc(npcId, listingId, buyerGold, bagRoomFn, opts);
    if (!v.ok) return v;
    if (v.isLocal) {
      v.led.resaleByNpc[v.npc.id] = (v.led.resaleByNpc[v.npc.id] || []).filter(s => String(s.id) !== v.idStr);
      if (!v.led.resaleByNpc[v.npc.id].length) delete v.led.resaleByNpc[v.npc.id];
    } else {
      v.led.boughtIds.push(v.idStr);
    }
    writeLedger(v.led);
    return { ok: true, listing: Object.assign({}, v.found), npc: v.npc };
  }

  function canNpcEquipItem(cls, iid) {
    const it = typeof ITEMS !== 'undefined' ? ITEMS[iid] : null;
    if (!it || (it.kind !== 'weapon' && it.kind !== 'armor')) return false;
    if (cls === 'elf') {
      if (!it.elf) return false;
      if (it.kind === 'weapon' && it.type !== 'bow') return false;
    } else if (typeof ITEMUSE !== 'undefined' && typeof CKEYS !== 'undefined' && ITEMUSE[iid]) {
      const idx = CKEYS.indexOf(cls);
      if (idx >= 0 && ITEMUSE[iid][idx] === '0') return false;
    }
    return true;
  }

  function estimateMarketRef(itemId, ench, wx) {
    const refMap = (_world && _world.marketRef) || {};
    const wxMult = (wx && typeof wx === 'object') ? (wx.q ? 1.15 : (wx.a && wx.a.length ? (wx.r >= 3 ? 1.85 : wx.r === 2 ? 1.45 : 1.22) : 1)) : 1;
    const keyExact = itemId + '_' + (ench | 0);
    if (refMap[keyExact]) return Math.round(refMap[keyExact] * wxMult);
    const base = refMap[String(itemId)] || 500;
    const e = ench | 0;
    if (e <= 0) return Math.round(base * wxMult);
    const it = typeof ITEMS !== 'undefined' ? ITEMS[itemId] : null;
    const safe = it ? Math.max(0, it.safe | 0) : 4;
    const kind = it ? it.kind : 'armor';
    const scr = kind === 'weapon' ? (refMap['40087'] || 85000) : (refMap['40074'] || 41000);
    let val = base;
    for (let s = 0; s < e; s++) {
      if (s < safe) val += scr * 1.05;
      else {
        let ch = 0.25;
        if (typeof enchRate === 'function') ch = Math.max(0.05, enchRate(kind, s, safe, s >= 9));
        val = (val + scr) / Math.pow(ch, safe === 0 ? 0.42 : 0.72);
      }
    }
    return Math.max(base, Math.round((val * wxMult) / 10) * 10);
  }

  function getNpcBudget(npcId) {
    const npc = getNpc(npcId);
    if (!npc) return 0;
    const led = readLedger();
    const spent = ((led.npcSpent && led.npcSpent[npc.id]) || 0) + ((_remoteNpcSpent && _remoteNpcSpent[npc.id]) || 0);
    return Math.max(0, (npc.gold | 0) - spent);
  }

  function quoteSellToNpc(npcId, it, qty, minShopSellPrice) {
    const npc = getNpc(npcId);
    if (!npc || !it) return { ok: false, reason: '無法估價' };
    const d = typeof ITEMS !== 'undefined' ? ITEMS[it.id] : null;
    if (!d) return { ok: false, reason: '未知物品' };
    const q = Math.max(1, qty | 0);
    const budget = getNpcBudget(npc.id);
    const refUnit = estimateMarketRef(it.id, it.ench || 0, it.wx);
    const shopFloor = Math.max(1, (minShopSellPrice | 0) * q);
    const isEq = d.kind === 'weapon' || d.kind === 'armor';
    const isRareLoot = d.id === 84072 || d.id === 80019 || d.id === 40513 || d.id === 40524 || d.id === 90074 || d.id === 90087 || String(d.id).startsWith('81');
    const isScrollOrBook = d.type === 'scroll' || d.type === 'spellbook' || d.id === 40079;
    const isMatOrGem = d.type === 'material' || d.type === 'gem' || d.id === 40405 || d.id === 88 || d.id === 89 || d.id === 100 || (d.id >= 40044 && d.id <= 40055) || (d.id >= 40440 && d.id <= 40530);
    const isConsumable = d.type === 'potion' || d.type === 'arrow' || d.id === 40068 || d.id === 40014;
    const tier = npc.tier || 'regular';

    let rate = 0;
    let demandLabel = '';
    const checkEqUpgrade = () => {
      if (!isEq || !canNpcEquipItem(npc.cls, it.id)) return { equippable: false, upgrades: false };
      const slot = d.kind === 'weapon' ? 'weapon' : (d.slot === 'ring' ? 'ring1' : d.slot);
      if (slot === 'shield') {
        const w = (npc.eq || []).find(x => x.eq === 'weapon');
        const wd = w && ITEMS[w.id];
        if (wd && TWO_HAND_SET.has(wd.type)) return { equippable: true, upgrades: false };
      }
      const cur = (npc.eq || []).find(x => x.eq === slot);
      const curEnch = cur ? (cur.ench | 0) : -1;
      const upgrades = !cur || (it.ench | 0) >= curEnch || refUnit > estimateMarketRef(cur.id, curEnch) * 0.88;
      return { equippable: true, upgrades };
    };

    if (tier === 'scalper') {
      // 奇岩商人：幾乎全品項收購，高流通／稀有品出中高價，雜貨略低
      if (!isEq && !isScrollOrBook && !isMatOrGem && !isRareLoot && !isConsumable && refUnit < 200) {
        return { ok: false, reason: '利潤太低不收這類煙火／雜物' };
      }
      if (isRareLoot || d.id === 140074 || d.id === 140087 || (isEq && refUnit >= 500000)) {
        rate = 0.78; demandLabel = '商人收珍品';
      } else if (isEq || isScrollOrBook || isMatOrGem) {
        rate = 0.74; demandLabel = '商人批發收';
      } else {
        rate = 0.68; demandLabel = '商人雜貨收';
      }
    } else if (tier === 'whale') {
      // 重課肝帝：現金充裕、收購範圍極廣（本命裝／珍稀材料最高價，其餘分身或消耗物資照樣收）
      const eqInfo = checkEqUpgrade();
      if (eqInfo.equippable && eqInfo.upgrades) {
        rate = 0.94; demandLabel = '急需高價收';
      } else if (isRareLoot || d.id === 140074 || d.id === 140087 || d.type === 'spellbook') {
        rate = 0.90; demandLabel = '大佬高價收';
      } else if (isMatOrGem || isScrollOrBook || [40012, 40018, 40014, 40068, 40089].includes(d.id)) {
        rate = 0.85; demandLabel = '物資高價收';
      } else if (isEq) {
        rate = 0.76; demandLabel = '分身備用收';
      } else if (isConsumable || refUnit >= 300) {
        rate = 0.70; demandLabel = '順便補貨收';
      } else {
        return { ok: false, reason: '不需要這類生活雜物' };
      }
    } else if (tier === 'regular') {
      // 一般冒險者：自用升級與衝裝材料出高價，非本職或已汰換改以轉手價收購
      const eqInfo = checkEqUpgrade();
      if (eqInfo.equippable && eqInfo.upgrades) {
        rate = 0.89; demandLabel = '自用高價收';
      } else if (isRareLoot || isScrollOrBook || isMatOrGem) {
        rate = 0.82; demandLabel = '材料市價收';
      } else if (isConsumable) {
        rate = 0.78; demandLabel = '補給品收購';
      } else if (isEq) {
        rate = 0.66; demandLabel = '轉手折價收';
      } else if (refUnit >= 400) {
        rate = 0.64; demandLabel = '低價收購';
      } else {
        return { ok: false, reason: '不需要這類低價雜物' };
      }
    } else {
      // casual 新手：只要單筆在可負擔範圍內，會收各種裝備、材料、藥水與一般卷軸（出價偏低）
      const affordCap = Math.max(250000, Math.floor(budget * 0.9));
      if (refUnit * q > affordCap) return { ok: false, reason: '對方手頭預算不足，買不起這麼貴的東西' };
      const eqInfo = checkEqUpgrade();
      if (eqInfo.equippable && eqInfo.upgrades) {
        rate = 0.72; demandLabel = '新手想買來穿';
      } else if (isConsumable || isMatOrGem || isScrollOrBook) {
        rate = 0.65; demandLabel = '新手低價收';
      } else if (isEq) {
        rate = 0.60; demandLabel = '新手低價收';
      } else {
        return { ok: false, reason: '對方暫時用不到這件物品' };
      }
    }

    const offer = Math.round((refUnit * q * rate * PLAYER_BUYBACK_MULT) / 5) * 5;
    if (offer < shopFloor) {
      return { ok: false, reason: '對方出價低於商店回收價，賣村莊商店比較划算' };
    }
    if (offer > budget) {
      return { ok: false, reason: '對方身上現金不足（剩 ' + budget.toLocaleString() + ' 金幣）' };
    }
    return { ok: true, offer, refUnit: refUnit * q, budget, tierLabel: TIER_LABEL[tier] || '冒險者', demandLabel };
  }

  function executeSellToNpc(npcId, it, qty, expectedOffer) {
    const npc = getNpc(npcId);
    if (!npc || !it) return { ok: false, error: '交易失敗。' };
    const budget = getNpcBudget(npc.id);
    if (expectedOffer > budget) {
      return { ok: false, error: '對方的金幣不足，無法收購。' };
    }
    const led = readLedger(true);
    led.npcSpent[npc.id] = ((led.npcSpent && led.npcSpent[npc.id]) || 0) + expectedOffer;

    // 將賣給 NPC 的商品加入他的本機個人商店，讓同瀏覽器其他帳號角色也可看到/買走
    const refUnit = estimateMarketRef(it.id, it.ench || 0, it.wx);
    const markup = npc.tier === 'scalper' ? 1.22 : 1.06;
    const resalePrice = Math.max(expectedOffer + 10, Math.round((refUnit * qty * markup) / 5) * 5);
    const list = Array.isArray(led.resaleByNpc[npc.id]) ? led.resaleByNpc[npc.id] : [];
    const rid = 'r_' + Date.now() + '_' + Math.floor(Math.random() * 1000);
    const row = {
      id: rid,
      item: it.id,
      ench: it.ench || 0,
      n: qty,
      price: resalePrice,
      createdAt: Date.now(),
    };
    if (it.aff) row.aff = it.aff;
    if (it.wx) row.wx = it.wx;
    list.push(row);
    led.resaleByNpc[npc.id] = list.slice(-8);
    writeLedger(led);
    return { ok: true, got: expectedOffer, resalePrice };
  }

  async function syncRemoteClaims(token, force) {
    if (!token) return null;
    const now = Date.now();
    if (!force && _remoteClaimsAt && (now - _remoteClaimsAt) < 15000) {
      return {
        ok: true,
        changed: false,
        cached: true,
        claimedListingIds: Array.from(_remoteClaimedSet),
        npcSpent: _remoteNpcSpent,
      };
    }
    if (_remoteClaimsFetching) return _remoteClaimsFetching;
    _remoteClaimsFetching = (async () => {
      try {
        const resp = await fetch('/api/ai/sim-claims', {
          headers: { 'Authorization': 'Bearer ' + token },
          cache: 'no-store',
        });
        if (!resp.ok) return null;
        const data = await resp.json().catch(() => null);
        if (!data || !data.ok) return null;
        const nextIds = Array.isArray(data.claimedListingIds) ? data.claimedListingIds.map(String) : [];
        const nextSpent = (data.npcSpent && typeof data.npcSpent === 'object') ? data.npcSpent : {};
        const prevKey = Array.from(_remoteClaimedSet).sort().join(',') + '|' + JSON.stringify(_remoteNpcSpent || {});
        const nextKey = nextIds.slice().sort().join(',') + '|' + JSON.stringify(nextSpent);
        _remoteClaimedSet = new Set(nextIds);
        _remoteNpcSpent = nextSpent;
        _remoteClaimsAt = Date.now();
        return Object.assign({}, data, { changed: prevKey !== nextKey, cached: false });
      } catch (_) {
        return null;
      } finally {
        _remoteClaimsFetching = null;
      }
    })();
    return _remoteClaimsFetching;
  }

  function markRemoteClaimed(listingId) {
    if (!listingId) return;
    _remoteClaimedSet.add(String(listingId));
  }

  function inferItemKind(itemId, isMcard) {
    if (isMcard) return 'mcard';
    const d = (typeof ITEMS !== 'undefined' && itemId != null) ? ITEMS[itemId] : null;
    if (!d) return 'etc';
    if (d.kind === 'weapon' || d.kind === 'armor') return d.kind;
    if (d.type === 'scroll' || d.type === 'spellbook') return 'scroll';
    if (d.type === 'potion') return 'potion';
    if (d.type === 'material' || d.type === 'gem') return 'material';
    return String(d.kind || d.type || 'etc').slice(0, 24);
  }

  async function claimRemoteBuy(token, npcId, listing, charName) {
    if (!token || !npcId || !listing || !listing.id) return { ok: true, localOnly: true };
    const npc = getNpc(npcId);
    const isMcard = listing.mcard != null;
    const qty = Math.max(1, listing.n | 0);
    const refPrice = (!isMcard && listing.item != null)
      ? Math.round(estimateMarketRef(listing.item, listing.ench || 0, listing.wx) * qty)
      : null;
    try {
      const resp = await fetch('/api/ai/sim-buy', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + token,
        },
        body: JSON.stringify({
          charName: charName || null,
          npcId: String(npcId),
          npcName: npc ? npc.name : null,
          npcTier: npc && npc.tier ? String(npc.tier) : null,
          listingId: String(listing.id),
          itemId: listing.item != null ? (listing.item | 0) : null,
          mcardId: isMcard ? String(listing.mcard) : null,
          mcardStar: listing.star != null ? (listing.star | 0) : null,
          ench: listing.ench | 0,
          qty,
          price: Math.max(1, listing.price | 0),
          refPrice,
          itemKind: inferItemKind(listing.item, isMcard),
          aff: listing.aff || null,
          wx: listing.wx || null,
          worldVer: (_world && _world.version) ? String(_world.version) : null,
        }),
      });
      const data = await resp.json().catch(() => null);
      if (resp.status === 409 || (data && data.conflict)) {
        markRemoteClaimed(listing.id);
        return { ok: false, conflict: true, error: (data && data.error) || '這件物品剛剛被其他雲端角色買走了！' };
      }
      if (!resp.ok || !data || !data.ok) {
        return { ok: false, error: (data && data.error) || ('雲端下單失敗 (HTTP ' + resp.status + ')') };
      }
      markRemoteClaimed(listing.id);
      return { ok: true, tradeId: data.id || null };
    } catch (e) {
      return { ok: false, error: '連線失敗，暫時無法向雲端商店購買。' };
    }
  }

  async function recordRemoteSell(token, trades, charName) {
    if (!token || !Array.isArray(trades) || !trades.length) return { ok: true, localOnly: true };
    const worldVer = (_world && _world.version) ? String(_world.version) : null;
    const payload = trades.map(t => {
      const npc = t.npcId ? getNpc(t.npcId) : null;
      const qty = Math.max(1, t.qty | 0);
      const refPrice = (t.refPrice != null && Number(t.refPrice) > 0)
        ? Math.round(Number(t.refPrice))
        : (t.itemId != null ? Math.round(estimateMarketRef(t.itemId, t.ench || 0, t.wx) * qty) : null);
      return {
        charName: charName || null,
        npcId: String(t.npcId),
        npcName: t.npcName || (npc ? npc.name : null),
        npcTier: t.npcTier || (npc && npc.tier ? String(npc.tier) : null),
        itemId: t.itemId | 0,
        ench: t.ench | 0,
        qty,
        price: Math.max(1, t.price | 0),
        refPrice,
        itemKind: t.itemKind || inferItemKind(t.itemId, false),
        aff: t.aff || null,
        wx: t.wx || null,
        worldVer,
      };
    });
    for (const t of payload) {
      _remoteNpcSpent[t.npcId] = ((_remoteNpcSpent[t.npcId] || 0) + t.price);
    }
    try {
      const resp = await fetch('/api/ai/sim-sell', {
        method: 'POST',
        keepalive: true,
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + token,
        },
        body: JSON.stringify({ charName: charName || null, worldVer, trades: payload }),
      });
      const data = await resp.json().catch(() => null);
      if (!resp.ok || !data || !data.ok) {
        return { ok: false, error: (data && data.error) || ('HTTP ' + resp.status) };
      }
      return { ok: true, count: data.count || payload.length };
    } catch (e) {
      return { ok: false, error: '連線錯誤' };
    }
  }

  function findBestSellQuotes(invItems, sellPriceFn, opts) {
    if (!_world || !Array.isArray(_world.npcs) || !Array.isArray(invItems)) {
      return { matches: [], totalGold: 0 };
    }
    const o = opts || {};
    const activeSet = new Set(_activeIds);
    const pool = o.activeOnly
      ? getActiveRoster()
      : _world.npcs.slice().sort((a, b) => {
          const av = (a && a.state === 'village' ? 2 : 0) + (a && activeSet.has(a.id) ? 1 : 0);
          const bv = (b && b.state === 'village' ? 2 : 0) + (b && activeSet.has(b.id) ? 1 : 0);
          return bv - av;
        });

    const useRandom = o.random !== false;
    const vSpent = {};
    const matches = [];
    let totalGold = 0;

    for (const it of invItems) {
      if (!it || it.eq || it.lk || it.pl) continue;
      const qty = Math.max(1, it.n | 0);
      const minP = typeof sellPriceFn === 'function' ? (sellPriceFn(it) | 0) : 1;
      let picked = null;
      const candidates = [];

      for (const npc of pool) {
        if (!npc) continue;
        const realBudget = getNpcBudget(npc.id);
        const remBudget = Math.max(0, realBudget - (vSpent[npc.id] || 0));
        if (remBudget <= minP * qty) continue;
        const q = quoteSellToNpc(npc.id, it, qty, minP);
        if (!q.ok || q.offer > remBudget) continue;
        if (useRandom) {
          candidates.push({ npc, q });
        } else if (!picked || q.offer > picked.q.offer) {
          picked = { npc, q };
        }
      }

      if (useRandom && candidates.length) {
        picked = candidates[Math.floor(Math.random() * candidates.length)];
      }

      if (picked) {
        vSpent[picked.npc.id] = (vSpent[picked.npc.id] || 0) + picked.q.offer;
        totalGold += picked.q.offer;
        matches.push({
          it,
          qty,
          npc: picked.npc,
          quote: picked.q,
          inVillage: picked.npc.state === 'village',
          inRoster: activeSet.has(picked.npc.id),
        });
      }
    }

    return { matches, totalGold };
  }

  function partyCandidateFromSim(npc) {
    if (!npc) return null;
    const eq = (npc.eq || []).filter(o => o && (typeof ITEMS === 'undefined' || ITEMS[o.id]))
      .map(o => { const x = { id: o.id, n: o.n || 1, ench: o.ench || 0, eq: o.eq }; if (o.aff) x.aff = o.aff; if (o.wx) x.wx = o.wx; return x; });
    const w = npc.weapon || eq.find(x => x.eq === 'weapon') || { id: 172, n: 1, ench: 0, eq: 'weapon' };
    return {
      acct: SIM_NPC_ACCT,
      sameAcct: false,
      isSimNpc: true,
      simId: npc.id,
      tier: npc.tier,
      tierLabel: TIER_LABEL[npc.tier] || '冒險者',
      name: npc.name,
      cls: npc.cls,
      sex: npc.sex ? 1 : 0,
      stats: npc.stats || {},
      lv: npc.lv | 0 || 1,
      hpG: npc.hpG | 0,
      mpG: npc.mpG | 0,
      lawful: npc.lawful | 0,
      eq,
      weapon: w,
      msock: npc.msock || null,
      mcSum: npc.mcSum || null,
      talk: npc.talk || '',
      shout: npc.shout || '',
    };
  }

  function getOnlineCounts(playerInVillage) {
    if (!_world || !_world.stats) return null;
    const v = (_world.stats.onlineVillage | 0) + (playerInVillage ? 1 : 0);
    const b = (_world.stats.onlineBattle | 0) + (playerInVillage ? 0 : 1);
    return { v, b };
  }

  global.SIM_NPC_ACCT = SIM_NPC_ACCT;
  global.SIM_WORLD = {
    get ready() { return !!(_world && Array.isArray(_world.npcs) && _world.npcs.length); },
    get world() { return _world; },
    TIER_LABEL,
    AFFIX_MAP,
    refresh,
    rotateRoster,
    swapSome,
    getActiveRoster,
    getNpc,
    getNpcShop,
    validateBuyFromNpc,
    buyFromNpc,
    getNpcBudget,
    estimateMarketRef,
    quoteSellToNpc,
    executeSellToNpc,
    findBestSellQuotes,
    syncRemoteClaims,
    markRemoteClaimed,
    claimRemoteBuy,
    recordRemoteSell,
    partyCandidateFromSim,
    getOnlineCounts,
    readLedger,
  };

  if (typeof window !== 'undefined' && !window.L1S_API) {
    setTimeout(() => { refresh(false); }, 60);
  }
})(typeof window !== 'undefined' ? window : globalThis);
