// ==========================================
// 存檔搬家與備份工具 (save_transfer.js)
// 支援：本機 JSON 匯出入 + 雙軌雲端轉移碼 (Edge 代理優先 + Litterbox 直連備援) + 指定單一帳號或全部帳號轉移
// ==========================================
(function() {
  'use strict';

  const LB_API = 'https://litterbox.catbox.moe/resources/internals/api.php';
  const LB_FILE = 'https://litter.catbox.moe/';
  const FORMAT = 'l1s-offline-save';
  const SCHEMA = 1;

  // 1. 樣式注入
  const style = document.createElement('style');
  style.textContent = `
    #l1s_save_btn {
      position: fixed;
      top: 10px;
      right: 10px;
      z-index: 9999998;
      height: 28px;
      padding: 0 12px;
      background: linear-gradient(135deg, #10b981 0%, #059669 100%);
      color: #ffffff;
      border: 1px solid #34d399;
      border-radius: 14px;
      display: flex;
      align-items: center;
      justify-content: center;
      font: bold 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      cursor: pointer;
      box-shadow: 0 2px 10px rgba(16, 185, 129, 0.4);
      user-select: none;
      transition: transform 0.15s, box-shadow 0.15s;
    }
    #l1s_save_btn:hover {
      transform: translateY(-1px);
      box-shadow: 0 4px 14px rgba(16, 185, 129, 0.6);
      border-color: #6ee7b7;
    }
    dialog#l1s_save_modal {
      margin: auto;
      padding: 0;
      border: 0;
      background: transparent;
      width: 90%;
      max-width: 440px;
      max-height: 92vh;
      overflow: visible;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    dialog#l1s_save_modal[open] {
      display: flex;
      align-items: center;
      justify-content: center;
    }
    dialog#l1s_save_modal::backdrop {
      background: rgba(0, 0, 0, 0.75);
      backdrop-filter: blur(4px);
      overflow: hidden;
      overscroll-behavior: contain;
    }
    dialog#l1s_save_modal:modal {
      overscroll-behavior: contain;
    }
    .l1s-card {
      background: #181d2a;
      border: 1px solid #374151;
      border-radius: 12px;
      width: 100%;
      max-height: 90vh;
      box-shadow: 0 16px 36px rgba(0, 0, 0, 0.6);
      color: #e5e7eb;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }
    .l1s-card-header {
      padding: 12px 18px;
      background: #111827;
      border-bottom: 1px solid #374151;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: bold;
      color: #f3f4f6;
    }
    .l1s-card-header h1 {
      margin: 0;
      font-size: 14px;
      font-weight: bold;
      color: #f3f4f6;
    }
    .l1s-close-btn {
      cursor: pointer;
      font-size: 20px;
      line-height: 1;
      color: #9ca3af;
      padding: 2px 6px;
      background: transparent;
      border: 0;
      border-radius: 4px;
    }
    .l1s-close-btn:hover { color: #fff; background: rgba(255, 255, 255, 0.08); }
    .l1s-card-body {
      padding: 18px;
      font-size: 13px;
      line-height: 1.5;
      overflow-y: auto;
    }
    .l1s-section-title {
      font-size: 13px;
      font-weight: bold;
      color: #34d399;
      margin-bottom: 6px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .l1s-desc {
      color: #9ca3af;
      font-size: 12px;
      margin-bottom: 10px;
    }
    .l1s-scope-box {
      background: #111827;
      border: 1px solid #374151;
      border-radius: 8px;
      padding: 10px 12px;
      margin-bottom: 12px;
    }
    .l1s-scope-label {
      display: block;
      font-size: 12px;
      font-weight: bold;
      color: #a7f3d0;
      margin-bottom: 6px;
    }
    .l1s-select {
      width: 100%;
      background: #1f2937;
      border: 1px solid #4b5563;
      border-radius: 6px;
      padding: 7px 10px;
      color: #f3f4f6;
      font-size: 13px;
      outline: none;
    }
    .l1s-select:focus {
      border-color: #10b981;
    }
    .l1s-btn-group {
      display: flex;
      gap: 8px;
      margin-bottom: 12px;
    }
    .l1s-btn {
      flex: 1;
      padding: 8px 12px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: bold;
      cursor: pointer;
      border: 1px solid #4b5563;
      background: #252d3d;
      color: #e5e7eb;
      transition: background 0.15s, border-color 0.15s;
    }
    .l1s-btn:hover {
      background: #374151;
      border-color: #6b7280;
    }
    .l1s-btn:disabled {
      opacity: 0.6;
      cursor: not-allowed;
    }
    .l1s-btn-primary {
      background: linear-gradient(135deg, #10b981 0%, #059669 100%);
      border-color: #34d399;
      color: #ffffff;
    }
    .l1s-btn-primary:hover {
      background: linear-gradient(135deg, #059669 0%, #047857 100%);
      border-color: #6ee7b7;
    }
    .l1s-code-box {
      display: flex;
      gap: 8px;
      margin-top: 8px;
    }
    .l1s-input {
      flex: 1;
      background: #111827;
      border: 1px solid #374151;
      border-radius: 6px;
      padding: 8px 10px;
      color: #fff;
      font-size: 14px;
      font-family: monospace;
      outline: none;
    }
    .l1s-input:focus {
      border-color: #10b981;
    }
    .l1s-result-tag {
      background: #064e3b;
      border: 1px solid #059669;
      color: #a7f3d0;
      padding: 10px;
      border-radius: 6px;
      font-size: 12px;
      text-align: center;
      margin-bottom: 12px;
      display: none;
    }
    .l1s-result-tag b {
      font-size: 18px;
      letter-spacing: 2px;
      color: #34d399;
      font-family: monospace;
    }
    .l1s-status-note {
      font-size: 11px;
      color: #9ca3af;
      margin-top: 6px;
      line-height: 1.4;
    }
  `;
  document.head.appendChild(style);

  // 2. 介面建立
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.id = 'l1s_save_btn';
  btn.textContent = '💾 存檔管理';
  btn.style.display = 'none';
  document.body.appendChild(btn);

  function syncSaveBtnVisibility() {
    const lg = document.getElementById('lg');
    const ui = document.getElementById('ui');
    const onLogin = !!(lg && lg.style.display !== 'none' && (!ui || ui.classList.contains('hidden')));
    btn.style.display = onLogin ? 'flex' : 'none';
    if (!onLogin && modal && modal.open) modal.close();
  }

  const modal = document.createElement('dialog');
  modal.id = 'l1s_save_modal';
  modal.setAttribute('aria-labelledby', 'l1s_modal_title');
  modal.setAttribute('closedby', 'any');
  modal.innerHTML = `
    <div class="l1s-card">
      <div class="l1s-card-header">
        <h1 id="l1s_modal_title">💾 存檔管理與跨裝置搬家</h1>
        <button type="button" class="l1s-close-btn" id="l1s_close_modal" aria-label="關閉存檔管理視窗">&times;</button>
      </div>
      <div class="l1s-card-body">
        <!-- 轉移範圍選擇 -->
        <div class="l1s-scope-box">
          <label class="l1s-scope-label" for="l1s_acct_scope">🎯 選擇要匯出／產生轉移碼的帳號</label>
          <select id="l1s_acct_scope" class="l1s-select"></select>
          <div class="l1s-status-note" id="l1s_scope_note">選「指定帳號」時只打包該帳號與名下角色；套用至新裝置時會「合併」過去，不會蓋掉新裝置原有的其他帳號。</div>
        </div>

        <!-- 雲端轉移碼 -->
        <div class="l1s-section-title">🔑 快速搬家（免傳檔案代碼同步）</div>
        <div class="l1s-desc">換手機或電腦時，先按「產生轉移碼」取得代碼，到新裝置輸入該代碼即可秒級同步角色存檔（區分大小寫）。</div>
        <div class="l1s-btn-group">
          <button type="button" class="l1s-btn l1s-btn-primary" id="l1s_gen_code">產生轉移碼</button>
        </div>
        <div id="l1s_code_display" class="l1s-result-tag"></div>
        <div class="l1s-code-box">
          <input type="text" id="l1s_code_input" class="l1s-input" aria-label="輸入轉移代碼" placeholder="輸入轉移代碼 (區分大小寫)" maxlength="32" autocomplete="off" autocapitalize="off" spellcheck="false">
          <button type="button" class="l1s-btn" id="l1s_apply_code" style="flex:0 0 90px;">套用存檔</button>
        </div>
        <div class="l1s-status-note" id="l1s_tip_text">※ 提示：必須先在遊戲內建立帳號與角色，才會有存檔可供轉移。</div>

        <hr style="border:0;border-top:1px solid #374151;margin:16px 0;">

        <!-- 本地檔案備份 -->
        <div class="l1s-section-title">📂 本機檔案備份與還原</div>
        <div class="l1s-desc">完全離線，依上方所選帳號（全部或指定帳號）下載成 .json 檔案永久保存，不怕清理快取或換瀏覽器。</div>
        <div class="l1s-btn-group" style="margin-bottom:0;">
          <button type="button" class="l1s-btn" id="l1s_export_file">📤 匯出存檔檔案</button>
          <button type="button" class="l1s-btn" id="l1s_import_file">📥 匯入存檔檔案</button>
        </div>
        <input type="file" id="l1s_file_picker" accept=".json" style="display:none;">

        <hr style="border:0;border-top:1px solid #374151;margin:16px 0;">

        <!-- 強制重讀快取 -->
        <div class="l1s-section-title">🔄 圖片／資源快取修復（保留存檔）</div>
        <div class="l1s-desc">若手機或瀏覽器遇到圖片缺圖或剛更新網站未生效，點此強制重抓最新素材與程式，不會刪除角色存檔。</div>
        <div class="l1s-btn-group" style="margin-bottom:0;">
          <button type="button" class="l1s-btn" id="l1s_force_refresh">🔄 強制重讀快取</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  // Light-dismiss fallback for browsers without <dialog closedby="any">
  if (!('closedBy' in HTMLDialogElement.prototype)) {
    const outside = (e) => {
      const card = modal.querySelector('.l1s-card');
      const r = (card || modal).getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    modal.addEventListener('pointerdown', (e) => { pressedOutside = modal.open && outside(e); });
    modal.addEventListener('pointerup', (e) => { if (modal.open && pressedOutside && outside(e)) modal.close(); });
  }

  function getAccountsMap() {
    try {
      const raw = JSON.parse(localStorage.getItem('l1s_accts') || '{}');
      return (raw && typeof raw === 'object' && !Array.isArray(raw)) ? raw : {};
    } catch (e) {
      return {};
    }
  }

  function getAccountPwsMap() {
    try {
      const raw = JSON.parse(localStorage.getItem('l1s_acctpws') || '{}');
      return (raw && typeof raw === 'object' && !Array.isArray(raw)) ? raw : {};
    } catch (e) {
      return {};
    }
  }

  const scopeSelect = document.getElementById('l1s_acct_scope');
  const scopeNote = document.getElementById('l1s_scope_note');

  function refreshScopeOptions() {
    const accts = getAccountsMap();
    const acctIds = Object.keys(accts);
    const prevVal = scopeSelect.value;
    let totalChars = 0;
    for (const id of acctIds) {
      if (accts[id] && Array.isArray(accts[id].chars)) totalChars += accts[id].chars.length;
    }

    scopeSelect.innerHTML = '';
    const allOpt = document.createElement('option');
    allOpt.value = '';
    allOpt.textContent = acctIds.length
      ? `全部帳號（整機完整備份，共 ${acctIds.length} 個帳號 / ${totalChars} 個角色）`
      : '全部帳號（目前本機尚無帳號）';
    scopeSelect.appendChild(allOpt);

    for (const id of acctIds) {
      const chars = (accts[id] && Array.isArray(accts[id].chars)) ? accts[id].chars : [];
      const names = chars.map(c => c && c.name).filter(Boolean);
      const preview = names.length ? `：${names.slice(0, 3).join('、')}${names.length > 3 ? '…' : ''}` : '';
      const opt = document.createElement('option');
      opt.value = id;
      opt.textContent = `僅帳號「${id}」（${chars.length} 個角色${preview}）`;
      scopeSelect.appendChild(opt);
    }

    if (prevVal && acctIds.includes(prevVal)) {
      scopeSelect.value = prevVal;
    } else {
      scopeSelect.value = '';
    }
    updateScopeNote();
  }

  function updateScopeNote() {
    const sel = scopeSelect.value;
    if (!sel) {
      scopeNote.textContent = '目前為「全部帳號」：匯出整台裝置存檔；套用到新裝置時會覆蓋該裝置現有全部存檔。';
    } else {
      scopeNote.textContent = `目前僅轉移帳號「${sel}」：只會打包這個帳號與其角色倉庫；套用至新裝置時會「合併」進去，不會刪除其他帳號。`;
    }
  }

  scopeSelect.onchange = updateScopeNote;

  // 事件綁定
  btn.onclick = () => {
    refreshScopeOptions();
    modal.showModal();
  };
  document.getElementById('l1s_close_modal').onclick = () => modal.close();

  // 僅在登入相關畫面顯示「存檔管理」，進入遊戲後隱藏（避免遮住右上角座標與小地圖）
  try {
    const mo = new MutationObserver(syncSaveBtnVisibility);
    const lgEl = document.getElementById('lg');
    const uiEl = document.getElementById('ui');
    if (lgEl) mo.observe(lgEl, { attributes: true, attributeFilter: ['style'] });
    if (uiEl) mo.observe(uiEl, { attributes: true, attributeFilter: ['class'] });
  } catch (e) {}
  syncSaveBtnVisibility();
  setInterval(syncSaveBtnVisibility, 400);

  function isAccountKey(key, acctId) {
    if (!key || !acctId) return false;
    const mid = '@' + acctId + '@';
    const end = '@' + acctId;
    return key.includes(mid) || key.endsWith(end);
  }

  // 3. 存檔打包與驗證
  function buildSavePack(targetAcct) {
    const acctFilter = (typeof targetAcct === 'string' && targetAcct.trim()) ? targetAcct.trim() : '';
    const data = {};

    if (!acctFilter) {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && (k.startsWith('l1s_') || k.startsWith('save_'))) {
          data[k] = localStorage.getItem(k);
        }
      }
      return {
        format: FORMAT,
        schema: SCHEMA,
        time: new Date().toISOString(),
        keysCount: Object.keys(data).length,
        data: data
      };
    }

    const accts = getAccountsMap();
    const acctEntry = accts[acctFilter];
    if (!acctEntry) {
      return {
        format: FORMAT,
        schema: SCHEMA,
        accountScope: acctFilter,
        time: new Date().toISOString(),
        keysCount: 0,
        data: {}
      };
    }

    data['l1s_accts'] = JSON.stringify({ [acctFilter]: acctEntry });
    const pws = getAccountPwsMap();
    if (typeof pws[acctFilter] === 'string') {
      data['l1s_acctpws'] = JSON.stringify({ [acctFilter]: pws[acctFilter] });
    }
    const charNames = new Set(
      (Array.isArray(acctEntry.chars) ? acctEntry.chars : [])
        .map(c => c && c.name)
        .filter(Boolean)
    );

    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (!k) continue;
      if (isAccountKey(k, acctFilter)) {
        data[k] = localStorage.getItem(k);
      } else if (k.startsWith('l1s_save2_') && charNames.has(k.slice('l1s_save2_'.length))) {
        data[k] = localStorage.getItem(k);
      }
    }

    data['l1s_lastacct'] = acctFilter;
    if (typeof pws[acctFilter] === 'string') {
      data['l1s_lastpw'] = pws[acctFilter];
    } else if (localStorage.getItem('l1s_lastacct') === acctFilter && localStorage.getItem('l1s_lastpw')) {
      data['l1s_lastpw'] = localStorage.getItem('l1s_lastpw');
    }

    return {
      format: FORMAT,
      schema: SCHEMA,
      accountScope: acctFilter,
      time: new Date().toISOString(),
      keysCount: Object.keys(data).length,
      data: data
    };
  }

  function applySavePack(pack) {
    if (!pack || typeof pack !== 'object') {
      alert('❌ 存檔格式錯誤：非有效的 JSON 資料！');
      return;
    }
    // 防呆：檢測是否誤匯入放置天堂存檔
    if (pack.format === 'idle-lineage-full') {
      alert('⚠️ 這是《放置天堂 (idle-lineage)》的存檔！\n這是兩款完全不同的遊戲，無法相容套用。');
      return;
    }

    const data = pack.data || pack.keys;
    if (!data || typeof data !== 'object' || Object.keys(data).length === 0) {
      alert('❌ 該轉移碼內的存檔是空的！（產生轉移碼時尚未建立角色）');
      return;
    }

    let srcAccts = {};
    try {
      srcAccts = JSON.parse(data['l1s_accts'] || '{}') || {};
    } catch (e) {}

    // 指定單一帳號匯入：只合併該帳號，不動本機其他帳號
    const scopedAcct = (typeof pack.accountScope === 'string' && pack.accountScope.trim())
      ? pack.accountScope.trim()
      : '';

    if (scopedAcct) {
      const targetEntry = srcAccts[scopedAcct];
      if (!targetEntry || typeof targetEntry !== 'object') {
        alert(`❌ 找不到指定帳號「${scopedAcct}」的帳號資料！`);
        return;
      }
      const charCount = Array.isArray(targetEntry.chars) ? targetEntry.chars.length : 0;
      const curAccts = getAccountsMap();
      const existsLocally = !!curAccts[scopedAcct];
      const msg =
        `⚠️ 準備匯入「指定帳號：${scopedAcct}」：\n` +
        `包含 ${Object.keys(data).length} 筆資料（共 ${charCount} 個角色）。\n\n` +
        (existsLocally
          ? `本機已存在帳號「${scopedAcct}」，將會更新覆蓋該帳號資料（其他帳號會完整保留）。`
          : `將會把帳號「${scopedAcct}」合併加入這台裝置（不會覆蓋現有其他帳號）。`) +
        `\n\n確定要套用嗎？`;
      if (!confirm(msg)) return;

      // 先清掉本機同帳號的舊 key，避免殘留同名/舊角色碎片
      const toRemove = [];
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && isAccountKey(k, scopedAcct)) toRemove.push(k);
      }
      toRemove.forEach(k => localStorage.removeItem(k));

      const scopedChars = new Set(
        (Array.isArray(targetEntry.chars) ? targetEntry.chars : [])
          .map(c => c && c.name)
          .filter(Boolean)
      );
      for (const k in data) {
        if (!Object.prototype.hasOwnProperty.call(data, k)) continue;
        if (isAccountKey(k, scopedAcct) || (k.startsWith('l1s_save2_') && scopedChars.has(k.slice('l1s_save2_'.length)))) {
          localStorage.setItem(k, data[k]);
        }
      }

      curAccts[scopedAcct] = targetEntry;
      localStorage.setItem('l1s_accts', JSON.stringify(curAccts));

      try {
        const srcPws = JSON.parse(data['l1s_acctpws'] || '{}') || {};
        if (typeof srcPws[scopedAcct] === 'string') {
          const curPws = getAccountPwsMap();
          curPws[scopedAcct] = srcPws[scopedAcct];
          localStorage.setItem('l1s_acctpws', JSON.stringify(curPws));
        }
      } catch (e) {}

      localStorage.setItem('l1s_lastacct', scopedAcct);
      if (typeof data['l1s_lastpw'] === 'string') {
        localStorage.setItem('l1s_lastpw', data['l1s_lastpw']);
      } else {
        localStorage.removeItem('l1s_lastpw');
      }

      alert(`✅ 帳號「${scopedAcct}」已合併匯入成功！點擊確定重新載入遊戲。`);
      location.reload();
      return;
    }

    // 整機存檔還原：計算角色數並覆蓋全部 l1s_/save_ 資料
    let charCount = 0;
    for (const a in srcAccts) {
      if (srcAccts[a] && Array.isArray(srcAccts[a].chars)) charCount += srcAccts[a].chars.length;
    }

    const msg = `⚠️ 準備套用全部帳號存檔：\n包含 ${Object.keys(data).length} 筆資料 (共約 ${charCount} 個角色)。\n\n確定要覆蓋這台裝置現有的全部遊戲存檔嗎？`;
    if (!confirm(msg)) return;

    const toRemove = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && (k.startsWith('l1s_') || k.startsWith('save_'))) toRemove.push(k);
    }
    toRemove.forEach(k => localStorage.removeItem(k));

    for (const k in data) {
      if (Object.prototype.hasOwnProperty.call(data, k)) {
        localStorage.setItem(k, data[k]);
      }
    }
    alert('✅ 存檔還原成功！點擊確定重新載入遊戲。');
    location.reload();
  }

  // 4. 本地檔案匯出／匯入
  document.getElementById('l1s_export_file').onclick = () => {
    const selAcct = scopeSelect.value;
    const pack = buildSavePack(selAcct);
    if (pack.keysCount === 0) {
      alert('⚠️ 選定的目標目前沒有任何角色存檔！\n請先在遊戲中建立帳號與角色後，再進行備份。');
      return;
    }
    const str = JSON.stringify(pack, null, 2);
    const blob = new Blob([str], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const date = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    const safeTag = selAcct ? ('_' + selAcct.replace(/[^a-zA-Z0-9_\-\u4e00-\u9fff]/g, '_')) : '';
    a.href = url;
    a.download = `l1s_save${safeTag}_${date}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const filePicker = document.getElementById('l1s_file_picker');
  document.getElementById('l1s_import_file').onclick = () => filePicker.click();
  filePicker.onchange = (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      try {
        const pack = JSON.parse(ev.target.result);
        applySavePack(pack);
      } catch (err) {
        alert('❌ 讀取檔案失敗：無效的 JSON 檔案');
      }
    };
    reader.readAsText(file);
    filePicker.value = '';
  };

  // 5. 雙軌雲端轉移碼 (同網域 Edge 代理優先 + 直連 Litterbox 備援)
  const genBtn = document.getElementById('l1s_gen_code');
  const codeDisplay = document.getElementById('l1s_code_display');

  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {}
    try {
      const temp = document.createElement('textarea');
      temp.value = text;
      temp.style.position = 'fixed';
      temp.style.opacity = '0';
      document.body.appendChild(temp);
      temp.focus();
      temp.select();
      const res = document.execCommand('copy');
      document.body.removeChild(temp);
      return res;
    } catch (e) {
      return false;
    }
  }

  genBtn.onclick = async () => {
    const selAcct = scopeSelect.value;
    const pack = buildSavePack(selAcct);
    if (pack.keysCount === 0) {
      alert('⚠️ 選定的目標目前沒有任何遊戲存檔！\n請先在遊戲內建立帳號與角色，有存檔後才能產生轉移碼。');
      return;
    }

    genBtn.disabled = true;
    genBtn.textContent = '正在上傳生成中...';
    try {
      const text = JSON.stringify(pack);
      let code = null;
      const errList = [];

      // 軌道一：若為 HTTP/HTTPS 網站，優先走同網域 Edge 代理（paste.rs + dpaste.org）
      if (location.protocol !== 'file:') {
        try {
          const r1 = await fetch('/api/transfer', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: text
          });
          const j1 = await r1.json().catch(() => null);
          if (j1 && j1.ok && j1.code) {
            code = j1.code;
          } else {
            errList.push('Edge: ' + ((j1 && j1.error) || ('HTTP ' + r1.status)));
          }
        } catch (e1) {
          errList.push('Edge: ' + (e1.message || '連線失敗'));
        }
      }

      // 軌道二：若為本機開啟或 Edge 代理未啟用/失敗，走瀏覽器直連 Litterbox
      if (!code) {
        try {
          const fd = new FormData();
          fd.append('reqtype', 'fileupload');
          fd.append('time', '24h');
          fd.append('fileToUpload', new Blob([text], { type: 'application/json' }), 'l1s_save.json');
          const r2 = await fetch(LB_API, { method: 'POST', body: fd });
          const u = await r2.text();
          if (r2.ok) {
            const m = u.match(/([a-z0-9]{6})\.json/i);
            if (m) code = m[1].toLowerCase();
            else errList.push('Litterbox: ' + (u.trim().slice(0, 60) || '回傳格式無效'));
          } else {
            errList.push('Litterbox HTTP ' + r2.status + ': ' + u.trim().slice(0, 60));
          }
        } catch (e2) {
          errList.push('Litterbox: ' + (e2.message || '網路錯誤'));
        }
      }

      if (!code) throw new Error(errList.join(' | ') || '伺服器無回應');

      await copyText(code);

      const scopeBadge = selAcct ? `僅帳號「${selAcct}」` : '全部帳號';
      codeDisplay.style.display = 'block';
      codeDisplay.innerHTML = '';
      const row1 = document.createElement('div');
      row1.style.cssText = 'font-size:12px;margin-bottom:4px;';
      row1.appendChild(document.createTextNode(`${scopeBadge} 轉移代碼：`));
      const bCode = document.createElement('b');
      bCode.style.cssText = 'font-size:20px;letter-spacing:2px;color:#34d399;font-family:monospace;';
      bCode.textContent = code;
      row1.appendChild(bCode);
      const manualCopy = document.createElement('button');
      manualCopy.type = 'button';
      manualCopy.id = 'l1s_manual_copy_btn';
      manualCopy.textContent = '複製代碼';
      manualCopy.style.cssText = 'margin-left:8px;padding:3px 8px;font-size:11px;cursor:pointer;border-radius:4px;border:1px solid #34d399;background:#059669;color:#fff;';
      row1.appendChild(manualCopy);
      const row2 = document.createElement('div');
      row2.style.cssText = 'font-size:11px;color:#a7f3d0;';
      row2.textContent = '（代碼已複製到剪貼簿，請至新裝置輸入此代碼套用）';
      codeDisplay.appendChild(row1);
      codeDisplay.appendChild(row2);

      manualCopy.onclick = async () => {
        await copyText(code);
        manualCopy.textContent = '已複製！';
        setTimeout(() => { manualCopy.textContent = '複製代碼'; }, 1500);
      };
    } catch (err) {
      alert('❌ 產生轉移碼失敗：' + (err.message || '網路問題') + '\n建議改用下方【匯出存檔檔案】。');
    } finally {
      genBtn.disabled = false;
      genBtn.textContent = '產生轉移碼';
    }
  };

  const applyBtn = document.getElementById('l1s_apply_code');
  applyBtn.onclick = async () => {
    let raw = document.getElementById('l1s_code_input').value.trim();
    if (raw.includes('/')) raw = raw.slice(raw.lastIndexOf('/') + 1);
    raw = raw.replace(/\.json$/i, '').trim();

    const m = raw.match(/([a-zA-Z0-9_-]{3,32})/);
    if (!m) {
      alert('❌ 請輸入正確的轉移代碼');
      return;
    }
    const code = m[1];
    applyBtn.disabled = true;
    applyBtn.textContent = '讀取中...';

    try {
      let pack = null;
      const errList = [];

      // 軌道一：同網域 Edge 代理（相容 paste.rs / dpaste.org / litterbox）
      if (location.protocol !== 'file:') {
        try {
          const r1 = await fetch(`/api/transfer?code=${encodeURIComponent(code)}`);
          const j1 = await r1.json().catch(() => null);
          if (j1 && j1.ok && j1.data) {
            pack = j1.data;
          } else {
            errList.push((j1 && j1.error) || ('Edge HTTP ' + r1.status));
          }
        } catch (e1) {
          errList.push('Edge: ' + (e1.message || '連線失敗'));
        }
      }

      // 軌道二：直連 Litterbox 備援（不帶額外標頭以避免觸發 OPTIONS 405）
      if (!pack && /^[a-zA-Z0-9]{6}$/.test(code)) {
        try {
          const r2 = await fetch(`${LB_FILE}${code.toLowerCase()}.json`);
          if (r2.ok) {
            pack = await r2.json();
          } else {
            errList.push('Litterbox HTTP ' + r2.status);
          }
        } catch (e2) {
          errList.push('Litterbox: ' + (e2.message || '網路錯誤'));
        }
      }

      if (!pack) {
        throw new Error(errList.join(' | ') || '代碼不存在或已過期');
      }

      applySavePack(pack);
    } catch (err) {
      alert('❌ 套用存檔失敗：' + (err.message || '網路錯誤') + '\n建議使用下方【匯入存檔檔案】直接還原。');
    } finally {
      applyBtn.disabled = false;
      applyBtn.textContent = '套用存檔';
    }
  };

  const forceRefreshBtn = document.getElementById('l1s_force_refresh');
  if (forceRefreshBtn) {
    forceRefreshBtn.onclick = async () => {
      forceRefreshBtn.disabled = true;
      forceRefreshBtn.textContent = '🔄 清除快取並重整中...';
      try {
        if (typeof caches !== 'undefined' && caches.keys) {
          const ks = await caches.keys();
          await Promise.all(ks.map(k => caches.delete(k)));
        }
      } catch (e) {}
      try {
        if (navigator.serviceWorker && navigator.serviceWorker.getRegistrations) {
          const regs = await navigator.serviceWorker.getRegistrations();
          await Promise.all(regs.map(r => r.unregister()));
        }
      } catch (e) {}
      try {
        localStorage.removeItem('l1s_miss_sent');
        localStorage.setItem('__asset_cache_v', String(Date.now()));
      } catch (e) {}
      try {
        const u = new URL(location.href);
        u.searchParams.set('_rc', String(Date.now()));
        location.replace(u.toString());
      } catch (e) {
        location.reload();
      }
    };
  }
})();
