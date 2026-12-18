// ==========================================
// 存檔搬家與備份工具 (save_transfer.js)
// 支援：本機 JSON 匯出入 + 雙軌雲端轉移碼 (Edge 代理優先 + Litterbox 直連備援)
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
    #l1s_save_modal {
      position: fixed;
      top: 0; left: 0; width: 100vw; height: 100vh;
      background: rgba(0, 0, 0, 0.75);
      backdrop-filter: blur(4px);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 9999999;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    #l1s_save_modal.active { display: flex; }
    .l1s-card {
      background: #181d2a;
      border: 1px solid #374151;
      border-radius: 12px;
      width: 90%;
      max-width: 440px;
      box-shadow: 0 16px 36px rgba(0, 0, 0, 0.6);
      color: #e5e7eb;
      overflow: hidden;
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
    .l1s-close-btn {
      cursor: pointer;
      font-size: 18px;
      color: #9ca3af;
      padding: 0 4px;
    }
    .l1s-close-btn:hover { color: #fff; }
    .l1s-card-body {
      padding: 18px;
      font-size: 13px;
      line-height: 1.5;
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
      margin-top: 4px;
      line-height: 1.4;
    }
  `;
  document.head.appendChild(style);

  // 2. 介面建立
  const btn = document.createElement('div');
  btn.id = 'l1s_save_btn';
  btn.innerHTML = '💾 存檔管理';
  btn.style.display = 'none';
  document.body.appendChild(btn);

  function syncSaveBtnVisibility() {
    const lg = document.getElementById('lg');
    const ui = document.getElementById('ui');
    const onLogin = !!(lg && lg.style.display !== 'none' && (!ui || ui.classList.contains('hidden')));
    btn.style.display = onLogin ? 'flex' : 'none';
    if (!onLogin && modal && modal.classList.contains('active')) modal.classList.remove('active');
  }

  const modal = document.createElement('div');
  modal.id = 'l1s_save_modal';
  modal.innerHTML = `
    <div class="l1s-card">
      <div class="l1s-card-header">
        <span>💾 存檔管理與跨裝置搬家</span>
        <span class="l1s-close-btn" id="l1s_close_modal">&times;</span>
      </div>
      <div class="l1s-card-body">
        <!-- 雲端轉移碼 -->
        <div class="l1s-section-title">🔑 快速搬家（免傳檔案代碼同步）</div>
        <div class="l1s-desc">換手機或電腦時，先按「產生轉移碼」取得代碼，到新裝置輸入該代碼即可秒級同步角色存檔（區分大小寫）。</div>
        <div class="l1s-btn-group">
          <button class="l1s-btn l1s-btn-primary" id="l1s_gen_code">產生轉移碼</button>
        </div>
        <div id="l1s_code_display" class="l1s-result-tag"></div>
        <div class="l1s-code-box">
          <input type="text" id="l1s_code_input" class="l1s-input" placeholder="輸入轉移代碼 (區分大小寫)" maxlength="32" autocomplete="off" autocapitalize="off" spellcheck="false">
          <button class="l1s-btn" id="l1s_apply_code" style="flex:0 0 90px;">套用存檔</button>
        </div>
        <div class="l1s-status-note" id="l1s_tip_text">※ 提示：必須先在遊戲內建立帳號與角色，才會有存檔可供轉移。</div>

        <hr style="border:0;border-top:1px solid #374151;margin:16px 0;">

        <!-- 本地檔案備份 -->
        <div class="l1s-section-title">📂 本機檔案備份與還原</div>
        <div class="l1s-desc">完全離線，將整份存檔下載成 .json 檔案永久保存，不怕清理快取或換瀏覽器。</div>
        <div class="l1s-btn-group" style="margin-bottom:0;">
          <button class="l1s-btn" id="l1s_export_file">📤 匯出存檔檔案</button>
          <button class="l1s-btn" id="l1s_import_file">📥 匯入存檔檔案</button>
        </div>
        <input type="file" id="l1s_file_picker" accept=".json" style="display:none;">

        <hr style="border:0;border-top:1px solid #374151;margin:16px 0;">

        <!-- 強制重讀快取 -->
        <div class="l1s-section-title">🔄 圖片／資源快取修復（保留存檔）</div>
        <div class="l1s-desc">若手機或瀏覽器遇到圖片缺圖或剛更新網站未生效，點此強制重抓最新素材與程式，不會刪除角色存檔。</div>
        <div class="l1s-btn-group" style="margin-bottom:0;">
          <button class="l1s-btn" id="l1s_force_refresh">🔄 強制重讀快取</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  // 事件綁定
  btn.onclick = () => modal.classList.add('active');
  document.getElementById('l1s_close_modal').onclick = () => modal.classList.remove('active');
  modal.onclick = (e) => { if (e.target === modal) modal.classList.remove('active'); };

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

  // 3. 存檔打包與驗證
  function buildSavePack() {
    const data = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && (k.startsWith('l1s_') || k.startsWith('save_'))) {
        data[k] = localStorage.getItem(k);
      }
    }
    const count = Object.keys(data).length;
    return {
      format: FORMAT,
      schema: SCHEMA,
      time: new Date().toISOString(),
      keysCount: count,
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

    // 計算角色數
    let charCount = 0;
    try {
      const accts = JSON.parse(data['l1s_accts'] || '{}');
      for (const a in accts) {
        if (Array.isArray(accts[a].chars)) charCount += accts[a].chars.length;
      }
    } catch (e) {}

    const msg = `⚠️ 準備套用存檔：\n包含 ${Object.keys(data).length} 筆資料 (共約 ${charCount} 個角色)。\n\n確定要覆蓋這台裝置現有的遊戲存檔嗎？`;
    if (!confirm(msg)) return;

    // 清除舊存檔並還原
    const toRemove = [];
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && (k.startsWith('l1s_') || k.startsWith('save_'))) toRemove.push(k);
    }
    toRemove.forEach(k => localStorage.removeItem(k));

    for (const k in data) {
      localStorage.setItem(k, data[k]);
    }
    alert('✅ 存檔還原成功！點擊確定重新載入遊戲。');
    location.reload();
  }

  // 4. 本地檔案匯出／匯入
  document.getElementById('l1s_export_file').onclick = () => {
    const pack = buildSavePack();
    if (pack.keysCount === 0) {
      alert('⚠️ 目前本機還沒有任何角色存檔！\n請先在遊戲中建立帳號與角色後，再進行備份。');
      return;
    }
    const str = JSON.stringify(pack, null, 2);
    const blob = new Blob([str], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const date = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    a.href = url;
    a.download = `l1s_save_${date}.json`;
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
    const pack = buildSavePack();
    if (pack.keysCount === 0) {
      alert('⚠️ 目前本機還沒有任何遊戲存檔！\n請先在遊戲內建立帳號與角色，有存檔後才能產生轉移碼。');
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

      codeDisplay.style.display = 'block';
      codeDisplay.innerHTML = `
        <div style="font-size:12px;margin-bottom:4px;">
          轉移代碼：<b style="font-size:20px;letter-spacing:2px;color:#34d399;font-family:monospace;">${code}</b>
          <button id="l1s_manual_copy_btn" style="margin-left:8px;padding:3px 8px;font-size:11px;cursor:pointer;border-radius:4px;border:1px solid #34d399;background:#059669;color:#fff;">複製代碼</button>
        </div>
        <div style="font-size:11px;color:#a7f3d0;">（代碼已複製到剪貼簿，請至新裝置輸入此代碼套用）</div>
      `;

      const manualCopy = document.getElementById('l1s_manual_copy_btn');
      if (manualCopy) {
        manualCopy.onclick = async () => {
          await copyText(code);
          manualCopy.textContent = '已複製！';
          setTimeout(() => { manualCopy.textContent = '複製代碼'; }, 1500);
        };
      }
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
