// 放置天堂 單機版 — 戰鬥中黑名單封鎖與戰利品丟棄控制台 (standalone_blacklist.js)
// 參考線上版新架構 UI 風格；單機版專屬：無任何掉寶、擊殺、配額天花板限制
(function () {
  'use strict';

  const GH_ASSETS = 'https://accer0901.github.io/QKQK/assets/';
  const STORAGE_BL_KEY = 'l1s_sb_nopick';
  const STORAGE_P7_KEY = 'l1s_sb_protect_plus7';
  const STORAGE_HIST_KEY = 'l1s_sb_run_hist';
  const MAX_RUN_HIST = 5;

  // 1. State & Persistence
  let _noPick = {};
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_BL_KEY) || '{}');
    if (raw && typeof raw === 'object') _noPick = raw;
  } catch (e) {}

  let _protectPlus7 = true;
  try {
    const v = localStorage.getItem(STORAGE_P7_KEY);
    if (v === '0' || v === 'false') _protectPlus7 = false;
  } catch (e) {}

  let _battleLoot = [];
  let _lootSeq = 0;
  let _runHistory = [];
  let _loadedHistKey = null;

  function curCharInfo() {
    let acct = '', name = '';
    try {
      acct = window.__l1sAcct || sessionStorage.getItem('l1s_tab_acct') || localStorage.getItem('l1s_acct') || '';
    } catch (e) { acct = window.__l1sAcct || ''; }
    try {
      name = window.__l1sName || sessionStorage.getItem('l1s_tab_name') || localStorage.getItem('l1s_name') || '';
    } catch (e) { name = window.__l1sName || ''; }
    return { acct: String(acct || ''), name: String(name || '') };
  }

  function getHistStorageKey() {
    const c = curCharInfo();
    return (c.acct || c.name) ? (STORAGE_HIST_KEY + '@' + c.acct + '@' + c.name) : STORAGE_HIST_KEY;
  }

  function ensureHistLoaded(force) {
    const key = getHistStorageKey();
    if (!force && _loadedHistKey === key) return;
    _loadedHistKey = key;
    try {
      const raw = localStorage.getItem(key);
      if (raw != null) {
        const parsed = JSON.parse(raw || '[]');
        _runHistory = Array.isArray(parsed) ? parsed.slice(0, MAX_RUN_HIST) : [];
        return;
      }
      if (key !== STORAGE_HIST_KEY) {
        const c = curCharInfo();
        const legacy = JSON.parse(localStorage.getItem(STORAGE_HIST_KEY) || '[]');
        if (Array.isArray(legacy) && legacy.length && c.name) {
          _runHistory = legacy.filter(r => r && r.name === c.name && (!r.acct || r.acct === c.acct)).slice(0, MAX_RUN_HIST);
          if (_runHistory.length) saveRunHistory();
          return;
        }
      }
    } catch (e) {}
    _runHistory = [];
  }

  function saveRunHistory() {
    try {
      const key = getHistStorageKey();
      _loadedHistKey = key;
      localStorage.setItem(key, JSON.stringify(_runHistory.slice(0, MAX_RUN_HIST)));
    } catch (e) {}
  }

  ensureHistLoaded(true);
  window.__l1sReloadBlacklistHist = () => ensureHistLoaded(true);

  function iconSrc(id) {
    const k = (typeof window.__l1sIcf === 'function') ? window.__l1sIcf(id) : id;
    return GH_ASSETS + 'icons/' + k + '.png';
  }

  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function bindSearchIme(inpEl, setVal, onUpdate) {
    if (!inpEl) return;
    let composing = false;
    inpEl.addEventListener('compositionstart', () => { composing = true; });
    inpEl.addEventListener('compositionend', () => {
      composing = false;
      setVal(inpEl.value);
      onUpdate();
    });
    inpEl.addEventListener('input', e => {
      if (composing || (e && e.isComposing)) return;
      setVal(inpEl.value);
      onUpdate();
    });
    inpEl.addEventListener('keydown', e => e.stopPropagation());
    inpEl.addEventListener('keyup', e => e.stopPropagation());
  }

  function cleanItemName(nm) {
    return String(nm || '').replace(/^\+\d+\s+/, '').trim();
  }

  function getItemDef(id) {
    const numId = Number(id);
    if (!numId) return null;
    try {
      if (typeof ITEMS !== 'undefined' && ITEMS[numId]) return ITEMS[numId];
    } catch (e) {}
    return null;
  }

  function getItemName(id, fallback) {
    const numId = Number(id);
    if (numId === 40308) return '金幣';
    const d = getItemDef(numId);
    if (d && d.name) return d.name;
    if (fallback) return cleanItemName(fallback);
    return '道具 #' + numId;
  }

  function isBlacklisted(id, name) {
    const numId = Number(id);
    if (numId === 40308) return false;
    if (numId && (_noPick[numId] != null || _noPick[String(numId)] != null)) return true;
    const cn = cleanItemName(name || (numId ? getItemName(numId) : ''));
    if (cn && _noPick[cn] != null) return true;
    return false;
  }

  function saveBlacklist() {
    try {
      localStorage.setItem(STORAGE_BL_KEY, JSON.stringify(_noPick));
    } catch (e) {}
    applyMonsterDropFilter();
  }

  function addToBlacklist(id, name) {
    const numId = Number(id);
    if (!numId || numId === 40308) return;
    const nm = cleanItemName(name || getItemName(numId));
    _noPick[numId] = nm;
    _noPick[String(numId)] = nm;
    if (nm) _noPick[nm] = true;
    saveBlacklist();
  }

  function removeFromBlacklist(id, name) {
    const numId = Number(id);
    const nm = cleanItemName(name || _noPick[numId] || _noPick[String(numId)] || (numId ? getItemName(numId) : ''));
    if (numId) {
      delete _noPick[numId];
      delete _noPick[String(numId)];
    }
    if (nm) delete _noPick[nm];
    saveBlacklist();
  }

  function getBlockedCount() {
    return Object.keys(_noPick).filter(k => /^\d+$/.test(k)).length;
  }

  // 同步至 DATA.monsters 怪物掉寶表 (源頭封鎖 / 解除時完整還原原始掉率)
  function applyMonsterDropFilter() {
    try {
      if (typeof DATA === 'undefined' || !Array.isArray(DATA.monsters)) return;
      for (const m of DATA.monsters) {
        if (!Array.isArray(m.drops)) continue;
        for (const d of m.drops) {
          if (d._origChance === undefined) d._origChance = d.chance;
          const it = getItemDef(d.item);
          const nm = (it && it.name) || d.name || '';
          d.chance = isBlacklisted(d.item, nm) ? 0 : d._origChance;
        }
      }
    } catch (e) {}
  }

  // Hooks exposed to game.js
  window.__l1sIsBlocked = function (id, name) {
    return isBlacklisted(id, name);
  };

  window.__l1sOnRunReset = function () {
    _battleLoot = [];
  };

  window.__l1sExportBattleLoot = function () {
    return {
      list: _battleLoot.map(x => Object.assign({}, x)),
      seq: _lootSeq
    };
  };

  window.__l1sRestoreBattleLoot = function (snap) {
    if (!snap || !Array.isArray(snap.list)) {
      _battleLoot = [];
      return;
    }
    _battleLoot = snap.list.map(x => Object.assign({}, x));
    _lootSeq = Math.max(_lootSeq, Number(snap.seq || 0));
    refreshModalIfOpen();
  };

  window.__l1sRecordRunHistory = function (stat) {
    if (!stat || typeof stat !== 'object') return;
    ensureHistLoaded(false);
    const c = curCharInfo();
    const rec = Object.assign({
      id: 'rh_' + Date.now() + '_' + Math.floor(Math.random() * 1000),
      acct: stat.acct || c.acct || ''
    }, stat);
    if (!rec.name && c.name) rec.name = c.name;
    _runHistory.unshift(rec);
    if (_runHistory.length > MAX_RUN_HIST) _runHistory.length = MAX_RUN_HIST;
    saveRunHistory();
    refreshModalIfOpen();
  };

  window.__l1sOnPickLoot = function (id, ench, qty, name) {
    const numId = Number(id);
    const count = Math.max(1, Number(qty || 1));
    const cleanEnch = Number(ench || 0);
    const itemName = getItemName(numId, name);
    const def = getItemDef(numId);
    const kind = getItemCategory(numId, def, itemName);

    if (numId === 40308) {
      let g = _battleLoot.find(x => x.id === 40308);
      if (g) {
        g.qty += count;
        g.time = Date.now();
      } else {
        _battleLoot.unshift({
          uid: 'sbl_gold',
          id: 40308,
          ench: 0,
          name: '金幣',
          cat: 'gold',
          qty: count,
          time: Date.now()
        });
      }
      return;
    }

    const isStackable = kind === 'scroll' || kind === 'material' || kind === 'potion' || (def && def.kind === 'etc');
    if (isStackable && cleanEnch === 0) {
      const ex = _battleLoot.find(x => x.id === numId && x.ench === 0);
      if (ex) {
        ex.qty += count;
        ex.time = Date.now();
        return;
      }
    }

    if (cleanEnch === 0 && count > 1 && (kind === 'equip')) {
      for (let i = 0; i < count; i++) {
        _battleLoot.push({
          uid: 'sbl_' + (++_lootSeq),
          id: numId,
          ench: cleanEnch,
          name: itemName,
          cat: kind,
          qty: 1,
          time: Date.now()
        });
      }
    } else {
      const exEq = (kind === 'equip') ? _battleLoot.find(x => x.id === numId && x.ench === cleanEnch) : null;
      if (exEq) {
        exEq.qty += count;
        exEq.time = Date.now();
      } else {
        _battleLoot.push({
          uid: 'sbl_' + (++_lootSeq),
          id: numId,
          ench: cleanEnch,
          name: itemName,
          cat: kind,
          qty: count,
          time: Date.now()
        });
      }
    }
  };

  setTimeout(applyMonsterDropFilter, 80);

  // 2. Category & Tier Helpers
  function getItemCategory(id, def, name) {
    const numId = Number(id);
    if (numId === 40308) return 'gold';
    const d = def || getItemDef(numId);
    const nm = name || (d && d.name) || '';
    const baseId = numId >= 100000 ? (numId % 100000) : numId;

    if ((d && (d.kind === 'scroll' || d.type === 'scroll')) || /卷軸|捲軸/.test(nm) || (baseId >= 40074 && baseId <= 40100)) {
      return 'scroll';
    }
    if ((d && (d.type === 'potion' || d.use === 'hpr' || d.use === 'potion' || d.use === 'power')) || /藥水|藥劑|恢復劑|回復|解毒/.test(nm)) {
      return 'potion';
    }
    if (numId !== 88 && !/潘的角/.test(nm)) {
      if (d && (d.kind === 'weapon' || d.kind === 'armor' || d.type === 'weapon' || d.type === 'armor')) {
        return 'equip';
      }
      if (baseId >= 1 && baseId < 30000) return 'equip';
    }
    if ((d && (d.type === 'material' || d.type === 'gem')) || numId === 88 || /原石|寶石|鑽石|米索莉|皮革|骨頭|血痕|之石|執念|之爪|之角|金屬塊|鋼鐵塊|銀塊|黃金塊|羽毛|肉$/.test(nm)) {
      return 'material';
    }
    return 'other';
  }

  function evaluateEquipTier(id, maxChance) {
    const numId = Number(id);
    const d = getItemDef(numId);
    if (!d) return 1;
    if (d.kind === 'scroll' || /卷軸/.test(d.name || '')) {
      if ((d.name && d.name.includes('祝福')) || numId === 140074 || numId === 140087) return 3;
      return 2;
    }
    if (['ring', 'amulet', 'belt', 'earring', 'guarder'].includes(d.type) || ['ring', 'amulet', 'belt', 'earring', 'guarder'].includes(d.slot)) {
      return 3;
    }
    if (maxChance != null && maxChance > 0 && maxChance <= 2000) return 3;
    if (d.kind === 'weapon') {
      const td = (d.dmgS || 0) + (d.dmgL || 0) + (d.dmg || 0) * 2;
      if (td >= 22 || (d.bowDmg || 0) >= 2 || (d.add && Object.keys(d.add).length > 0)) return 2;
      if (td <= 12) return 0;
      return 1;
    }
    if (d.kind === 'armor') {
      if ((d.dr || 0) > 0 || (d.mdef || 0) >= 10 || (d.add && Object.keys(d.add).length > 0)) return 2;
      if (d.ac != null && d.ac <= -4) return 2;
      if (d.ac != null && d.ac >= -2) return 0;
      return 1;
    }
    return 1;
  }

  const CAT_BADGE = {
    gold: { text: '金幣', bg: 'rgba(245,158,11,0.18)', color: '#fcd34d', border: 'rgba(245,158,11,0.45)' },
    equip: { text: '裝備', bg: 'rgba(59,130,246,0.18)', color: '#93c5fd', border: 'rgba(59,130,246,0.4)' },
    scroll: { text: '卷軸', bg: 'rgba(168,85,247,0.18)', color: '#d8b4fe', border: 'rgba(168,85,247,0.4)' },
    material: { text: '材料', bg: 'rgba(20,184,166,0.18)', color: '#5eead4', border: 'rgba(20,184,166,0.4)' },
    potion: { text: '藥水', bg: 'rgba(16,185,129,0.18)', color: '#6ee7b7', border: 'rgba(16,185,129,0.4)' },
    other: { text: '其他', bg: 'rgba(100,116,139,0.2)', color: '#cbd5e1', border: 'rgba(100,116,139,0.4)' }
  };

  function catBadgeHtml(cat) {
    const s = CAT_BADGE[cat] || CAT_BADGE.other;
    return `<span class="l1s-sb-badge" style="background:${s.bg};color:${s.color};border:1px solid ${s.border};">${s.text}</span>`;
  }

  function tierBadgeHtml(id, maxChance) {
    const t = evaluateEquipTier(id, maxChance);
    if (t >= 3) return '<span class="l1s-sb-tier t3">👑 神裝</span>';
    if (t === 2) return '<span class="l1s-sb-tier t2">💎 高級</span>';
    if (t === 1) return '<span class="l1s-sb-tier t1">🔹 實用</span>';
    return '<span class="l1s-sb-tier t0">⚪ 白裝</span>';
  }

  // 3. Inventory & Ground Manipulation (Standalone Direct Calls)
  function getInv() {
    try {
      if (window.__game && typeof window.__game.inv === 'function') {
        const arr = window.__game.inv();
        if (Array.isArray(arr)) return arr;
      }
    } catch (e) {}
    return [];
  }

  function getBagUsedSlots() {
    return getInv().filter(x => x && Number(x.id) !== 40308).length;
  }

  function syncSessionLootRemove(name, count) {
    try {
      if (window.__game && typeof window.__game.sessionLoot === 'function') {
        const sl = window.__game.sessionLoot();
        if (sl && sl[name]) {
          sl[name] = Math.max(0, sl[name] - count);
          if (sl[name] === 0) delete sl[name];
        }
      }
    } catch (e) {}
  }

  function saveInvState() {
    try {
      if (window.__game) {
        if (typeof window.__game.markInvDirty === 'function') window.__game.markInvDirty();
        if (typeof window.__game.save === 'function') window.__game.save();
      }
    } catch (e) {}
  }

  function chatNotice(msg, kind) {
    try {
      if (window.__game && typeof window.__game.addChat === 'function') {
        window.__game.addChat(msg, kind || 'sys');
      }
    } catch (e) {}
  }

  // 丟棄背包中指定 ID (+強化) 數量 (保護穿戴中 eq 與已上鎖 lk)
  function discardFromBag(targetId, targetEnch, reqCount, respectPlus7) {
    const invArr = getInv();
    const numId = Number(targetId);
    if (!numId || numId === 40308) return 0;

    let remaining = reqCount == null ? 1e9 : Math.max(1, Number(reqCount));
    let dropped = 0;

    for (let i = invArr.length - 1; i >= 0 && remaining > 0; i--) {
      const slot = invArr[i];
      if (!slot || Number(slot.id) !== numId) continue;
      if (targetEnch != null && Number(slot.ench || 0) !== Number(targetEnch)) continue;
      if (slot.eq || slot.lk) continue;
      if (respectPlus7 && Number(slot.ench || 0) >= 7) continue;

      const curN = Number(slot.n || 1);
      const take = Math.min(remaining, curN);
      if (curN <= take) {
        invArr.splice(i, 1);
      } else {
        slot.n -= take;
      }
      remaining -= take;
      dropped += take;
    }

    if (dropped > 0) {
      saveInvState();
      syncSessionLootRemove(getItemName(numId), dropped);
    }
    return dropped;
  }

  // 丟棄本局戰利品紀錄 + 從背包扣減
  function discardBattleRecord(uid, count) {
    const idx = _battleLoot.findIndex(r => r && r.uid === uid);
    if (idx < 0) return { dropped: 0, reason: 'not_found' };
    const rec = _battleLoot[idx];
    if (rec.id === 40308) return { dropped: 0, reason: 'gold' };

    const invArr = getInv();
    let avail = 0;
    let hasEq = false;
    let hasLk = false;
    for (const slot of invArr) {
      if (!slot || Number(slot.id) !== rec.id || Number(slot.ench || 0) !== rec.ench) continue;
      if (slot.eq) hasEq = true;
      else if (slot.lk) hasLk = true;
      else avail += Number(slot.n || 1);
    }

    if (avail === 0) {
      if (hasLk) return { dropped: 0, reason: 'locked', name: rec.name };
      if (hasEq) return { dropped: 0, reason: 'equipped', name: rec.name };
      // 若玩家已在原生背包手動丟過，順便移除紀錄
      _battleLoot.splice(idx, 1);
      return { dropped: 0, reason: 'already_gone', name: rec.name };
    }

    const req = Math.min(Math.max(1, Number(count || 1)), rec.qty, avail);
    const dropped = discardFromBag(rec.id, rec.ench, req, false);
    if (dropped > 0) {
      rec.qty -= dropped;
      if (rec.qty <= 0) _battleLoot.splice(idx, 1);
      chatNotice(`[黑名單助手] 已丟棄「${rec.ench > 0 ? '+' + rec.ench + ' ' : ''}${rec.name}」×${dropped}`, 'sys');
    }
    return { dropped, name: rec.name, ench: rec.ench };
  }

  // 依黑名單一鍵清理背包 + 清理地上黑名單掉落物 + 扣減本局戰利品顯示
  function cleanBagByBlacklist(onlyTargetId) {
    const invArr = getInv();
    let totalDropped = 0;
    const namesDropped = [];

    for (let i = invArr.length - 1; i >= 0; i--) {
      const slot = invArr[i];
      if (!slot || slot.id == null || Number(slot.id) === 40308 || slot.eq || slot.lk) continue;
      const numId = Number(slot.id);
      const nm = getItemName(numId);

      if (onlyTargetId != null) {
        if (numId !== Number(onlyTargetId)) continue;
      } else {
        if (_protectPlus7 && Number(slot.ench || 0) >= 7) continue;
        if (!isBlacklisted(numId, nm)) continue;
      }

      const qty = Number(slot.n || 1);
      invArr.splice(i, 1);
      totalDropped += qty;
      if (namesDropped.length < 4 && !namesDropped.includes(nm)) namesDropped.push(nm);
      syncSessionLootRemove(nm, qty);

      // 同步扣減本局戰利品紀錄
      let left = qty;
      for (let j = _battleLoot.length - 1; j >= 0 && left > 0; j--) {
        const rec = _battleLoot[j];
        if (rec && rec.id === numId && rec.ench === Number(slot.ench || 0)) {
          const take = Math.min(left, rec.qty);
          rec.qty -= take;
          left -= take;
          if (rec.qty <= 0) _battleLoot.splice(j, 1);
        }
      }
    }

    let groundCleared = 0;
    if (onlyTargetId == null && window.__game && typeof window.__game.clearGroundBlocked === 'function') {
      groundCleared = window.__game.clearGroundBlocked();
    }

    if (totalDropped > 0) {
      saveInvState();
      chatNotice(`[黑名單助手] 清理背包黑名單物品：${namesDropped.join('、')}${namesDropped.length >= 4 ? ' 等' : ''}（共 ${totalDropped} 件）`, 'sys');
    }
    if (groundCleared > 0) {
      chatNotice(`[黑名單助手] 同時銷毀地上 ${groundCleared} 個黑名單掉落物`, 'sys');
    }
    return { totalDropped, groundCleared };
  }

  function dropBattleTier0Equips() {
    let dropped = 0;
    const targets = _battleLoot.filter(item => {
      if (!item || item.cat !== 'equip') return false;
      return evaluateEquipTier(item.id, null) === 0;
    });
    for (const item of targets) {
      const res = discardBattleRecord(item.uid, item.qty);
      dropped += res.dropped;
    }
    return dropped;
  }

  function getGroundInfo() {
    let total = 0;
    let blocked = 0;
    const blockedNames = [];
    const normalNames = [];
    try {
      const arr = (window.__game && typeof window.__game.gitems === 'function') ? window.__game.gitems() : [];
      for (const g of arr) {
        if (!g || g.dead || g.heal) continue;
        total++;
        if (isBlacklisted(g.id, g.name)) {
          blocked++;
          if (blockedNames.length < 6) blockedNames.push(g.name || ('#' + g.id));
        } else {
          if (normalNames.length < 6) normalNames.push(g.name || ('#' + g.id));
        }
      }
    } catch (e) {}
    return { total, blocked, blockedNames, normalNames };
  }

  function isInBattle() {
    try {
      if (window.__game && typeof window.__game.village === 'function') {
        return !window.__game.village();
      }
    } catch (e) {}
    const timeEl = document.getElementById('timeT');
    return !!(timeEl && timeEl.textContent && !timeEl.textContent.includes('村莊'));
  }

  // 4. Toast Feedback
  let toastTimer = null;
  function showToast(msg) {
    let el = document.getElementById('l1s_sb_toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'l1s_sb_toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  // 5. Inject Styles (Modern Dark-Slate + Violet Theme matching 2_新版本輔助/src/ui_shell.js)
  ['l1s_sb_style', 'l1s_sb_dock', 'l1s_sb_qdock', 'l1s_sb_modal', 'l1s_sb_embed', 'l1s_sb_toast'].forEach(id => {
    const old = document.getElementById(id);
    if (old) old.remove();
  });

  const style = document.createElement('style');
  style.id = 'l1s_sb_style';
  style.textContent = `
    #l1s_sb_toast {
      position: fixed;
      top: max(16px, env(safe-area-inset-top, 16px));
      left: 50%;
      transform: translate(-50%, -12px);
      z-index: 10000005;
      background: rgba(15, 23, 42, 0.96);
      border: 1.5px solid #8b5cf6;
      color: #f8fafc;
      padding: 8px 16px;
      border-radius: 10px;
      font: 600 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.75);
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.18s, transform 0.18s;
      max-width: 90vw;
      text-align: center;
    }
    #l1s_sb_toast.show { opacity: 1; transform: translate(-50%, 0); }

    #l1s_sb_dock, #l1s_sb_qdock {
      position: fixed;
      bottom: calc(env(safe-area-inset-bottom, 0px) + 10px);
      z-index: 9999998;
      display: none;
      flex-direction: column-reverse;
      gap: 6px;
      touch-action: none;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
    }
    #l1s_sb_dock {
      left: max(8px, env(safe-area-inset-left, 8px));
      align-items: flex-start;
    }
    #l1s_sb_qdock {
      right: max(8px, env(safe-area-inset-right, 8px));
      align-items: flex-end;
    }
    #l1s_sb_dock.visible, #l1s_sb_qdock.visible { display: flex; }
    .l1s-sb-dock-row { display: flex; align-items: center; gap: 5px; touch-action: none; }
    #l1s_sb_qtoggle {
      height: 28px;
      padding: 0 10px;
      background: linear-gradient(135deg, #1e293b 0%, #334155 100%);
      color: #ffffff;
      border: 1px solid #64748b;
      border-radius: 14px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      font: bold 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
      cursor: grab;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.55);
      user-select: none;
      -webkit-user-select: none;
      touch-action: none;
      transition: transform 0.15s, box-shadow 0.15s;
    }
    #l1s_sb_qtoggle.open { background: linear-gradient(135deg, #0284c7 0%, #2563eb 100%); border-color: #60a5fa; }
    #l1s_sb_qtoggle:hover {
      transform: translateY(-1px);
    }
    #l1s_sb_fab {
      height: 28px;
      padding: 0 10px;
      background: linear-gradient(135deg, #4c1d95 0%, #6d28d9 100%);
      color: #ffffff;
      border: 1px solid #a78bfa;
      border-radius: 14px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      font: bold 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
      cursor: grab;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.55);
      user-select: none;
      -webkit-user-select: none;
      touch-action: none;
      transition: transform 0.15s, box-shadow 0.15s;
    }
    #l1s_sb_fab:hover {
      transform: translateY(-1px);
      box-shadow: 0 4px 14px rgba(124, 58, 237, 0.55);
    }
    #l1s_sb_modal {
      position: fixed;
      inset: 0;
      z-index: 9999999;
      background: rgba(2, 6, 23, 0.72);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 12px;
    }
    #l1s_sb_modal.open { display: flex; }
    #l1s_sb_modal_box {
      width: min(96vw, 840px);
      height: min(88vh, 680px);
      max-height: 92dvh;
      display: flex;
      flex-direction: column;
      min-height: 0;
      box-shadow: 0 16px 44px rgba(0, 0, 0, 0.85);
      border-radius: 10px;
    }
      box-shadow: 0 4px 14px rgba(124, 58, 237, 0.55);
      border-color: #c4b5fd;
    }
    #l1s_sb_qtoggle:active { transform: translateY(1px); }

    #l1s_sb_qbar {
      display: none;
      flex-direction: column;
      gap: 6px;
      width: min(350px, calc(100vw - 16px));
      padding: 8px 10px;
      background: rgba(15, 23, 42, 0.94);
      backdrop-filter: blur(8px);
      border: 1px solid #475569;
      border-radius: 10px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.75);
      color: #e2e8f0;
      font-size: 11px;
    }
    #l1s_sb_qbar.open { display: flex; }
    .l1s-sb-qb-row { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
    .l1s-sb-qb-btn {
      background: #1e293b;
      border: 1px solid #334155;
      color: #cbd5e1;
      padding: 4px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      user-select: none;
    }
    .l1s-sb-qb-btn:hover { border-color: #818cf8; color: #fff; }
    .l1s-sb-qb-btn.danger { background: #991b1b; border-color: #ef4444; color: #fff; }
    .l1s-sb-qb-btn.danger:hover { background: #b91c1c; }
    .l1s-sb-qb-btn.primary { background: #4f46e5; border-color: #818cf8; color: #fff; }
    .l1s-sb-qb-btn.ok { background: #059669; border-color: #10b981; color: #fff; }

    #l1s_sb_embed {
      flex: 1 1 auto;
      min-height: 0;
      width: 100%;
      background: #0f172a;
      border: 1.5px solid #334155;
      border-radius: 10px;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
      color: #e2e8f0;
      box-sizing: border-box;
    }
    :where(#l1s_sb_embed) * { box-sizing: border-box; margin: 0; padding: 0; }

    .l1s-sb-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 10px 16px;
      background: #1e293b;
      border-bottom: 1px solid #334155;
      flex-shrink: 0;
      gap: 8px;
    }
    .l1s-sb-title {
      font-size: 14.5px;
      font-weight: 700;
      color: #f8fafc;
      display: flex;
      align-items: center;
      gap: 7px;
      flex-wrap: wrap;
    }
    .l1s-sb-pill {
      font-size: 10px;
      padding: 2px 7px;
      border-radius: 999px;
      background: rgba(16, 185, 129, 0.18);
      border: 1px solid rgba(16, 185, 129, 0.45);
      color: #34d399;
      font-weight: 700;
    }
    .l1s-sb-head-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
    .l1s-sb-close {
      background: #334155;
      border: none;
      color: #94a3b8;
      width: 26px;
      height: 26px;
      border-radius: 6px;
      cursor: pointer;
      font-size: 14px;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .l1s-sb-close:hover { background: #ef4444; color: #fff; }

    .l1s-sb-tabs {
      display: flex;
      background: #0f172a;
      border-bottom: 1px solid #334155;
      overflow-x: auto;
      flex-shrink: 0;
      padding: 4px 8px 0 8px;
      gap: 4px;
    }
    .l1s-sb-tab {
      background: transparent;
      border: 1px solid transparent;
      border-bottom: none;
      border-radius: 8px 8px 0 0;
      color: #94a3b8;
      font-size: 12.5px;
      font-weight: 600;
      padding: 8px 14px;
      cursor: pointer;
      white-space: nowrap;
      display: flex;
      align-items: center;
      gap: 5px;
    }
    .l1s-sb-tab:hover { color: #f8fafc; background: rgba(51, 65, 85, 0.4); }
    .l1s-sb-tab.active {
      background: #1e293b;
      border-color: #334155;
      color: #a78bfa;
      border-top: 2px solid #8b5cf6;
    }

    .l1s-sb-content {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      background: #0f172a;
      display: flex;
      flex-direction: column;
    }
    .l1s-sb-wrap {
      display: flex;
      flex-direction: column;
      gap: 8px;
      height: 100%;
      padding: 10px 12px;
      overflow-y: auto;
    }
    .l1s-sb-card {
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 8px;
      padding: 10px 12px;
      flex-shrink: 0;
    }
    .l1s-sb-stat-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
    }
    .l1s-sb-stat-item {
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid #334155;
      padding: 7px 9px;
      border-radius: 6px;
    }
    .l1s-sb-toolbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      padding: 7px 9px;
      background: rgba(30, 41, 59, 0.65);
      border: 1px solid #334155;
      border-radius: 8px;
      flex-shrink: 0;
    }
    .l1s-sb-sm-btn {
      background: #0f172a;
      border: 1px solid #334155;
      color: #94a3b8;
      font-size: 11.5px;
      padding: 4px 9px;
      border-radius: 5px;
      cursor: pointer;
      font-weight: 600;
      white-space: nowrap;
    }
    .l1s-sb-sm-btn:hover { border-color: #64748b; color: #f8fafc; }
    .l1s-sb-sm-btn.active {
      background: #7c3aed;
      border-color: #8b5cf6;
      color: #fff;
      font-weight: 700;
    }
    .l1s-sb-subtab {
      background: #1e293b;
      border: 1px solid #334155;
      color: #94a3b8;
      font-size: 12px;
      padding: 5px 11px;
      border-radius: 6px;
      cursor: pointer;
      font-weight: 600;
    }
    .l1s-sb-subtab.active { background: #3b82f6; border-color: #60a5fa; color: #fff; font-weight: 700; }

    .l1s-sb-search, .l1s-sb-select {
      background: #0f172a;
      border: 1px solid #334155;
      color: #f8fafc;
      padding: 4px 9px;
      border-radius: 6px;
      font-size: 11.5px;
      outline: none;
      min-width: 140px;
    }
    .l1s-sb-search:focus, .l1s-sb-select:focus { border-color: #8b5cf6; }
    .l1s-sb-select { cursor: pointer; max-width: 220px; }

    .l1s-sb-list-box {
      flex: 1;
      min-height: 180px;
      overflow-y: auto;
      border: 1px solid #334155;
      border-radius: 8px;
      background: rgba(15, 23, 42, 0.75);
    }
    .l1s-sb-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 10px 12px;
      min-height: 52px;
      border-bottom: 1px solid #1e293b;
    }
    .l1s-sb-row:hover { background: rgba(30, 41, 59, 0.68); }
    .l1s-sb-row-left {
      flex: 1;
      min-width: 0;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .l1s-sb-row-right {
      flex-shrink: 0;
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }
    .l1s-sb-icon-box {
      width: 32px;
      height: 32px;
      border-radius: 6px;
      background: rgba(30, 41, 59, 0.9);
      border: 1px solid #475569;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      overflow: hidden;
    }
    .l1s-sb-icon-box img { width: 28px; height: 28px; object-fit: contain; image-rendering: pixelated; }
    .l1s-sb-id {
      font-family: monospace;
      font-size: 10.5px;
      padding: 1px 5px;
      border-radius: 4px;
      background: #1e293b;
      border: 1px solid #334155;
      color: #94a3b8;
      font-weight: 700;
      flex-shrink: 0;
    }
    .l1s-sb-badge { font-size: 10px; padding: 1px 5px; border-radius: 4px; font-weight: 600; flex-shrink: 0; }
    .l1s-sb-tier { font-size: 10px; padding: 1px 5px; border-radius: 4px; font-weight: 700; flex-shrink: 0; }
    .l1s-sb-tier.t3 { background: rgba(245,158,11,0.2); color: #fbbf24; border: 1px solid rgba(245,158,11,0.45); }
    .l1s-sb-tier.t2 { background: rgba(168,85,247,0.2); color: #d8b4fe; border: 1px solid rgba(168,85,247,0.45); }
    .l1s-sb-tier.t1 { background: rgba(59,130,246,0.2); color: #93c5fd; border: 1px solid rgba(59,130,246,0.45); }
    .l1s-sb-tier.t0 { background: rgba(100,116,139,0.2); color: #94a3b8; border: 1px solid rgba(100,116,139,0.4); }
    .l1s-sb-name { font-size: 12.5px; font-weight: 700; color: #f8fafc; }
    .l1s-sb-name.blocked { color: #f87171; text-decoration: line-through; opacity: 0.85; }
    .l1s-sb-cnt {
      font-size: 11px;
      font-weight: 800;
      color: #fbbf24;
      background: rgba(245, 158, 11, 0.14);
      padding: 1px 6px;
      border-radius: 4px;
      flex-shrink: 0;
    }

    .l1s-sb-btn-drop {
      background: #b91c1c;
      color: #fff;
      border: 1px solid #ef4444;
      padding: 4px 9px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .l1s-sb-btn-drop:hover { background: #dc2626; }
    .l1s-sb-btn-block {
      background: #1e293b;
      color: #e2e8f0;
      border: 1px solid #64748b;
      padding: 4px 9px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .l1s-sb-btn-block:hover { background: #dc2626; border-color: #f87171; color: #fff; }
    .l1s-sb-btn-blockdrop {
      background: linear-gradient(135deg, #9333ea 0%, #dc2626 100%);
      color: #fff;
      border: 1px solid #f472b6;
      padding: 4px 9px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .l1s-sb-btn-blockdrop:hover { filter: brightness(1.1); }
    .l1s-sb-btn-unblock {
      background: rgba(16, 185, 129, 0.16);
      color: #34d399;
      border: 1px solid #10b981;
      padding: 4px 9px;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .l1s-sb-btn-unblock:hover { background: #059669; color: #fff; }
    .l1s-sb-btn-action {
      background: #059669;
      border: 1px solid #10b981;
      color: #fff;
      padding: 5px 10px;
      border-radius: 6px;
      font-size: 11.5px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }
    .l1s-sb-btn-action:hover { background: #047857; }
    .l1s-sb-btn-action.danger { background: #b91c1c; border-color: #ef4444; }
    .l1s-sb-btn-action.danger:hover { background: #dc2626; }
    .l1s-sb-empty { text-align: center; padding: 34px 16px; color: #94a3b8; font-size: 12.5px; line-height: 1.65; }

    @keyframes l1sRwFlip {
      0% { transform: rotateY(90deg) scale(0.92); opacity: 0.35; }
      100% { transform: rotateY(0deg) scale(1); opacity: 1; }
    }
    .l1s-rw-card {
      width: 96px;
      min-height: 96px;
      box-sizing: content-box;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 4px;
      border: 2px solid #6b5a3a;
      background: url(assets/ui/slot_bg.webp) center/100% 100% no-repeat, #1a160f;
      cursor: pointer;
      transition: border-color 0.15s, transform 0.12s;
      user-select: none;
    }
    .l1s-rw-card:hover { border-color: #ffd75e; transform: translateY(-1px); }
    .l1s-rw-card.open {
      border-color: #8f743c;
      animation: l1sRwFlip 0.24s ease-out;
    }

    @media (max-width: 700px) {
      .l1s-sb-stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
      .l1s-sb-hist-grid { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; gap: 6px !important; }
      .l1s-sb-tab { padding: 6px 10px; font-size: 11.5px; }
      .l1s-sb-row { flex-direction: column; align-items: stretch; gap: 7px; }
      .l1s-sb-row-right { justify-content: flex-end; }
      .l1s-sb-search, .l1s-sb-select { width: 100%; max-width: none; }
    }
    .l1s-sb-hist-grid {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 7px;
      margin-top: 8px;
    }
    .l1s-sb-hist-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      margin-top: 7px;
    }
    .l1s-sb-hist-chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 3px 7px;
      border-radius: 6px;
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid #334155;
      font-size: 11px;
      color: #e2e8f0;
    }
    .l1s-sb-hist-chip img {
      width: 16px;
      height: 16px;
      image-rendering: pixelated;
      object-fit: contain;
    }
  `;
  document.head.appendChild(style);

  // 6. Dock & Quick Bar (左下「黑名單」、右下「快捷」，可各自獨立拖曳)
  const dock = document.createElement('div');
  dock.id = 'l1s_sb_dock';

  const qdock = document.createElement('div');
  qdock.id = 'l1s_sb_qdock';

  const fab = document.createElement('div');
  fab.id = 'l1s_sb_fab';
  fab.textContent = '🚫 黑名單';
  fab.title = '開啟黑名單與戰利品視窗（拖曳可移動位置）';

  const qToggle = document.createElement('div');
  qToggle.id = 'l1s_sb_qtoggle';
  qToggle.textContent = '▾ 快捷';
  qToggle.title = '展開／收合戰鬥快捷列（拖曳可移動位置）';

  const qBar = document.createElement('div');
  qBar.id = 'l1s_sb_qbar';

  dock.appendChild(fab);
  qdock.appendChild(qToggle);
  qdock.appendChild(qBar);

  let _sbSuppressClickUntil = 0;
  function makeDraggableCorner(containerEl, handleEl, storageKey, alignRight) {
    const clampPos = (hPx, bottomPx) => {
      const r = handleEl.getBoundingClientRect();
      const rw = r.width || 88, rh = r.height || 28;
      return {
        h: Math.max(4, Math.min(Math.max(4, window.innerWidth - rw - 4), hPx)),
        bottom: Math.max(4, Math.min(Math.max(4, window.innerHeight - rh - 4), bottomPx))
      };
    };
    const applyPos = (hPx, bottomPx) => {
      const p = clampPos(hPx, bottomPx);
      if (alignRight) {
        containerEl.style.setProperty('right', Math.round(p.h) + 'px', 'important');
        containerEl.style.setProperty('left', 'auto', 'important');
      } else {
        containerEl.style.setProperty('left', Math.round(p.h) + 'px', 'important');
        containerEl.style.setProperty('right', 'auto', 'important');
      }
      containerEl.style.setProperty('bottom', Math.round(p.bottom) + 'px', 'important');
      containerEl.style.setProperty('top', 'auto', 'important');
      return p;
    };
    try {
      const rawPos = localStorage.getItem(storageKey);
      if (rawPos) {
        const p = JSON.parse(rawPos);
        const hVal = alignRight ? p.right : p.left;
        if (p && Number.isFinite(hVal) && Number.isFinite(p.bottom)) applyPos(hVal, p.bottom);
      }
    } catch (_) {}

    let drag = false, sx = 0, sy = 0, startH = 0, startB = 0, moved = false;
    handleEl.addEventListener('pointerdown', e => {
      if (e.button && e.button !== 0) return;
      const r = containerEl.getBoundingClientRect();
      drag = true; moved = false;
      sx = e.clientX; sy = e.clientY;
      startH = alignRight ? (window.innerWidth - r.right) : r.left;
      startB = window.innerHeight - r.bottom;
    });
    window.addEventListener('pointermove', e => {
      if (!drag) return;
      const dx = e.clientX - sx, dy = e.clientY - sy;
      if (!moved && Math.hypot(dx, dy) < 6) return;
      moved = true;
      applyPos(alignRight ? (startH - dx) : (startH + dx), startB - dy);
    });
    const stopDrag = () => {
      if (!drag) return;
      drag = false;
      if (moved) {
        _sbSuppressClickUntil = Date.now() + 260;
        const r = containerEl.getBoundingClientRect();
        const saved = alignRight
          ? { right: Math.round(window.innerWidth - r.right), bottom: Math.round(window.innerHeight - r.bottom) }
          : { left: Math.round(r.left), bottom: Math.round(window.innerHeight - r.bottom) };
        try { localStorage.setItem(storageKey, JSON.stringify(saved)); } catch (_) {}
      }
    };
    window.addEventListener('pointerup', stopDrag);
    window.addEventListener('pointercancel', stopDrag);
    window.addEventListener('resize', () => {
      const curH = alignRight ? parseFloat(containerEl.style.right) : parseFloat(containerEl.style.left);
      if (Number.isFinite(curH)) applyPos(curH, parseFloat(containerEl.style.bottom) || 10);
    });
  }
  makeDraggableCorner(dock, fab, 'l1s_sb_dock_pos', false);
  makeDraggableCorner(qdock, qToggle, 'l1s_sb_qdock_pos', true);

  function renderQuickBar() {
    if (!qBar.classList.contains('open')) return;
    const lootItems = _battleLoot.filter(x => x.id !== 40308).reduce((s, x) => s + x.qty, 0);
    const bagUsed = getBagUsedSlots();
    const blCnt = getBlockedCount();
    const gInfo = getGroundInfo();
    const inBat = isInBattle();
    const isPaused = !!(window.__game && typeof window.__game.isPaused === 'function' && window.__game.isPaused());
    const curZoom = (window.__game && typeof window.__game.getZoom === 'function') ? window.__game.getZoom() : 1.5;

    qBar.innerHTML = `
      <div class="l1s-sb-qb-row" style="justify-content:space-between; border-bottom:1px solid #334155; padding-bottom:5px;">
        <span style="font-weight:700; color:#93c5fd;">⚔️戰利品:${lootItems} ｜ 🎒背包:${bagUsed}/180 ｜ 🚫封鎖:${blCnt}</span>
      </div>
      <div class="l1s-sb-qb-row">
        <span style="color:#94a3b8;">🗺️縮放:</span>
        ${(window.__MAP_ZOOM_OPTS || [['遠 0.75x', 0.75], ['低 1x', 1], ['中遠 1.25x', 1.25], ['中 1.5x', 1.5], ['高 1.7x', 1.7]]).map(([lbl, zv]) => `<button class="l1s-sb-qb-btn qb-zoom ${Math.abs(curZoom - zv) < 0.02 ? 'primary' : ''}" data-z="${zv}">${lbl}</button>`).join('')}
      </div>
      <div class="l1s-sb-qb-row">
        <button class="l1s-sb-qb-btn danger" id="l1s_sb_qb_clean">🧹 清背包黑名單</button>
        <button class="l1s-sb-qb-btn danger" id="l1s_sb_qb_t0">⚪ 丟本局白裝</button>
        ${gInfo.blocked > 0 ? `<button class="l1s-sb-qb-btn danger" id="l1s_sb_qb_gbl">🔥 清地上黑(${gInfo.blocked})</button>` : ''}
        ${inBat ? `<button class="l1s-sb-qb-btn ${isPaused ? 'ok' : ''}" id="l1s_sb_qb_pause">${isPaused ? '▶ 繼續' : '⏸ 暫停'}</button>` : ''}
      </div>
    `;

    const bind = (id, fn) => {
      const el = qBar.querySelector('#' + id);
      if (el) el.onclick = fn;
    };

    bind('l1s_sb_qb_clean', () => {
      const res = cleanBagByBlacklist(null);
      if (res.totalDropped > 0 || res.groundCleared > 0) {
        showToast(`🧹 已丟棄背包 ${res.totalDropped} 件、清除地上 ${res.groundCleared} 個黑名單物！`);
      } else {
        showToast('ℹ️ 目前背包與地上沒有黑名單道具');
      }
      renderQuickBar();
      refreshModalIfOpen();
    });

    bind('l1s_sb_qb_t0', () => {
      const n = dropBattleTier0Equips();
      showToast(n > 0 ? `⚪ 已丟棄本局普通白裝共 ${n} 件！` : 'ℹ️ 本局目前沒有未鎖定的普通白裝');
      renderQuickBar();
      refreshModalIfOpen();
    });

    bind('l1s_sb_qb_gbl', () => {
      const n = (window.__game && typeof window.__game.clearGroundBlocked === 'function') ? window.__game.clearGroundBlocked() : 0;
      showToast(n > 0 ? `🔥 已銷毀地上 ${n} 個黑名單掉落物！` : 'ℹ️ 地上沒有黑名單掉落物');
      renderQuickBar();
      refreshModalIfOpen();
    });

    bind('l1s_sb_qb_pause', () => {
      if (window.__game && typeof window.__game.setPaused === 'function') {
        window.__game.setPaused(!isPaused);
      }
      renderQuickBar();
      refreshModalIfOpen();
    });

    qBar.querySelectorAll('.qb-zoom').forEach(b => {
      b.onclick = () => {
        const zv = Number(b.dataset.z);
        if (window.__game && typeof window.__game.setZoom === 'function') {
          window.__game.setZoom(zv);
        }
        showToast(`🗺️ 地圖縮放已切換為 ${b.textContent}`);
        renderQuickBar();
      };
    });
  }

  let qTimer = null;
  qToggle.onclick = () => {
    if (Date.now() < _sbSuppressClickUntil) return;
    const isOpen = qBar.classList.toggle('open');
    qToggle.classList.toggle('open', isOpen);
    qToggle.textContent = isOpen ? '▴ 收起' : '▾ 快捷';
    if (isOpen) {
      renderQuickBar();
      if (qTimer) clearInterval(qTimer);
      qTimer = setInterval(renderQuickBar, 800);
    } else if (qTimer) {
      clearInterval(qTimer);
      qTimer = null;
    }
  };

  // 7. Embedded Console Panel Shell (整合進控制台「戰利品 / 黑名單」分頁)
  const modal = document.createElement('div');
  modal.id = 'l1s_sb_embed';
  modal.innerHTML = `
    <div class="l1s-sb-head" style="padding:7px 12px;">
      <div class="l1s-sb-title">
        <span>🚫 戰鬥黑名單與戰利品</span>
      </div>
      <div class="l1s-sb-head-actions">
        <button class="l1s-sb-sm-btn" id="l1s_sb_pause_btn" style="display:none;">⏸ 暫停戰鬥</button>
        <button class="l1s-sb-close" id="l1s_sb_close_btn" style="display:none;width:28px;height:28px;border:1px solid #475569;border-radius:6px;color:#e2e8f0;cursor:pointer;font-weight:700;">✕</button>
      </div>
    </div>
    <div class="l1s-sb-tabs">
      <button class="l1s-sb-tab active" data-sbtab="loot">⚔️ 戰局戰利品</button>
      <button class="l1s-sb-tab" data-sbtab="bl">🗑️ 背包與黑名單</button>
      <button class="l1s-sb-tab" data-sbtab="drop">🔍 掉寶查詢與封鎖</button>
      <button class="l1s-sb-tab" data-sbtab="hist">📊 近5場戰績</button>
    </div>
    <div class="l1s-sb-content" id="l1s_sb_content"></div>
  `;

  let activeTab = 'loot';
  let modalTimer = null;
  let _mountedHost = null;
  const contentEl = modal.querySelector('#l1s_sb_content');
  const pauseBtn = modal.querySelector('#l1s_sb_pause_btn');

  function isLootBlVisible() {
    return !!(_mountedHost && _mountedHost.isConnected && modal.parentNode === _mountedHost);
  }

  function updatePauseHeader() {
    const inBat = isInBattle();
    if (!inBat) {
      pauseBtn.style.display = 'none';
      return;
    }
    pauseBtn.style.display = 'inline-block';
    const pausedNow = !!(window.__game && typeof window.__game.isPaused === 'function' && window.__game.isPaused());
    pauseBtn.textContent = pausedNow ? '▶ 繼續戰鬥' : '⏸ 暫停戰鬥';
    pauseBtn.classList.toggle('active', pausedNow);
  }

  pauseBtn.onclick = () => {
    if (window.__game && typeof window.__game.setPaused === 'function') {
      const cur = !!window.__game.isPaused();
      window.__game.setPaused(!cur);
      updatePauseHeader();
    }
  };

  // Tab 1 State: Live Combat Loot
  let lootFilter = 'all';
  let lootLastSig = '';

  function renderTabLoot(force) {
    updatePauseHeader();
    const invArr = getInv();
    const bagUsed = getBagUsedSlots();
    const blCnt = getBlockedCount();
    const gInfo = getGroundInfo();
    const inBat = isInBattle();

    const enriched = _battleLoot.map(rec => {
      const def = getItemDef(rec.id);
      const isGold = rec.id === 40308;
      let bagAvail = 0;
      let bagHasEq = false;
      let bagHasLk = false;
      if (!isGold) {
        for (const slot of invArr) {
          if (!slot || Number(slot.id) !== rec.id || Number(slot.ench || 0) !== rec.ench) continue;
          if (slot.eq) bagHasEq = true;
          else if (slot.lk) bagHasLk = true;
          else bagAvail += Number(slot.n || 1);
        }
      }
      return {
        uid: rec.uid,
        id: rec.id,
        ench: rec.ench,
        name: rec.name,
        cat: rec.cat,
        qty: rec.qty,
        def,
        isGold,
        bagAvail,
        bagHasEq,
        bagHasLk,
        blocked: isGold ? false : isBlacklisted(rec.id, rec.name)
      };
    });

    const sig = `${lootFilter}|${inBat ? 1 : 0}|${bagUsed}|${blCnt}|${gInfo.total}:${gInfo.blocked}|` +
      enriched.map(x => `${x.uid}:${x.qty}:${x.bagAvail}:${x.bagHasEq ? 1 : 0}:${x.bagHasLk ? 1 : 0}:${x.blocked ? 1 : 0}`).join('|');

    if (!force && sig === lootLastSig) return;
    lootLastSig = sig;

    const goldRec = enriched.find(x => x.isGold);
    const goldQty = goldRec ? goldRec.qty : 0;
    const itemCount = enriched.filter(x => !x.isGold).reduce((s, x) => s + x.qty, 0);
    const kindCount = enriched.filter(x => !x.isGold).length;

    const counts = { all: enriched.length, gold: 0, equip: 0, scroll: 0, material: 0, potion: 0, other: 0 };
    for (const x of enriched) {
      if (counts[x.cat] != null) counts[x.cat]++;
    }

    const filtered = enriched.filter(x => lootFilter === 'all' || x.cat === lootFilter);

    let rowsHtml = '';
    if (filtered.length === 0) {
      rowsHtml = `
        <div class="l1s-sb-empty">
          ⚔️ <b>本局目前尚未撿取到符合條件的戰利品</b><br>
          <span style="font-size:11px; color:#64748b;">
            • 打怪撿到的所有金幣、裝備、卷軸、材料與藥水都會即時顯示在這裡（無任何配額或天花板限制）。<br>
            • 任何不想要的掉落物，可直接按右側「🗑️ 丟棄」或「🚫+🗑️ 封鎖並丟棄」，之後怪物也不會再掉！
          </span>
        </div>
      `;
    } else {
      rowsHtml = filtered.map(item => {
        if (item.isGold) {
          return `
            <div class="l1s-sb-row" style="background: rgba(245, 158, 11, 0.08);">
              <div class="l1s-sb-row-left">
                <div class="l1s-sb-icon-box"><img src="${GH_ASSETS}icons/40308.png" onerror="this.style.display='none'"></div>
                <div style="min-width:0; flex:1;">
                  <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                    <span class="l1s-sb-name" style="color:#fbbf24;">金幣 +${item.qty.toLocaleString()}</span>
                    ${catBadgeHtml('gold')}
                  </div>
                  <div style="font-size:10.5px; color:#94a3b8; margin-top:2px;">ID: 40308 ｜ 本局累計拾取金幣（無上限）</div>
                </div>
              </div>
              <div class="l1s-sb-row-right">
                <span style="font-size:11px; color:#94a3b8;">💰 自動入袋</span>
              </div>
            </div>
          `;
        }

        const enchStr = item.ench > 0 ? `+${item.ench} ` : '';
        const nameCol = item.ench >= 7 ? '#fbbf24' : (item.ench >= 4 ? '#c084fc' : '#f8fafc');
        const tierHtml = item.cat === 'equip' ? tierBadgeHtml(item.id, null) : '';

        let sub = `ID: ${item.id} ｜ 背包可丟: ${item.bagAvail}`;
        if (item.def) {
          if (item.def.kind === 'weapon') sub += ` ｜ 傷 ${item.def.dmgS || 0}/${item.def.dmgL || 0}`;
          else if (item.def.kind === 'armor') sub += ` ｜ AC ${item.def.ac != null ? item.def.ac : '-'}`;
        }

        let btns = '';
        if (item.bagAvail === 0 && item.bagHasLk) {
          btns += `<button class="l1s-sb-sm-btn" disabled style="opacity:0.5;cursor:not-allowed;">🔒 已上鎖</button>`;
        } else if (item.bagAvail === 0 && item.bagHasEq) {
          btns += `<button class="l1s-sb-sm-btn" disabled style="opacity:0.5;cursor:not-allowed;">🟢 穿戴中</button>`;
        } else if (item.bagAvail > 0) {
          if (item.qty > 1) {
            btns += `<button class="l1s-sb-btn-drop act-drop-1" data-uid="${item.uid}">🗑️ 丟 1</button>`;
            btns += `<button class="l1s-sb-btn-drop act-drop-all" data-uid="${item.uid}" data-qty="${item.qty}">全丟(${item.qty})</button>`;
          } else {
            btns += `<button class="l1s-sb-btn-drop act-drop-1" data-uid="${item.uid}">🗑️ 丟棄</button>`;
          }
        }

        if (item.blocked) {
          btns += `<button class="l1s-sb-btn-unblock act-unblock" data-id="${item.id}" data-name="${escHtml(item.name)}">✅ 已封鎖(解除)</button>`;
        } else {
          btns += `<button class="l1s-sb-btn-block act-block-only" data-id="${item.id}" data-name="${escHtml(item.name)}" title="加入黑名單，之後不再掉落且清除地上物（保留目前身上已有）">🚫 僅封鎖</button>`;
          if (item.bagAvail > 0) {
            btns += `<button class="l1s-sb-btn-blockdrop act-block-drop" data-uid="${item.uid}" data-id="${item.id}" data-name="${escHtml(item.name)}" title="加入黑名單並立即丟棄身上與地上所有未鎖定副本">🚫+🗑️ 封鎖並丟棄</button>`;
          }
        }

        return `
          <div class="l1s-sb-row">
            <div class="l1s-sb-row-left">
              <div class="l1s-sb-icon-box"><img src="${iconSrc(item.id)}" onerror="this.style.display='none'"></div>
              <div style="min-width:0; flex:1;">
                <div style="display:flex; align-items:center; gap:5px; flex-wrap:wrap;">
                  <span class="l1s-sb-name ${item.blocked ? 'blocked' : ''}" style="color:${item.blocked ? '#f87171' : nameCol};">${escHtml(enchStr + item.name)}</span>
                  <span class="l1s-sb-cnt">×${item.qty}</span>
                  ${catBadgeHtml(item.cat)}
                  ${tierHtml}
                  ${item.blocked ? '<span class="l1s-sb-badge" style="background:rgba(239,68,68,0.2);color:#f87171;border:1px solid rgba(239,68,68,0.4);">🚫 已封鎖</span>' : ''}
                </div>
                <div style="font-size:10.5px; color:#94a3b8; margin-top:2px;">${escHtml(sub)}</div>
              </div>
            </div>
            <div class="l1s-sb-row-right">${btns}</div>
          </div>
        `;
      }).join('');
    }

    const bindBlListBtns = (scope) => {
      scope.querySelectorAll('.bl-drop-btn').forEach(b => {
        b.onclick = () => {
          const res = cleanBagByBlacklist(Number(b.dataset.id));
          showToast(res.totalDropped > 0
            ? `🗑️ 已丟棄「${b.dataset.name}」×${res.totalDropped}`
            : `⚠️ 無法丟棄「${b.dataset.name}」（可能已穿戴、上鎖或受 +7 保護）`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-block-btn').forEach(b => {
        b.onclick = () => {
          addToBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`🚫 已封鎖「${b.dataset.name}」`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-blockdrop-btn').forEach(b => {
        b.onclick = () => {
          const id = Number(b.dataset.id);
          addToBlacklist(id, b.dataset.name);
          const res = cleanBagByBlacklist(id);
          showToast(`🚫+🗑️ 已封鎖「${b.dataset.name}」並丟棄 ${res.totalDropped} 件`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-unblock-btn').forEach(b => {
        b.onclick = () => {
          removeFromBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`✅ 已解除「${b.dataset.name}」封鎖`);
          renderTabBlacklist(!!listOnly);
        };
      });
    };

    const existingList = listOnly ? contentEl.querySelector('#l1s_sb_bl_list') : null;
    if (existingList) {
      existingList.innerHTML = rowsHtml + truncNote;
      bindBlListBtns(existingList);
      return;
    }

    contentEl.innerHTML = `
      <div class="l1s-sb-wrap">
        <div class="l1s-sb-card" style="border-color: rgba(139, 92, 246, 0.45);">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; flex-wrap:wrap; gap:6px;">
            <span style="font-size:13px; font-weight:700; color:#a78bfa;">⚔️ 戰局即時戰利品追蹤（單機無限制版）</span>
            <span style="font-size:10.5px; padding:2px 8px; border-radius:4px; background:${inBat ? 'rgba(16,185,129,0.2)' : 'rgba(148,163,184,0.2)'}; color:${inBat ? '#34d399' : '#94a3b8'}; font-weight:700;">
              ${inBat ? '🟢 戰鬥進行中' : '⚪ 村莊整備中'}
            </span>
          </div>
          <div class="l1s-sb-stat-grid">
            <div class="l1s-sb-stat-item">
              <div style="font-size:10px; color:#94a3b8;">⚔️ 本局獲得道具</div>
              <div style="font-size:14.5px; font-weight:700; color:#f8fafc; margin-top:2px;">${itemCount} <span style="font-size:10.5px;color:#94a3b8;font-weight:normal;">件 (${kindCount}種)</span></div>
              <div style="font-size:9.5px; color:#34d399; margin-top:2px;">無任何掉寶上限</div>
            </div>
            <div class="l1s-sb-stat-item" style="border-color: rgba(245, 158, 11, 0.4);">
              <div style="font-size:10px; color:#94a3b8;">💰 本局金幣</div>
              <div style="font-size:14.5px; font-weight:700; color:#fbbf24; margin-top:2px;">+${goldQty.toLocaleString()}</div>
              <div style="font-size:9.5px; color:#fcd34d; margin-top:2px;">100% 原生倍率</div>
            </div>
            <div class="l1s-sb-stat-item" style="border-color: ${bagUsed >= 175 ? '#ef4444' : '#334155'};">
              <div style="font-size:10px; color:#94a3b8;">🎒 背包使用格數</div>
              <div style="font-size:14.5px; font-weight:700; color:${bagUsed >= 175 ? '#f87171' : '#60a5fa'}; margin-top:2px;">${bagUsed} / 180</div>
              <div style="font-size:9.5px; color:#94a3b8; margin-top:2px;">尚餘 ${Math.max(0, 180 - bagUsed)} 格</div>
            </div>
            <div class="l1s-sb-stat-item" style="border-color: rgba(239, 68, 68, 0.35);">
              <div style="font-size:10px; color:#94a3b8;">🚫 黑名單封鎖</div>
              <div style="font-size:14.5px; font-weight:700; color:#f87171; margin-top:2px;">${blCnt} <span style="font-size:10.5px;color:#94a3b8;font-weight:normal;">種</span></div>
              <div style="font-size:9.5px; color:#fca5a5; margin-top:2px;">源頭＋地上雙攔截</div>
            </div>
          </div>
        </div>

        <div class="l1s-sb-toolbar">
          <div style="display:flex; gap:4px; flex-wrap:wrap;">
            ${[
              ['all', '全部'], ['gold', '💰 金幣'], ['equip', '⚔️ 裝備'],
              ['scroll', '📜 卷軸'], ['material', '🪵 材料'], ['potion', '🧪 藥水'], ['other', '📦 其他']
            ].map(([k, lbl]) => `
              <button class="l1s-sb-sm-btn l1s-loot-flt ${lootFilter === k ? 'active' : ''}" data-flt="${k}">${lbl} (${counts[k] || 0})</button>
            `).join('')}
          </div>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="l1s-sb-btn-action danger" id="l1s_sb_drop_t0">🧹 丟棄本局白裝</button>
            <button class="l1s-sb-btn-action danger" id="l1s_sb_clean_bl_loot">🔥 依黑名單清包</button>
            <button class="l1s-sb-sm-btn" id="l1s_sb_loot_ref">🔄 刷新</button>
          </div>
        </div>

        ${gInfo.total > 0 ? `
          <div style="background:rgba(245,158,11,0.12); border:1px solid rgba(245,158,11,0.45); border-radius:8px; padding:8px 10px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; flex-shrink:0;">
            <div style="font-size:11.5px; color:#fde68a; flex:1; min-width:180px;">
              📦 地上共有 <b>${gInfo.total}</b> 個未拾取掉落物${gInfo.blocked > 0 ? `（含 <b style="color:#f87171;">${gInfo.blocked} 個黑名單物</b>）` : ''}
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              ${gInfo.total - gInfo.blocked > 0 ? `<button class="l1s-sb-btn-block" id="l1s_sb_pull_g">🧲 吸到腳下 (${gInfo.total - gInfo.blocked})</button>` : ''}
              ${gInfo.blocked > 0 ? `<button class="l1s-sb-btn-drop" id="l1s_sb_clear_gbl">🔥 銷毀地上黑名單 (${gInfo.blocked})</button>` : ''}
            </div>
          </div>
        ` : ''}

        <div class="l1s-sb-list-box">${rowsHtml}</div>
      </div>
    `;

    contentEl.querySelectorAll('.l1s-loot-flt').forEach(b => {
      b.onclick = () => { lootFilter = b.dataset.flt; renderTabLoot(true); };
    });

    const refBtn = contentEl.querySelector('#l1s_sb_loot_ref');
    if (refBtn) refBtn.onclick = () => renderTabLoot(true);

    const t0Btn = contentEl.querySelector('#l1s_sb_drop_t0');
    if (t0Btn) {
      t0Btn.onclick = () => {
        const n = dropBattleTier0Equips();
        showToast(n > 0 ? `🧹 已丟棄本局普通白裝共 ${n} 件！` : 'ℹ️ 本局目前沒有可丟棄的普通白裝');
        renderTabLoot(true);
      };
    }

    const cleanBlBtn = contentEl.querySelector('#l1s_sb_clean_bl_loot');
    if (cleanBlBtn) {
      cleanBlBtn.onclick = () => {
        const res = cleanBagByBlacklist(null);
        showToast((res.totalDropped > 0 || res.groundCleared > 0)
          ? `🔥 已清理背包 ${res.totalDropped} 件、地上 ${res.groundCleared} 個黑名單物！`
          : 'ℹ️ 目前背包與地上沒有黑名單物品');
        renderTabLoot(true);
      };
    }

    const pullGBtn = contentEl.querySelector('#l1s_sb_pull_g');
    if (pullGBtn) {
      pullGBtn.onclick = () => {
        const n = (window.__game && typeof window.__game.pullGroundItems === 'function') ? window.__game.pullGroundItems() : 0;
        showToast(n > 0 ? `🧲 已將 ${n} 個物品吸到腳下！` : 'ℹ️ 地上沒有物品');
        setTimeout(() => renderTabLoot(true), 200);
      };
    }

    const clrGblBtn = contentEl.querySelector('#l1s_sb_clear_gbl');
    if (clrGblBtn) {
      clrGblBtn.onclick = () => {
        const n = (window.__game && typeof window.__game.clearGroundBlocked === 'function') ? window.__game.clearGroundBlocked() : 0;
        showToast(n > 0 ? `🔥 已銷毀地上 ${n} 個黑名單物！` : 'ℹ️ 地上沒有黑名單物');
        renderTabLoot(true);
      };
    }

    contentEl.querySelectorAll('.act-drop-1').forEach(b => {
      b.onclick = () => {
        const res = discardBattleRecord(b.dataset.uid, 1);
        if (res.dropped > 0) showToast(`🗑️ 已丟棄「${res.name}」×${res.dropped}`);
        else if (res.reason === 'locked') showToast('🔒 該道具已上鎖，請先解鎖');
        else if (res.reason === 'equipped') showToast('🟢 該裝備穿戴中，請先脫下');
        renderTabLoot(true);
      };
    });

    contentEl.querySelectorAll('.act-drop-all').forEach(b => {
      b.onclick = () => {
        const res = discardBattleRecord(b.dataset.uid, Number(b.dataset.qty || 1));
        if (res.dropped > 0) showToast(`🗑️ 已全部丟棄「${res.name}」×${res.dropped}`);
        renderTabLoot(true);
      };
    });

    contentEl.querySelectorAll('.act-block-only').forEach(b => {
      b.onclick = () => {
        const id = Number(b.dataset.id);
        const nm = b.dataset.name;
        addToBlacklist(id, nm);
        const g = (window.__game && typeof window.__game.clearGroundBlocked === 'function') ? window.__game.clearGroundBlocked() : 0;
        showToast(`🚫 已封鎖「${nm}」${g > 0 ? `（並清除地上 ${g} 個）` : '（怪物與地面不再掉落）'}`);
        renderTabLoot(true);
      };
    });

    contentEl.querySelectorAll('.act-block-drop').forEach(b => {
      b.onclick = () => {
        const id = Number(b.dataset.id);
        const nm = b.dataset.name;
        addToBlacklist(id, nm);
        const bagDrop = discardFromBag(id, null, null, false);
        const gDrop = (window.__game && typeof window.__game.clearGroundBlocked === 'function') ? window.__game.clearGroundBlocked() : 0;
        for (let i = _battleLoot.length - 1; i >= 0; i--) {
          if (_battleLoot[i].id === id) _battleLoot.splice(i, 1);
        }
        showToast(`🚫+🗑️ 已封鎖「${nm}」並丟棄 ${bagDrop} 件${gDrop > 0 ? `、清地上 ${gDrop} 個` : ''}`);
        renderTabLoot(true);
      };
    });

    contentEl.querySelectorAll('.act-unblock').forEach(b => {
      b.onclick = () => {
        removeFromBlacklist(Number(b.dataset.id), b.dataset.name);
        showToast(`✅ 已解除「${b.dataset.name}」黑名單封鎖`);
        renderTabLoot(true);
      };
    });
  }

  // Tab 2 State: Bag & Blacklist Catalog
  let blSubTab = 'inv'; // 'inv' | 'catalog'
  let blCat = 'all';
  let blTier = 'all';
  let blSort = 'id';
  let blOnlyBlocked = true; // 預設「僅看已封鎖」，且不記憶
  let blQuery = '';

  function buildFullCatalog(bagCountMap) {
    const map = new Map();
    const upsert = (id, name, maxChance) => {
      const numId = Number(id);
      if (!numId || numId === 40308) return;
      const ex = map.get(numId);
      const def = getItemDef(numId);
      const nm = name || (def && def.name) || (ex && ex.name) || ('道具 #' + numId);
      const mc = Math.max((ex && ex.maxChance) || 0, Number(maxChance || 0));
      map.set(numId, { id: numId, name: nm, def, maxChance: mc });
    };

    try {
      if (typeof DATA !== 'undefined' && Array.isArray(DATA.monsters)) {
        for (const m of DATA.monsters) {
          if (!Array.isArray(m.drops)) continue;
          for (const d of m.drops) {
            if (d && d.item != null) upsert(d.item, d.name, d._origChance != null ? d._origChance : d.chance);
          }
        }
      }
    } catch (e) {}

    try {
      if (typeof ITEMS !== 'undefined') {
        for (const k of Object.keys(ITEMS)) {
          const it = ITEMS[k];
          if (it && it.id != null) upsert(it.id, it.name, 0);
        }
      }
    } catch (e) {}

    for (const k of Object.keys(_noPick)) {
      if (/^\d+$/.test(k)) {
        upsert(Number(k), typeof _noPick[k] === 'string' ? _noPick[k] : null, 0);
      }
    }

    const list = [];
    map.forEach(entry => {
      const cat = getItemCategory(entry.id, entry.def, entry.name);
      list.push({
        id: entry.id,
        name: entry.name,
        def: entry.def,
        cat,
        maxChance: entry.maxChance,
        count: bagCountMap.get(entry.id) || 0,
        blocked: isBlacklisted(entry.id, entry.name)
      });
    });
    return list;
  }

  function renderTabBlacklist(listOnly) {
    updatePauseHeader();
    const invArr = getInv();
    const bagCountMap = new Map();
    const bagGroups = new Map();

    for (const slot of invArr) {
      if (!slot || slot.id == null || Number(slot.id) === 40308) continue;
      const numId = Number(slot.id);
      const qty = Number(slot.n || 1);
      bagCountMap.set(numId, (bagCountMap.get(numId) || 0) + qty);
      const nm = getItemName(numId);
      const def = getItemDef(numId);
      const cat = getItemCategory(numId, def, nm);
      if (!bagGroups.has(numId)) {
        bagGroups.set(numId, {
          id: numId,
          name: nm,
          def,
          cat,
          maxChance: 0,
          count: 0,
          blocked: isBlacklisted(numId, nm)
        });
      }
      bagGroups.get(numId).count += qty;
    }

    const source = blSubTab === 'inv' ? Array.from(bagGroups.values()) : buildFullCatalog(bagCountMap);
    const q = blQuery.trim().toLowerCase();

    const searchFiltered = source.filter(it => {
      if (blSubTab === 'catalog' && blOnlyBlocked && !it.blocked) return false;
      if (q) {
        if (!it.name.toLowerCase().includes(q) && !String(it.id).includes(q)) return false;
      }
      return true;
    });

    const catCnt = { all: 0, equip: 0, scroll: 0, material: 0, potion: 0, other: 0 };
    const tierCnt = { all: 0, '3': 0, '2': 0, '1': 0, '0': 0 };
    for (const it of searchFiltered) {
      catCnt.all++;
      if (catCnt[it.cat] != null) catCnt[it.cat]++;
      if (blSubTab === 'catalog' && it.cat === 'equip') {
        const tk = String(evaluateEquipTier(it.id, it.maxChance));
        it._tk = tk;
        tierCnt.all++;
        if (tierCnt[tk] != null) tierCnt[tk]++;
      }
    }

    const finalItems = searchFiltered.filter(it => {
      if (blCat !== 'all' && it.cat !== blCat) return false;
      if (blSubTab === 'catalog' && blTier !== 'all') {
        if (it.cat !== 'equip' || it._tk !== blTier) return false;
      }
      return true;
    });

    if (blSort === 'count' && blSubTab === 'inv') {
      finalItems.sort((a, b) => (b.count - a.count) || (a.id - b.id));
    } else {
      finalItems.sort((a, b) => a.id - b.id);
    }

    const showTierBar = blSubTab === 'catalog' && (blCat === 'all' || blCat === 'equip');

    const rowsHtml = finalItems.length === 0
      ? `<div class="l1s-sb-empty">${blSubTab === 'inv' ? '🎒 背包目前沒有符合條件的物品' : '🔍 找不到符合條件的道具'}</div>`
      : finalItems.slice(0, 400).map(it => {
        const tierHtml = (blSubTab === 'catalog' && it.cat === 'equip') ? tierBadgeHtml(it.id, it.maxChance) : '';
        const cntHtml = it.count > 0 ? `<span class="l1s-sb-cnt">×${it.count}</span>` : '';
        let rightBtns = '';
        if (it.count > 0) {
          rightBtns += `<button class="l1s-sb-btn-drop bl-drop-btn" data-id="${it.id}" data-name="${escHtml(it.name)}">🗑️ 丟棄(${it.count})</button>`;
        }
        if (it.blocked) {
          rightBtns += `<button class="l1s-sb-btn-unblock bl-unblock-btn" data-id="${it.id}" data-name="${escHtml(it.name)}">✅ 已封鎖(解除)</button>`;
        } else {
          if (it.count > 0) {
            rightBtns += `<button class="l1s-sb-btn-blockdrop bl-blockdrop-btn" data-id="${it.id}" data-name="${escHtml(it.name)}">🚫+🗑️ 封鎖並丟棄</button>`;
          } else {
            rightBtns += `<button class="l1s-sb-btn-block bl-block-btn" data-id="${it.id}" data-name="${escHtml(it.name)}">🚫 封鎖不撿</button>`;
          }
        }
        return `
          <div class="l1s-sb-row">
            <div class="l1s-sb-row-left">
              <div class="l1s-sb-icon-box"><img src="${iconSrc(it.id)}" onerror="this.style.display='none'"></div>
              <span class="l1s-sb-id">#${it.id}</span>
              ${catBadgeHtml(it.cat)}
              ${tierHtml}
              <span class="l1s-sb-name ${it.blocked ? 'blocked' : ''}">${escHtml(it.name)}</span>
              ${cntHtml}
            </div>
            <div class="l1s-sb-row-right">${rightBtns}</div>
          </div>
        `;
      }).join('');

    const truncNote = finalItems.length > 400
      ? `<div style="padding:8px 12px; text-align:center; font-size:11px; color:#94a3b8; background:#1e293b;">顯示前 400 筆（共 ${finalItems.length} 筆），請使用搜尋或分類縮窄範圍</div>`
      : '';

    const bindBlListBtns = (scope) => {
      scope.querySelectorAll('.bl-drop-btn').forEach(b => {
        b.onclick = () => {
          const res = cleanBagByBlacklist(Number(b.dataset.id));
          showToast(res.totalDropped > 0
            ? `🗑️ 已丟棄「${b.dataset.name}」×${res.totalDropped}`
            : `⚠️ 無法丟棄「${b.dataset.name}」（可能已穿戴、上鎖或受 +7 保護）`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-block-btn').forEach(b => {
        b.onclick = () => {
          addToBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`🚫 已封鎖「${b.dataset.name}」`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-blockdrop-btn').forEach(b => {
        b.onclick = () => {
          const id = Number(b.dataset.id);
          addToBlacklist(id, b.dataset.name);
          const res = cleanBagByBlacklist(id);
          showToast(`🚫+🗑️ 已封鎖「${b.dataset.name}」並丟棄 ${res.totalDropped} 件`);
          renderTabBlacklist(!!listOnly);
        };
      });
      scope.querySelectorAll('.bl-unblock-btn').forEach(b => {
        b.onclick = () => {
          removeFromBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`✅ 已解除「${b.dataset.name}」封鎖`);
          renderTabBlacklist(!!listOnly);
        };
      });
    };

    const existingList = listOnly ? contentEl.querySelector('#l1s_sb_bl_list') : null;
    if (existingList) {
      existingList.innerHTML = rowsHtml + truncNote;
      bindBlListBtns(existingList);
      return;
    }

    contentEl.innerHTML = `
      <div class="l1s-sb-wrap">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; flex-shrink:0;">
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="l1s-sb-subtab ${blSubTab === 'inv' ? 'active' : ''}" id="l1s_sb_sub_inv">📦 身上背包 (${bagGroups.size})</button>
            <button class="l1s-sb-subtab ${blSubTab === 'catalog' ? 'active' : ''}" id="l1s_sb_sub_cat">🚫 黑名單設定 (${getBlockedCount()})</button>
          </div>
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <label style="display:flex; align-items:center; gap:5px; font-size:11.5px; color:#cbd5e1; cursor:pointer;">
              <input type="checkbox" id="l1s_sb_chk_p7" ${_protectPlus7 ? 'checked' : ''} style="accent-color:#7c3aed; cursor:pointer;">
              <span>🛡️ 清包保護 +7 以上</span>
            </label>
            <button class="l1s-sb-btn-action danger" id="l1s_sb_clean_now">🧹 依黑名單一鍵清包</button>
          </div>
        </div>

        <div class="l1s-sb-toolbar">
          <div style="display:flex; gap:4px; flex-wrap:wrap;">
            ${[
              ['all', '全部'], ['equip', '⚔️ 裝備'], ['scroll', '📜 卷軸'],
              ['material', '🪵 材料'], ['potion', '🧪 藥水'], ['other', '📦 其他']
            ].map(([k, lbl]) => `
              <button class="l1s-sb-sm-btn bl-cat-btn ${blCat === k ? 'active' : ''}" data-cat="${k}">${lbl} (${catCnt[k] || 0})</button>
            `).join('')}
          </div>
          <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
            <input type="text" class="l1s-sb-search" id="l1s_sb_bl_search" value="${escHtml(blQuery)}" placeholder="🔍 搜尋 #編號 / 名稱...">
            <button class="l1s-sb-sm-btn ${blSort === 'id' ? 'active' : ''}" id="l1s_sb_sort_id">🔢 編號</button>
            ${blSubTab === 'inv'
              ? `<button class="l1s-sb-sm-btn ${blSort === 'count' ? 'active' : ''}" id="l1s_sb_sort_cnt">📊 數量</button>`
              : `<button class="l1s-sb-sm-btn ${blOnlyBlocked ? 'active' : ''}" id="l1s_sb_only_bl">🚫 僅看已封鎖</button>`
            }
          </div>
          ${showTierBar ? `
            <div style="width:100%; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; padding-top:6px; border-top:1px dashed #334155;">
              <div style="display:flex; gap:4px; flex-wrap:wrap; align-items:center;">
                <span style="font-size:11px; color:#94a3b8;">裝備階級：</span>
                ${[
                  ['all', '全部'], ['3', '👑 神裝'], ['2', '💎 高級'], ['1', '🔹 實用'], ['0', '⚪ 白裝']
                ].map(([tk, lbl]) => `
                  <button class="l1s-sb-sm-btn bl-tier-btn ${blTier === tk ? 'active' : ''}" data-tier="${tk}">${lbl} (${tierCnt[tk] || 0})</button>
                `).join('')}
              </div>
              <div style="display:flex; gap:5px; flex-wrap:wrap;">
                <button class="l1s-sb-sm-btn" id="l1s_sb_clear_all" style="border-color:#ef4444;color:#fca5a5;">🧹 清空黑名單</button>
              </div>
            </div>
          ` : (blSubTab === 'catalog' ? `
            <div style="width:100%; display:flex; justify-content:flex-end; gap:5px; padding-top:6px; border-top:1px dashed #334155;">
              <button class="l1s-sb-sm-btn" id="l1s_sb_clear_all" style="border-color:#ef4444;color:#fca5a5;">🧹 清空黑名單</button>
            </div>
          ` : '')}
        </div>

        <div class="l1s-sb-list-box" id="l1s_sb_bl_list">${rowsHtml}${truncNote}</div>
      </div>
    `;

    contentEl.querySelector('#l1s_sb_sub_inv').onclick = () => { blSubTab = 'inv'; renderTabBlacklist(); };
    contentEl.querySelector('#l1s_sb_sub_cat').onclick = () => { blSubTab = 'catalog'; blSort = 'id'; blOnlyBlocked = true; renderTabBlacklist(); };

    contentEl.querySelector('#l1s_sb_chk_p7').onchange = (e) => {
      _protectPlus7 = !!e.target.checked;
      try { localStorage.setItem(STORAGE_P7_KEY, _protectPlus7 ? '1' : '0'); } catch (_) {}
    };

    contentEl.querySelector('#l1s_sb_clean_now').onclick = () => {
      const res = cleanBagByBlacklist(null);
      showToast((res.totalDropped > 0 || res.groundCleared > 0)
        ? `🧹 已丟棄背包 ${res.totalDropped} 件、地上 ${res.groundCleared} 個黑名單物！`
        : 'ℹ️ 目前背包與地上沒有黑名單道具');
      renderTabBlacklist();
    };

    contentEl.querySelectorAll('.bl-cat-btn').forEach(b => {
      b.onclick = () => {
        blCat = b.dataset.cat;
        if (blCat !== 'all' && blCat !== 'equip') blTier = 'all';
        renderTabBlacklist();
      };
    });

    contentEl.querySelectorAll('.bl-tier-btn').forEach(b => {
      b.onclick = () => {
        blTier = b.dataset.tier;
        if (blTier !== 'all' && blCat === 'all') blCat = 'equip';
        renderTabBlacklist();
      };
    });

    const sInp = contentEl.querySelector('#l1s_sb_bl_search');
    bindSearchIme(sInp, v => { blQuery = v; }, () => renderTabBlacklist(true));

    const sId = contentEl.querySelector('#l1s_sb_sort_id');
    if (sId) sId.onclick = () => { blSort = 'id'; renderTabBlacklist(); };
    const sCnt = contentEl.querySelector('#l1s_sb_sort_cnt');
    if (sCnt) sCnt.onclick = () => { blSort = 'count'; renderTabBlacklist(); };
    const onlyBl = contentEl.querySelector('#l1s_sb_only_bl');
    if (onlyBl) onlyBl.onclick = () => { blOnlyBlocked = !blOnlyBlocked; renderTabBlacklist(); };

    const clrAll = contentEl.querySelector('#l1s_sb_clear_all');
    if (clrAll) {
      clrAll.onclick = () => {
        _noPick = {};
        saveBlacklist();
        showToast('✅ 已清空全部黑名單，所有道具恢復正常掉落！');
        renderTabBlacklist();
      };
    }

    bindBlListBtns(contentEl);
  }

  // Tab 3 State: Live Drop Lookup & Quick Block (zero duplicate DB, reads DATA.monsters + ITEMS + __game.stageMobs)
  let dropMode = 'item'; // 'item' | 'mon'
  let dropQuery = '';
  let dropStageMapId = '';
  let _dropIndexCache = null;
  let _dropIndexHasStages = false;

  function ensureDropIndex() {
    const rawStages = (window.__game && typeof window.__game.stageMobs === 'function')
      ? (window.__game.stageMobs() || [])
      : [];
    if (_dropIndexCache && (_dropIndexHasStages || rawStages.length === 0)) {
      return _dropIndexCache;
    }

    const mobStagesById = new Map();
    const mobStagesByName = new Map();
    const stages = [];
    const pushStageRef = (mapObj, key, stInfo) => {
      if (!key) return;
      if (!mapObj.has(key)) mapObj.set(key, []);
      const arr = mapObj.get(key);
      if (!arr.some(x => x.idx === stInfo.idx)) arr.push(stInfo);
    };

    for (const st of rawStages) {
      if (!st) continue;
      stages.push({ idx: st.idx, mapId: st.mapId, name: st.name, bossName: st.bossName || '' });
      const stBase = { idx: st.idx, mapId: st.mapId, name: st.name };
      if (Array.isArray(st.mobIds)) st.mobIds.forEach(id => pushStageRef(mobStagesById, Number(id), stBase));
      if (Array.isArray(st.mobNames)) st.mobNames.forEach(nm => pushStageRef(mobStagesByName, nm, stBase));
      if (st.bossId) pushStageRef(mobStagesById, Number(st.bossId), { ...stBase, bossHere: true });
      if (st.bossName) pushStageRef(mobStagesByName, st.bossName, { ...stBase, bossHere: true });
    }

    const getMobStages = (m) => {
      const merged = new Map();
      (mobStagesById.get(Number(m.id)) || []).forEach(s => merged.set(s.idx, s));
      (mobStagesByName.get(m.name) || []).forEach(s => { if (!merged.has(s.idx)) merged.set(s.idx, s); });
      return Array.from(merged.values()).sort((a, b) => a.idx - b.idx);
    };

    const itemMap = new Map();
    const mons = [];
    try {
      if (typeof DATA !== 'undefined' && Array.isArray(DATA.monsters)) {
        for (const m of DATA.monsters) {
          const mDrops = Array.isArray(m.drops) ? m.drops : [];
          if (mDrops.length === 0) continue;
          const mStages = getMobStages(m);
          const cleanDrops = [];
          const baseDropIds = new Set();
          for (const d of mDrops) {
            const id = Number(d.item);
            if (!id || id === 40308) continue;
            baseDropIds.add(id);
            const def = getItemDef(id);
            const nm = (def && def.name) || d.name || ('道具 #' + id);
            const ch = d._origChance != null ? d._origChance : (d.chance || 0);
            cleanDrops.push({ id, name: nm, chance: ch, min: d.min || 1, max: d.max || 1 });
            if (!itemMap.has(id)) {
              itemMap.set(id, { id, name: nm, cat: getItemCategory(id, def, nm), maxChance: ch, mobs: [], stageMap: new Map() });
            }
            const entry = itemMap.get(id);
            if (ch > entry.maxChance) entry.maxChance = ch;
            entry.mobs.push({ id: m.id, name: m.name, lvl: m.lvl || 1, boss: !!m.boss, chance: ch, stages: mStages });
            mStages.forEach(s => { if (!entry.stageMap.has(s.idx)) entry.stageMap.set(s.idx, s); });
          }
          const extraFn = (window.__game && typeof window.__game.stageExtraDrops === 'function') ? window.__game.stageExtraDrops : null;
          if (extraFn && mStages.length) {
            const exByItem = new Map();
            for (const s of mStages) {
              for (const exd of (extraFn(s.mapId) || [])) {
                const exId = Number(exd.item);
                if (!exId || baseDropIds.has(exId)) continue;
                if (!exByItem.has(exId)) exByItem.set(exId, { exd, stages: [] });
                exByItem.get(exId).stages.push(s);
              }
            }
            for (const [exId, info] of exByItem.entries()) {
              const def = getItemDef(exId);
              const nm = (def && def.name) || info.exd.name || ('道具 #' + exId);
              const ch = info.exd.chance || 0;
              const onlyLbl = '限' + info.stages.map(s => String(s.name || '').replace('眠龍洞穴 ', '眠龍')).join('/');
              const onlyMapIds = info.stages.map(s => Number(s.mapId));
              cleanDrops.push({ id: exId, name: nm, chance: ch, min: info.exd.min || 1, max: info.exd.max || 1, onlyStageMapIds: onlyMapIds, onlyStageLabel: onlyLbl });
              if (!itemMap.has(exId)) {
                itemMap.set(exId, { id: exId, name: nm, cat: getItemCategory(exId, def, nm), maxChance: ch, mobs: [], stageMap: new Map() });
              }
              const entry = itemMap.get(exId);
              if (ch > entry.maxChance) entry.maxChance = ch;
              entry.mobs.push({ id: m.id, name: m.name, lvl: m.lvl || 1, boss: !!m.boss, chance: ch, stages: info.stages, onlyStageLabel: onlyLbl });
              info.stages.forEach(s => { if (!entry.stageMap.has(s.idx)) entry.stageMap.set(s.idx, s); });
            }
          }
          cleanDrops.sort((a, b) => b.chance - a.chance);
          mons.push({ id: m.id, name: m.name, lvl: m.lvl || 1, boss: !!m.boss, stages: mStages, drops: cleanDrops });
        }
      }
    } catch (e) {}

    const items = Array.from(itemMap.values()).map(it => {
      it.mobs.sort((a, b) => b.chance - a.chance);
      it.stages = Array.from(it.stageMap.values()).sort((a, b) => a.idx - b.idx);
      delete it.stageMap;
      return it;
    });
    items.sort((a, b) => a.id - b.id);
    mons.sort((a, b) => (a.boss ? 0 : 1) - (b.boss ? 0 : 1) || a.lvl - b.lvl);

    _dropIndexHasStages = stages.length > 0;
    _dropIndexCache = { items, mons, stages };
    return _dropIndexCache;
  }

  function fmtPct(ch) {
    const pct = (ch / 1000000) * 100;
    if (pct >= 1) return pct.toFixed(2) + '%';
    if (pct >= 0.01) return pct.toFixed(3) + '%';
    return pct.toFixed(4) + '%';
  }

  function getCurrentStageCtx(idx) {
    const stages = (idx && Array.isArray(idx.stages)) ? idx.stages : [];
    if (!stages.length) return { curStage: null, inVillage: false, curMonsCount: 0, curItemsCount: 0 };
    let stInfo = null;
    try {
      stInfo = (window.__game && typeof window.__game.stageInfo === 'function') ? window.__game.stageInfo() : null;
    } catch (_) {}
    const inVillage = !!(stInfo && stInfo.village);
    let curStage = null;
    if (stInfo) {
      if (!inVillage && stInfo.mapId != null) {
        curStage = stages.find(s => Number(s.mapId) === Number(stInfo.mapId)) || null;
      }
      if (!curStage && stInfo.stageIdx != null) {
        curStage = stages.find(s => Number(s.idx) === Number(stInfo.stageIdx)) || stages[stInfo.stageIdx] || null;
      }
    }
    if (!curStage) curStage = stages[0];
    const curId = String(curStage.mapId);
    const curMonsCount = idx.mons.filter(m => m.stages && m.stages.some(s => String(s.mapId) === curId)).length;
    const curItemsCount = idx.items.filter(it => it.stages && it.stages.some(s => String(s.mapId) === curId)).length;
    return { curStage, inVillage, curMonsCount, curItemsCount };
  }

  function renderTabDrop(listOnly) {
    updatePauseHeader();
    const idx = ensureDropIndex();
    const q = dropQuery.trim().toLowerCase();
    const stageId = dropStageMapId;
    const curCtx = getCurrentStageCtx(idx);
    const curStage = curCtx.curStage;
    const curStageIdStr = curStage ? String(curStage.mapId) : '';
    const isCurSelected = !!(curStageIdStr && stageId === curStageIdStr);

    let curMapCardHtml = '';
    if (curStage) {
      curMapCardHtml = `
        <div class="l1s-sb-row" style="flex-direction:column; align-items:stretch; gap:6px; border:2px solid #f59e0b; border-radius:9px; margin:6px 6px 8px 6px; background:linear-gradient(135deg, rgba(245,158,11,0.16), rgba(30,41,59,0.92)); box-shadow:0 0 14px rgba(245,158,11,0.28);">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
            <span style="font-size:12.5px; font-weight:800; color:#fde68a;">
              📍 當前地圖：${escHtml(curStage.name)} <span style="font-size:11px; color:#fcd34d;">(Map ${curStage.mapId})</span>
              ${curCtx.inVillage ? '<span style="font-size:10px; padding:1px 6px; margin-left:4px; border-radius:999px; background:rgba(245,158,11,0.22); border:1px solid #f59e0b; color:#fef08a;">奇岩內城（預設關卡）</span>' : ''}
            </span>
            <div style="display:flex; gap:5px; align-items:center; flex-wrap:wrap;">
              <button class="l1s-sb-sm-btn dl-pick-curstage" data-mapid="${curStage.mapId}" style="${isCurSelected ? 'background:#d97706;border-color:#fbbf24;color:#fff;font-weight:700;' : 'border-color:#f59e0b;color:#fde68a;'}">
                ${isCurSelected ? '✓ 只看當前地圖' : '📍 只看此地圖'}
              </button>
              ${stageId ? `<button class="l1s-sb-sm-btn dl-pick-allstage">🗺️ 顯示全部地圖</button>` : ''}
            </div>
          </div>
          <div style="font-size:11px; color:#fef3c7; display:flex; gap:10px; flex-wrap:wrap;">
            <span>👑 首領：<b>${escHtml(curStage.bossName || '無固定首領')}</b></span>
            <span>👾 出沒怪物：<b>${curCtx.curMonsCount}</b> 種</span>
            <span>📦 可掉道具：<b>${curCtx.curItemsCount}</b> 種</span>
          </div>
        </div>
      `;
    }

    let listHtml = '';
    if (dropMode === 'item') {
      const matched = idx.items.filter(it => {
        if (stageId && !(it.stages && it.stages.some(s => String(s.mapId) === stageId))) return false;
        if (!q) return true;
        if (it.name.toLowerCase().includes(q) || String(it.id).includes(q)) return true;
        if (it.mobs && it.mobs.some(m => m.name.toLowerCase().includes(q))) return true;
        if (it.stages && it.stages.some(s => s.name.toLowerCase().includes(q) || String(s.mapId).includes(q))) return true;
        return false;
      });
      if (matched.length === 0) {
        listHtml = curMapCardHtml + '<div class="l1s-sb-empty">🔍 找不到符合的掉落道具</div>';
      } else {
        listHtml = curMapCardHtml + matched.slice(0, 120).map(it => {
          const blocked = isBlacklisted(it.id, it.name);
          const mobsPool = stageId
            ? it.mobs.filter(m => m.stages && m.stages.some(s => String(s.mapId) === stageId))
            : it.mobs;
          const maxShowChance = (stageId && mobsPool.length) ? Math.max(...mobsPool.map(m => m.chance)) : it.maxChance;
          const topMobs = mobsPool.slice(0, 8).map(m => `${!stageId && m.onlyStageLabel ? '[' + m.onlyStageLabel + ']' : ''}${m.boss ? '👑' : ''}${m.name}(${fmtPct(m.chance)})`).join('、');
          const stageBadgesHtml = (it.stages && it.stages.length > 0)
            ? it.stages.slice(0, 4).map(s => {
                const isCur = curStageIdStr && String(s.mapId) === curStageIdStr;
                return isCur
                  ? `<span style="display:inline-block;padding:0 5px;border-radius:4px;border:1px solid #f59e0b;background:rgba(245,158,11,0.18);color:#fde68a;font-weight:700;">📍${escHtml(s.name)}</span>`
                  : `<span>${escHtml(s.name)}</span>`;
              }).join('、') + (it.stages.length > 4 ? ` 等${it.stages.length}圖` : '')
            : '';
          return `
            <div class="l1s-sb-row">
              <div class="l1s-sb-row-left">
                <div class="l1s-sb-icon-box"><img src="${iconSrc(it.id)}" onerror="this.style.display='none'"></div>
                <div style="min-width:0; flex:1;">
                  <div style="display:flex; align-items:center; gap:5px; flex-wrap:wrap;">
                    <span class="l1s-sb-id">#${it.id}</span>
                    ${catBadgeHtml(it.cat)}
                    ${it.cat === 'equip' ? tierBadgeHtml(it.id, it.maxChance) : ''}
                    <span class="l1s-sb-name ${blocked ? 'blocked' : ''}">${escHtml(it.name)}</span>
                  </div>
                  <div style="font-size:10.5px; color:#94a3b8; margin-top:2px; overflow:hidden; text-overflow:ellipsis;">
                    最高 ${fmtPct(maxShowChance)} ｜ ${escHtml(topMobs)}${mobsPool.length > 8 ? ` 等 ${mobsPool.length} 隻` : ''}
                  </div>
                  ${stageBadgesHtml ? `<div style="font-size:10.5px; color:#38bdf8; margin-top:2px; overflow:hidden; text-overflow:ellipsis;">🗺️ ${stageBadgesHtml}</div>` : ''}
                </div>
              </div>
              <div class="l1s-sb-row-right">
                ${blocked
                  ? `<button class="l1s-sb-btn-unblock dl-unblock" data-id="${it.id}" data-name="${escHtml(it.name)}">✅ 已封鎖</button>`
                  : `<button class="l1s-sb-btn-block dl-block" data-id="${it.id}" data-name="${escHtml(it.name)}">🚫 封鎖</button>`
                }
              </div>
            </div>
          `;
        }).join('');
      }
    } else {
      const matched = idx.mons.filter(m => {
        if (stageId && !(m.stages && m.stages.some(s => String(s.mapId) === stageId))) return false;
        if (!q) return true;
        if (m.name.toLowerCase().includes(q) || String(m.id).includes(q)) return true;
        if (m.stages && m.stages.some(s => s.name.toLowerCase().includes(q) || String(s.mapId).includes(q))) return true;
        if (m.drops && m.drops.some(d => d.name.toLowerCase().includes(q) || String(d.id).includes(q))) return true;
        return false;
      });
      if (matched.length === 0) {
        listHtml = curMapCardHtml + '<div class="l1s-sb-empty">🔍 找不到符合的怪物或地圖</div>';
      } else {
        listHtml = curMapCardHtml + matched.slice(0, 60).map(m => {
          const visDrops = m.drops.filter(d => !d.onlyStageMapIds || !stageId || d.onlyStageMapIds.includes(Number(stageId)));
          const dropsHtml = visDrops.map(d => {
            const blocked = isBlacklisted(d.id, d.name);
            const scopeHint = (!stageId && d.onlyStageLabel) ? ` (${d.onlyStageLabel})` : '';
            return `
              <button class="l1s-sb-sm-btn dl-mob-drop ${blocked ? 'active' : ''}"
                data-id="${d.id}" data-name="${escHtml(d.name)}"
                style="${blocked ? 'background:#991b1b;border-color:#ef4444;text-decoration:line-through;' : ''}"
                title="點擊切換封鎖狀態 (${fmtPct(d.chance)}${d.onlyStageLabel ? ' · ' + escHtml(d.onlyStageLabel) : ''})">
                ${blocked ? '🚫 ' : ''}${escHtml(d.name)} ${fmtPct(d.chance)}${escHtml(scopeHint)}
              </button>
            `;
          }).join('');
          const monStagesHtml = (m.stages && m.stages.length > 0)
            ? m.stages.map(s => {
                const isCur = curStageIdStr && String(s.mapId) === curStageIdStr;
                return isCur
                  ? `<span style="display:inline-block;padding:0 5px;border-radius:4px;border:1px solid #f59e0b;background:rgba(245,158,11,0.18);color:#fde68a;font-weight:700;">📍${escHtml(s.name)}</span>`
                  : `<span>${escHtml(s.name)}</span>`;
              }).join('、')
            : '無固定主線關卡';
          return `
            <div class="l1s-sb-row" style="flex-direction:column; align-items:stretch; gap:6px;">
              <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                <span style="font-size:12.5px; font-weight:700; color:#f8fafc;">
                  ${m.boss ? '👑 ' : ''}${escHtml(m.name)} <span style="font-size:11px; color:#94a3b8;">Lv.${m.lvl} (#${m.id})</span>
                </span>
                <span style="font-size:10.5px; color:#60a5fa;">共 ${visDrops.length} 種掉落</span>
              </div>
              <div style="font-size:10.5px; color:#38bdf8;">🗺️ ${monStagesHtml}</div>
              <div style="display:flex; gap:5px; flex-wrap:wrap;">${dropsHtml}</div>
            </div>
          `;
        }).join('');
      }
    }

    const bindDropListBtns = (scope) => {
      scope.querySelectorAll('.dl-pick-curstage').forEach(b => {
        b.onclick = () => {
          dropStageMapId = String(b.dataset.mapid || '');
          const sel = contentEl.querySelector('#l1s_sb_dl_stage');
          if (sel) {
            sel.value = dropStageMapId;
            sel.style.borderColor = '#f59e0b';
            sel.style.color = '#fde68a';
          }
          renderTabDrop(true);
        };
      });
      scope.querySelectorAll('.dl-pick-allstage').forEach(b => {
        b.onclick = () => {
          dropStageMapId = '';
          const sel = contentEl.querySelector('#l1s_sb_dl_stage');
          if (sel) {
            sel.value = '';
            sel.style.borderColor = '#334155';
            sel.style.color = '#f8fafc';
          }
          renderTabDrop(true);
        };
      });
      scope.querySelectorAll('.dl-block').forEach(b => {
        b.onclick = () => {
          addToBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`🚫 已封鎖「${b.dataset.name}」（源頭＋地面不再掉落）`);
          renderTabDrop(true);
        };
      });
      scope.querySelectorAll('.dl-unblock').forEach(b => {
        b.onclick = () => {
          removeFromBlacklist(Number(b.dataset.id), b.dataset.name);
          showToast(`✅ 已解除「${b.dataset.name}」封鎖`);
          renderTabDrop(true);
        };
      });
      scope.querySelectorAll('.dl-mob-drop').forEach(b => {
        b.onclick = () => {
          const id = Number(b.dataset.id);
          const nm = b.dataset.name;
          if (isBlacklisted(id, nm)) {
            removeFromBlacklist(id, nm);
            showToast(`✅ 已解除「${nm}」封鎖`);
          } else {
            addToBlacklist(id, nm);
            showToast(`🚫 已封鎖「${nm}」（怪物不再掉落）`);
          }
          renderTabDrop(true);
        };
      });
    };

    const existingDropList = listOnly ? contentEl.querySelector('#l1s_sb_dl_list') : null;
    if (existingDropList) {
      existingDropList.innerHTML = listHtml;
      bindDropListBtns(existingDropList);
      return;
    }

    const otherStagesHtml = idx.stages
      .filter(s => !curStage || String(s.mapId) !== curStageIdStr)
      .map(s => `<option value="${s.mapId}" ${String(s.mapId) === stageId ? 'selected' : ''}>${escHtml(s.name)} (Map ${s.mapId})</option>`)
      .join('');
    const curOptHtml = curStage
      ? `<option value="${curStage.mapId}" ${isCurSelected ? 'selected' : ''}>📍 當前地圖：${escHtml(curStage.name)} (Map ${curStage.mapId})</option>`
      : '';

    contentEl.innerHTML = `
      <div class="l1s-sb-wrap">
        <div class="l1s-sb-toolbar">
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="l1s-sb-subtab ${dropMode === 'item' ? 'active' : ''}" id="l1s_sb_dl_item">📦 依道具查怪＆封鎖</button>
            <button class="l1s-sb-subtab ${dropMode === 'mon' ? 'active' : ''}" id="l1s_sb_dl_mon">👾 依怪物查掉寶＆點選封鎖</button>
          </div>
          ${idx.stages.length > 0 ? `
            <select class="l1s-sb-select" id="l1s_sb_dl_stage" style="${isCurSelected ? 'border-color:#f59e0b;color:#fde68a;box-shadow:0 0 8px rgba(245,158,11,0.28);' : ''}">
              ${curOptHtml}
              <option value="" ${!stageId ? 'selected' : ''}>🗺️ 全部地圖 (${idx.stages.length})</option>
              ${otherStagesHtml}
            </select>
          ` : ''}
          <input type="text" class="l1s-sb-search" id="l1s_sb_dl_q" value="${escHtml(dropQuery)}" placeholder="${dropMode === 'item' ? '🔍 搜尋道具 / #ID / 怪物 / 地圖...' : '🔍 搜尋怪物 / #ID / 道具 / 地圖...'}" style="flex:1; min-width:180px;">
        </div>
        <div class="l1s-sb-list-box" id="l1s_sb_dl_list">${listHtml}</div>
      </div>
    `;

    contentEl.querySelector('#l1s_sb_dl_item').onclick = () => { dropMode = 'item'; renderTabDrop(); };
    contentEl.querySelector('#l1s_sb_dl_mon').onclick = () => { dropMode = 'mon'; renderTabDrop(); };

    const stageSel = contentEl.querySelector('#l1s_sb_dl_stage');
    if (stageSel) {
      stageSel.onchange = () => {
        dropStageMapId = stageSel.value;
        const onCur = !!(curStageIdStr && dropStageMapId === curStageIdStr);
        stageSel.style.borderColor = onCur ? '#f59e0b' : '#334155';
        stageSel.style.color = onCur ? '#fde68a' : '#f8fafc';
        stageSel.style.boxShadow = onCur ? '0 0 8px rgba(245,158,11,0.28)' : 'none';
        renderTabDrop(true);
      };
    }

    const qInp = contentEl.querySelector('#l1s_sb_dl_q');
    bindSearchIme(qInp, v => { dropQuery = v; }, () => renderTabDrop(true));
    bindDropListBtns(contentEl);
  }

  // Tab 4 State: Latest 5 Combat Runs History
  let histLastSig = '';
  const HIST_WHY = {
    live: ['進行中', '#38bdf8', 'rgba(56, 189, 248, 0.14)'],
    win: ['通關', '#34d399', 'rgba(16, 185, 129, 0.14)'],
    home: ['回村結算', '#fbbf24', 'rgba(245, 158, 11, 0.14)'],
    home_cp: ['回村結算', '#fbbf24', 'rgba(245, 158, 11, 0.14)'],
    dead: ['陣亡', '#f87171', 'rgba(239, 68, 68, 0.14)'],
    quit: ['退出', '#94a3b8', 'rgba(148, 163, 184, 0.14)']
  };
  const HIST_CLS = { royal: '王族', knight: '騎士', elf: '妖精', mage: '法師', darkelf: '黑妖', dk: '龍騎士', ill: '幻術師' };

  function fmtDurSec(s) {
    const t = Math.max(0, Math.round(Number(s || 0)));
    const m = Math.floor(t / 60), r = t % 60;
    return m + ':' + String(r).padStart(2, '0');
  }
  function fmtRunTime(ts) {
    if (!ts) return '';
    try {
      const d = new Date(ts);
      return (d.getMonth() + 1) + '/' + d.getDate() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    } catch (e) { return ''; }
  }
  function fmtBig(v) {
    const n = Math.max(0, Math.round(Number(v || 0)));
    return n >= 1e8 ? (n / 1e8).toFixed(2) + '億' : n.toLocaleString();
  }

  function renderRunCardHtml(rec, titleLabel, isLive) {
    const wt = HIST_WHY[rec.why] || HIST_WHY.quit;
    const sec = Math.max(1, Number(rec.sec || 0));
    const dps = Math.round(Number(rec.dmg || 0) / sec);
    const clsName = HIST_CLS[rec.cls] || rec.cls || '';
    const acctTxt = rec.acct ? escHtml(rec.acct) + ' · ' : '';
    const charTxt = acctTxt + (rec.name ? escHtml(rec.name) + ' · ' : '') + escHtml(clsName) + ' Lv.' + (rec.lv | 0);
    const totalDmgIn = Number(rec.hpIn || 0) + Number(rec.mpIn || 0);
    const topSk = Array.isArray(rec.topSk) ? rec.topSk : [];
    const hurtBy = Array.isArray(rec.hurtBy) ? rec.hurtBy : [];

    const skHtml = topSk.length ? `
      <div class="l1s-sb-hist-chips">
        <span style="font-size:11px;color:#94a3b8;align-self:center;">🔥 輸出佔比：</span>
        ${topSk.map(([nm, dv]) => {
          const pct = rec.dmg > 0 ? Math.round((dv / rec.dmg) * 100) : 0;
          return `<span class="l1s-sb-hist-chip" style="border-color:rgba(245,158,11,0.35);color:#fde68a;">${escHtml(nm)} <b>${fmtBig(dv)}</b> (${pct}%)</span>`;
        }).join('')}
      </div>
    ` : '';

    const totalHurtRec = totalDmgIn > 0 ? totalDmgIn : hurtBy.reduce((s, x) => s + Number(x[1] || 0), 0);
    const hurtHtml = hurtBy.length ? `
      <div class="l1s-sb-hist-chips">
        <span style="font-size:11px;color:#94a3b8;align-self:center;">🩸 受傷來源：</span>
        ${hurtBy.map(([nm, dv, cnt]) => {
          const pct = totalHurtRec > 0 ? Math.round((dv / totalHurtRec) * 100) : 0;
          const hitTxt = cnt > 0 ? ` · ${cnt}次` : '';
          return `<span class="l1s-sb-hist-chip" style="border-color:rgba(248,113,113,0.4);color:#fca5a5;">${escHtml(nm)} <b>${fmtBig(dv)}</b> (${pct}%${hitTxt})</span>`;
        }).join('')}
      </div>
    ` : `<div style="font-size:11px;color:#64748b;margin-top:6px;">🩸 本場無受傷紀錄（無傷／未承傷）</div>`;

    const floorSplits = Array.isArray(rec.floorSplits) ? rec.floorSplits : [];
    const bossSplits = Array.isArray(rec.bossSplits) ? rec.bossSplits : [];
    const bossByMap = new Map();
    for (const bs of bossSplits) {
      if (!bs) continue;
      const k = bs.map || '';
      if (!bossByMap.has(k)) bossByMap.set(k, []);
      bossByMap.get(k).push(bs);
    }
    const splitChips = [];
    const usedBoss = new Set();
    for (const fs of floorSplits) {
      if (!fs) continue;
      const bArr = bossByMap.get(fs.map || '') || [];
      const bHit = bArr.find(b => !usedBoss.has(b));
      if (bHit) usedBoss.add(bHit);
      const bTxt = bHit ? ` ｜ 王 ${escHtml(bHit.boss || '')} <b>${fmtDurSec(bHit.fightSec)}</b>` : '';
      splitChips.push(`<span class="l1s-sb-hist-chip" style="border-color:rgba(56,189,248,0.38);color:#bae6fd;">${escHtml(fs.map || '樓層')} <b>${fmtDurSec(fs.durSec)}</b>${bTxt}</span>`);
    }
    for (const bs of bossSplits) {
      if (!bs || usedBoss.has(bs)) continue;
      splitChips.push(`<span class="l1s-sb-hist-chip" style="border-color:rgba(192,132,252,0.4);color:#e9d5ff;">👑 ${escHtml(bs.map ? bs.map + ' · ' : '')}${escHtml(bs.boss || '首領')} <b>${fmtDurSec(bs.fightSec)}</b></span>`);
    }
    const splitHtml = splitChips.length ? `
      <div class="l1s-sb-hist-chips">
        <span style="font-size:11px;color:#94a3b8;align-self:center;">⏱ 分層／打王：</span>
        ${splitChips.join('')}
      </div>
    ` : '';

    const dd = (rec.dodgeDetail && typeof rec.dodgeDetail === 'object') ? rec.dodgeDetail : null;
    const ddTxt = dd ? ` (閃${fmtBig(dd.eva)}/擋${fmtBig(dd.block)}/走${fmtBig(dd.zone)})` : '';
    const potSub = (rec.potsLeft != null)
      ? ` ｜ 喝水 ${fmtBig(rec.potsUsed || 0)}/剩 ${fmtBig(rec.potsLeft)}`
      : '';
    const revSub = rec.reviveUsed
      ? ` ｜ 復活${rec.reviveAtSec != null ? '(' + fmtDurSec(rec.reviveAtSec) + ')' : ''}`
      : '';
    const defSub = (rec.ac != null || rec.mr != null)
      ? ` ｜ 防禦 AC ${rec.ac ?? '-'} / 魔防 ${rec.mr ?? '-'}%${rec.dr > 0 ? ' / DR ' + rec.dr : ''}`
      : '';

    const lastHitsArr = (!isLive && rec.why === 'dead' && Array.isArray(rec.lastHits)) ? rec.lastHits : [];
    const lastHitsHtml = lastHitsArr.length ? `
      <div class="l1s-sb-hist-chips">
        <span style="font-size:11px;color:#94a3b8;align-self:center;">💥 致命前5擊：</span>
        ${lastHitsArr.map(([nm, dv, tSec]) => `<span class="l1s-sb-hist-chip" style="border-color:rgba(248,113,113,0.45);color:#fecaca;">${escHtml(nm)} <b>-${fmtBig(dv)}</b>${tSec != null ? ' @' + fmtDurSec(tSec) : ''}</span>`).join('')}
      </div>
    ` : '';

    const diagArr = (!isLive && Array.isArray(rec.diagnosis)) ? rec.diagnosis : [];
    const diagHtml = diagArr.length ? `
      <div class="l1s-sb-hist-chips">
        <span style="font-size:11px;color:#fde047;align-self:center;">💡 戰局建議：</span>
        ${diagArr.map(tip => `<span class="l1s-sb-hist-chip" style="border-color:rgba(250,204,21,0.45);background:rgba(113,63,18,0.28);color:#fef08a;">${escHtml(tip)}</span>`).join('')}
      </div>
    ` : '';

    return `
      <div class="l1s-sb-card" style="${isLive ? 'border-color:rgba(56,189,248,0.55);background:rgba(15,23,42,0.92);' : ''}">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <span style="font-size:12px;font-weight:700;color:#cbd5e1;">${escHtml(titleLabel)}</span>
            <span style="font-size:11px;font-weight:700;padding:2px 7px;border-radius:4px;color:${wt[1]};background:${wt[2]};border:1px solid ${wt[1]}55;">${wt[0]}</span>
            <span style="font-size:13px;font-weight:700;color:#f8fafc;">${escHtml(rec.map || '戰局地圖')}</span>
            <span style="font-size:11px;color:#94a3b8;">[${escHtml(rec.diff || '普通')}]</span>
          </div>
          <div style="font-size:11px;color:#94a3b8;">
            ${charTxt} ｜ ⏱ ${fmtDurSec(rec.sec)}${!isLive && rec.at ? ' ｜ ' + fmtRunTime(rec.at) : ''}
          </div>
        </div>
        <div class="l1s-sb-hist-grid">
          <div class="l1s-sb-stat-item">
            <div class="l1s-sb-stat-label">⚔️ 擊殺數</div>
            <div class="l1s-sb-stat-val" style="color:#f8fafc;">${fmtBig(rec.kills)}</div>
            <div class="l1s-sb-stat-sub">菁英 ${fmtBig(rec.ek)} ｜ 首領 ${fmtBig(rec.bk)}</div>
          </div>
          <div class="l1s-sb-stat-item">
            <div class="l1s-sb-stat-label">⭐ 獲得經驗</div>
            <div class="l1s-sb-stat-val" style="color:#a78bfa;">${fmtBig(rec.rxp)}</div>
            <div class="l1s-sb-stat-sub">永久經驗 +${fmtBig(rec.pxp)}</div>
          </div>
          <div class="l1s-sb-stat-item">
            <div class="l1s-sb-stat-label">💥 造成傷害</div>
            <div class="l1s-sb-stat-val" style="color:#fbbf24;">${fmtBig(rec.dmg)}</div>
            <div class="l1s-sb-stat-sub">秒傷 ${fmtBig(dps)} /s</div>
          </div>
          <div class="l1s-sb-stat-item">
            <div class="l1s-sb-stat-label">🛡️ 受傷承傷</div>
            <div class="l1s-sb-stat-val" style="color:#f87171;">-${fmtBig(totalDmgIn)}</div>
            <div class="l1s-sb-stat-sub">扣血 ${fmtBig(rec.hpIn)} ｜ 護盾 ${fmtBig(rec.mpIn)} ｜ 閃擋 ${fmtBig(rec.dodge)}${ddTxt}${(rec.hpMin != null || rec.shieldMin != null) ? ` ｜ 最低血/盾 ${rec.hpMin != null ? fmtBig(rec.hpMin) : '-'}/${rec.shieldMin != null ? fmtBig(rec.shieldMin) : '-'}` : ''}${defSub}</div>
          </div>
          <div class="l1s-sb-stat-item">
            <div class="l1s-sb-stat-label">💚 回血／回盾</div>
            <div class="l1s-sb-stat-val" style="color:#34d399;">+${fmtBig(rec.hpH)}</div>
            <div class="l1s-sb-stat-sub">護盾回復 +${fmtBig(rec.mpH)}${potSub}${revSub}</div>
          </div>
        </div>
        ${skHtml}
        ${hurtHtml}
        ${lastHitsHtml}
        ${splitHtml}
        ${diagHtml}
      </div>
    `;
  }

  const AI_REC_TABLE = [
    { cls: 'elf', name: '妖精', role: '遠程弓手', move: '聚怪拉打 / 繞圈風箏', build: '暴擊攻速（高壓 均衡）', note: '保持遠距拉打，勿用切後排' },
    { cls: 'mage', name: '法師', role: '自動法術清怪', move: '聚怪拉打 / 繞圈風箏', build: '法術範圍（輔 坦度減傷）', note: '靠法術冷卻與範圍清怪，高壓可切極限閃避' },
    { cls: 'ill', name: '幻術師', role: '中遠魔彈＋召喚', move: '聚怪拉打 / 繞圈風箏', build: '法術範圍（或 均衡）', note: '保持 200~280px 讓幻影扛怪、放立方' },
    { cls: 'knight', name: '騎士', role: '劍氣 380px / 坦戰', move: '繞圈風箏 / 切後排破遠程', build: '劍氣吸血（或 坦度減傷）', note: '切後排貼大隻首領吃多發劍氣' },
    { cls: 'dk', name: '龍騎士', role: '鎖鏈劍刀尖戰士', move: '貼臉追擊 / 切後排破遠程', build: '劍氣吸血 / 暴擊攻速', note: '貼臉追擊會自動卡 73~94% 刀尖 ×1.6 甜蜜點' },
    { cls: 'darkelf', name: '黑暗妖精', role: '極速短手 104px', move: '🔪 切後排破遠程 / 貼臉追擊', build: '暴擊攻速（高壓 劍氣吸血）', note: '2 倍跑速貼臉扇斬與影分身輸出' },
    { cls: 'royal', name: '王族', role: '軍團／戰狼召喚', move: '聚怪拉打（前期 貼臉追擊）', build: '坦度減傷 / 均衡', note: '召流成型後立於安全位讓軍團輸出' },
  ];

  function renderAiClassGuideHtml(curCls) {
    const activeCls = curCls || (typeof window !== 'undefined' && window.__ck) || '';
    const me = AI_REC_TABLE.find(x => x.cls === activeCls) || null;
    const rowsHtml = AI_REC_TABLE.map(x => {
      const isMe = x.cls === activeCls;
      return `<tr data-rec-cls="${x.cls}" style="${isMe ? 'background:rgba(34,197,94,0.16);color:#dcfce7;font-weight:700;' : 'color:#cbd5e1;'}">`
        + `<td style="padding:5px 7px;border-top:1px solid rgba(148,163,184,0.16);white-space:nowrap;">${isMe ? '▶ ' : ''}${escHtml(x.name)}</td>`
        + `<td style="padding:5px 7px;border-top:1px solid rgba(148,163,184,0.16);">${escHtml(x.move)}</td>`
        + `<td style="padding:5px 7px;border-top:1px solid rgba(148,163,184,0.16);">${escHtml(x.build)}</td>`
        + `<td style="padding:5px 7px;border-top:1px solid rgba(148,163,184,0.16);color:${isMe ? '#bbf7d0' : '#94a3b8'};">${escHtml(x.note)}</td>`
        + `</tr>`;
    }).join('');
    const headTip = me
      ? `🎯 <b>目前職業建議（${escHtml(me.name)} · ${escHtml(me.role)}）</b>：走位「<b style="color:#fde68a;">${escHtml(me.move)}</b>」｜流派「<b style="color:#86efac;">${escHtml(me.build)}</b>」｜${escHtml(me.note)}`
      : `🎯 <b>7 職業 AI 打法推薦總表</b>（建議 AI 等級 Lv.4～5）`;
    return `
      <details id="l1s_sb_cls_guide" style="margin:6px 0 8px;background:rgba(15,23,42,0.85);border:1px solid rgba(250,204,21,0.35);border-radius:8px;padding:7px 10px;font-size:11.5px;color:#e2e8f0;">
        <summary style="cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <span>${headTip}</span>
          <span style="font-size:11px;color:#fbbf24;white-space:nowrap;">▾ 展開 7 職業總表</span>
        </summary>
        <div style="overflow-x:auto;margin-top:7px;">
          <table style="width:100%;border-collapse:collapse;font-size:11px;text-align:left;">
            <thead>
              <tr style="color:#fbbf24;background:rgba(30,41,59,0.7);">
                <th style="padding:5px 7px;">職業</th>
                <th style="padding:5px 7px;">推薦走位</th>
                <th style="padding:5px 7px;">推薦流派</th>
                <th style="padding:5px 7px;">要點</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      </details>
    `;
  }

  function renderTabHistory(force) {
    ensureHistLoaded(false);
    updatePauseHeader();
    const liveRec = (typeof window.__l1sGetLiveStat === 'function') ? window.__l1sGetLiveStat() : null;
    const curClsNow = (typeof window !== 'undefined' && window.__ck) || (liveRec && liveRec.cls) || (_runHistory[0] && _runHistory[0].cls) || '';
    const topH = (liveRec && Array.isArray(liveRec.hurtBy) && liveRec.hurtBy[0]) ? `${liveRec.hurtBy[0][0]}:${liveRec.hurtBy[0][1]}` : '';
    const sig = (_loadedHistKey || '') + '|' + curClsNow + '|' + (liveRec ? `${liveRec.sec}:${liveRec.kills}:${liveRec.rxp}:${liveRec.pxp}:${liveRec.dmg}:${liveRec.hpIn}:${liveRec.mpIn}:${liveRec.hpH}:${liveRec.ac}:${liveRec.mr}:${topH}` : '0')
      + '|' + _runHistory.map(r => `${r.id}:${r.at}`).join(',');
    if (!force && sig === histLastSig) return;
    histLastSig = sig;

    let sumKills = 0, sumRxp = 0, sumPxp = 0, sumDmg = 0;
    for (const r of _runHistory) {
      sumKills += Number(r.kills || 0);
      sumRxp += Number(r.rxp || 0);
      sumPxp += Number(r.pxp || 0);
      sumDmg += Number(r.dmg || 0);
    }

    contentEl.innerHTML = `
      <div class="l1s-sb-wrap">
        <div class="l1s-sb-toolbar">
          <div style="font-size:12px;color:#cbd5e1;">
            📊 <b>最新 ${_runHistory.length} / ${MAX_RUN_HIST} 場完賽戰績</b>
            ${_runHistory.length ? ` ｜ 累計擊殺 <b style="color:#f8fafc;">${fmtBig(sumKills)}</b> ｜ 局內經驗 <b style="color:#a78bfa;">${fmtBig(sumRxp)}</b> ｜ 永久經驗 <b style="color:#34d399;">+${fmtBig(sumPxp)}</b> ｜ 總傷害 <b style="color:#fbbf24;">${fmtBig(sumDmg)}</b>` : ''}
          </div>
          <div style="display:flex;gap:6px;">
            <button class="l1s-sb-sm-btn" id="l1s_sb_hist_ref">🔄 刷新</button>
            <button class="l1s-sb-sm-btn danger" id="l1s_sb_hist_clr" ${_runHistory.length ? '' : 'disabled style="opacity:0.45;cursor:not-allowed;"'}>🧹 清空紀錄</button>
          </div>
        </div>
        ${renderAiClassGuideHtml(curClsNow)}
        ${liveRec ? renderRunCardHtml(liveRec, '📍 本場進行中（即時）', true) : ''}
        ${_runHistory.length ? _runHistory.map((r, idx) => renderRunCardHtml(r, idx === 0 ? '#1（最新）' : `#${idx + 1}`, false)).join('') : `
          <div class="l1s-sb-empty">
            📊 <b>尚無已結算的戰鬥紀錄</b><br>
            <span style="font-size:11px;color:#64748b;">
              每場通關、回村結算或陣亡結束後，系統會自動保存最新 5 場的經驗、擊殺、輸出佔比、受傷來源與回血紀錄。
            </span>
          </div>
        `}
      </div>
    `;

    const refBtn = contentEl.querySelector('#l1s_sb_hist_ref');
    if (refBtn) refBtn.onclick = () => renderTabHistory(true);
    const clrBtn = contentEl.querySelector('#l1s_sb_hist_clr');
    if (clrBtn && _runHistory.length) {
      clrBtn.onclick = () => {
        ensureHistLoaded(false);
        _runHistory = [];
        saveRunHistory();
        renderTabHistory(true);
        showToast('🧹 已清空本角色近 5 場戰鬥紀錄');
      };
    }
  }

  function switchTab(tab) {
    activeTab = tab;
    if (modalTimer) { clearInterval(modalTimer); modalTimer = null; }
    modal.querySelectorAll('.l1s-sb-tab').forEach(t => {
      t.classList.toggle('active', t.dataset.sbtab === tab);
    });
    if (tab === 'loot') {
      renderTabLoot(true);
      modalTimer = setInterval(() => {
        if (isLootBlVisible() && activeTab === 'loot') renderTabLoot(false);
      }, 600);
    } else if (tab === 'bl') {
      blOnlyBlocked = true; // 每次進入皆預設「僅看已封鎖」，不記憶
      renderTabBlacklist();
    } else if (tab === 'drop') {
      renderTabDrop();
    } else if (tab === 'hist') {
      renderTabHistory(true);
      modalTimer = setInterval(() => {
        if (isLootBlVisible() && activeTab === 'hist') renderTabHistory(false);
      }, 900);
    }
  }

  function refreshModalIfOpen() {
    if (!isLootBlVisible()) return;
    if (activeTab === 'loot') renderTabLoot(true);
    else if (activeTab === 'bl') renderTabBlacklist();
    else if (activeTab === 'drop') renderTabDrop();
    else if (activeTab === 'hist') renderTabHistory(true);
  }

  modal.querySelectorAll('.l1s-sb-tab').forEach(t => {
    t.onclick = () => switchTab(t.dataset.sbtab);
  });

  ['keydown', 'keyup', 'keypress'].forEach(ev => {
    modal.addEventListener(ev, e => {
      const t = e.target;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) {
        if (e.key === 'Escape' && !e.isComposing) return;
        e.stopPropagation();
      }
    });
  });

  const standaloneModal = document.createElement('div');
  standaloneModal.id = 'l1s_sb_modal';
  const standaloneBox = document.createElement('div');
  standaloneBox.id = 'l1s_sb_modal_box';
  standaloneModal.appendChild(standaloneBox);
  document.body.appendChild(standaloneModal);

  const closeStandaloneBtn = modal.querySelector('#l1s_sb_close_btn');
  function closeStandaloneModal() {
    standaloneModal.classList.remove('open');
    if (closeStandaloneBtn) closeStandaloneBtn.style.display = 'none';
    if (typeof window.__l1sUnmountLootBl === 'function' && _mountedHost === standaloneBox) {
      window.__l1sUnmountLootBl();
    }
  }
  function openStandaloneModal(subTab) {
    if (closeStandaloneBtn) closeStandaloneBtn.style.display = 'inline-flex';
    standaloneModal.classList.add('open');
    window.__l1sMountLootBl(standaloneBox, subTab);
  }
  window.__l1sOpenTab = openStandaloneModal;
  fab.onclick = () => {
    if (Date.now() < _sbSuppressClickUntil) return;
    if (standaloneModal.classList.contains('open')) closeStandaloneModal();
    else openStandaloneModal();
  };
  if (closeStandaloneBtn) closeStandaloneBtn.onclick = closeStandaloneModal;
  standaloneModal.addEventListener('click', e => { if (e.target === standaloneModal) closeStandaloneModal(); });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !e.isComposing && standaloneModal.classList.contains('open')) closeStandaloneModal();
  });

  window.__l1sMountLootBl = function (hostEl, subTab) {
    if (!hostEl) return;
    if (hostEl !== standaloneBox && standaloneModal.classList.contains('open')) {
      standaloneModal.classList.remove('open');
    }
    if (closeStandaloneBtn) closeStandaloneBtn.style.display = (hostEl === standaloneBox) ? 'inline-flex' : 'none';
    if (subTab) activeTab = subTab;
    _mountedHost = hostEl;
    if (modal.parentNode !== hostEl) hostEl.appendChild(modal);
    switchTab(activeTab);
  };

  window.__l1sUnmountLootBl = function () {
    if (modalTimer) { clearInterval(modalTimer); modalTimer = null; }
    if (modal.parentNode) modal.parentNode.removeChild(modal);
    _mountedHost = null;
  };

  document.body.appendChild(dock);
  document.body.appendChild(qdock);

  // 8. 線上 V009 結算卡片翻牌 UI/UX（純 UI/UX 翻牌揭曉，無任何死亡扣裝或懲罰）
  window.__l1sBuildSettleSnap = function (why) {
    let gold = 0;
    const items = [];
    for (const rec of _battleLoot) {
      if (!rec || !(rec.qty > 0)) continue;
      if (rec.id === 40308) {
        gold += Number(rec.qty || 0);
        continue;
      }
      if (rec.cat === 'equip') {
        for (let i = 0; i < rec.qty; i++) {
          items.push({ id: rec.id, ench: rec.ench | 0, n: 1, name: rec.name });
        }
      } else {
        items.push({ id: rec.id, ench: rec.ench | 0, n: rec.qty, name: rec.name });
      }
    }
    // 隨機洗牌卡片位置
    for (let i = items.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [items[i], items[j]] = [items[j], items[i]];
    }
    return { why: why || 'win', gold, items };
  };

  let _rwOverlay = null;
  function closeRwSettle() {
    if (_rwOverlay && _rwOverlay.parentNode) _rwOverlay.parentNode.removeChild(_rwOverlay);
    _rwOverlay = null;
  }

  window.__l1sShowSettleCards = function (snap) {
    if (!snap) return;
    closeRwSettle();
    const items = Array.isArray(snap.items) ? snap.items : [];
    const N = items.length;
    const gold = Number(snap.gold || 0);
    if (N === 0 && gold <= 0) return;

    const el = document.createElement('div');
    el.id = 'l1s_rw_overlay';
    el.style.cssText = 'position:fixed;inset:0;z-index:9999995;background:radial-gradient(ellipse at 50% 38%, rgba(70,50,24,.9), rgba(28,19,10,.93) 45%, rgba(8,5,3,.96)),repeating-linear-gradient(45deg, transparent 0 7px, rgba(0,0,0,.05) 7px 14px);display:flex;align-items:center;justify-content:center;transition:background .55s;font:14px "Microsoft JhengHei","Noto Sans TC",sans-serif;color:#f1e3b8;text-shadow:1px 1px 0 #000';
    const pn = document.createElement('div');
    pn.style.cssText = 'max-width:min(92vw,720px);max-height:88vh;overflow:auto;border:14px solid transparent;border-image:url(' + GH_ASSETS + 'old/50.png) 14 fill / 14px stretch;padding:8px 18px 12px;text-align:center;opacity:0;transition:opacity .45s';
    el.appendChild(pn);
    document.body.appendChild(el);
    _rwOverlay = el;

    const revealed = new Array(N).fill(false);
    const justFlipped = new Set();
    const titles = {
      win: '通關！',
      home: '傳送回村莊',
      home_cp: '擊敗首領後回村莊',
      quit: '放棄並結算',
      dead: '你倒下了'
    };

    const fmtItem = it => {
      const nm = it.name || getItemName(it.id);
      return (it.ench ? '+' + it.ench + ' ' : '') + nm + (it.n > 1 ? ' ×' + it.n : '');
    };

    const render = () => {
      if (_rwOverlay !== el) return;
      let revCnt = 0;
      for (let i = 0; i < N; i++) if (revealed[i]) revCnt++;
      const done = revCnt >= N;

      let h = '<div style="color:#ffd75e;font-size:18px;font-weight:bold;margin:2px 0 4px">戰利品結算　' + escHtml(titles[snap.why] || '結算') + '</div>';
      if (snap.sub) {
        h += '<div style="font-size:12.5px;color:#d8c89e;margin-bottom:2px">' + escHtml(snap.sub) + '</div>';
      }
      if (snap.kill) {
        h += '<div style="font-size:12px;color:#ff9a7a;margin-bottom:4px">' + escHtml(snap.kill) + '</div>';
      }
      if (gold > 0) {
        h += '<div style="font-size:13px;margin-bottom:6px;color:#ffe68a">金幣 +' + gold.toLocaleString() + '（已全數入袋）</div>';
      }
      if (N === 0) {
        h += '<div style="margin:12px 0;color:#cfc09a">這場沒有金幣以外的戰利品</div>';
      } else {
        h += '<div style="display:flex;flex-wrap:wrap;gap:7px;justify-content:center;margin:8px 0;perspective:600px;">';
        items.forEach((it, i) => {
          const isOpen = revealed[i];
          const animCls = isOpen && justFlipped.has(i) ? 'open' : '';
          h += '<div class="l1s-rw-card ' + animCls + '" data-rwi="' + i + '">' +
            (isOpen
              ? '<img src="' + iconSrc(it.id) + '" style="height:32px;display:block;margin:2px auto 4px;" onerror="this.style.visibility=\'hidden\'"><div style="font-size:12px;line-height:1.3">' + escHtml(fmtItem(it)) + '</div>'
              : '<img src="assets/ui/rw_card.png" alt="？" style="display:block;width:96px;height:96px;object-fit:cover;border-radius:2px;image-rendering:auto" onerror="this.outerHTML=\'<div style=&quot;font-size:30px;line-height:96px;color:#8a7a5a&quot;>？</div>\'">') +
            '</div>';
        });
        h += '</div>';
        if (!done) {
          h += '<div style="font-size:12px;color:#cfc09a">點擊卡片或畫面揭曉一件（' + revCnt + ' / ' + N + '）</div>';
        } else {
          h += '<div style="margin:6px 0;color:#9fe39f">共取得 ' + N + ' 件戰利品，已全數保留放進背包</div>';
        }
      }

      const closeLabel = (typeof snap.onDone === 'function') ? '回到奇岩內城' : '關閉';
      const btnHtml = !done
        ? '<button id="l1s_rw_all" class="big" style="margin:8px 6px 0">全部揭曉</button>'
        : '<button id="l1s_rw_close" class="big" style="margin:8px 6px 0">' + closeLabel + '</button>';

      pn.innerHTML = h + '<div>' + btnHtml + '</div>';
      justFlipped.clear();

      const btnAll = pn.querySelector('#l1s_rw_all');
      if (btnAll) {
        btnAll.onclick = e => {
          e.stopPropagation();
          for (let i = 0; i < N; i++) {
            if (!revealed[i]) { revealed[i] = true; justFlipped.add(i); }
          }
          render();
        };
      }
      const btnCls = pn.querySelector('#l1s_rw_close');
      if (btnCls) {
        btnCls.onclick = e => {
          e.stopPropagation();
          closeRwSettle();
          if (typeof snap.onDone === 'function') snap.onDone();
        };
      }
    };

    el.addEventListener('click', e => {
      if (_rwOverlay !== el || e.target.closest('button')) return;
      const card = e.target.closest('[data-rwi]');
      if (card) {
        const idx = +card.dataset.rwi;
        if (!revealed[idx]) {
          revealed[idx] = true;
          justFlipped.add(idx);
          render();
          return;
        }
      }
      const nextIdx = revealed.indexOf(false);
      if (nextIdx >= 0) {
        revealed[nextIdx] = true;
        justFlipped.add(nextIdx);
        render();
      }
    });

    setTimeout(() => {
      if (_rwOverlay !== el) return;
      el.style.background = 'rgba(0,0,0,.84)';
      pn.style.opacity = '1';
      render();
    }, 350);
  };

  // Sync dock visibility with #ui (hide on login screen, show once in village/combat)
  setInterval(() => {
    const ui = document.getElementById('ui');
    const inGame = !!(ui && !ui.classList.contains('hidden'));
    dock.classList.toggle('visible', inGame);
    qdock.classList.toggle('visible', inGame);
    if (!inGame && isLootBlVisible() && typeof window.__l1sUnmountLootBl === 'function') {
      window.__l1sUnmountLootBl();
    }
  }, 400);
})();
