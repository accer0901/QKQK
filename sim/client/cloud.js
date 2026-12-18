// 天堂倖存者：連線伺服器（帳號、角色、雲端存檔）
// 沒有伺服器時（例如直接開 index.html 測試）自動退回「本機模式」，行為跟以前完全一樣。
(function(){
  const API=(typeof window.L1S_API==='string')?window.L1S_API.replace(/\/$/,''):'';
  const KEYS=new Set(['l1s_save2','l1s_pl','l1s_wh','l1s_up','l1s_pots','l1s_dolls','l1s_doll','l1s_dtok','l1s_cards','l1s_csel','l1s_best','l1s_loot','l1s_dog','l1s_ap']);
  const si=Storage.prototype.setItem,ri=Storage.prototype.removeItem;
  const C=window.CLOUD={mode:'local',user:'',token:'',chars:[],char:'',pend:{set:{},del:{}},timer:0,ready:null,resumed:false,gm:false};
  const MOBILE=('ontouchstart' in window)||navigator.maxTouchPoints>0||/[?&]touch=1/.test(location.search);   // 手機／觸控裝置：記住登入；電腦：每次開網頁都要重新登入
  if(MOBILE){try{C.token=localStorage.getItem('l1s_token')||'';}catch(e){}}else{C.token='';try{localStorage.removeItem('l1s_token');}catch(e){}}
  class Err extends Error{constructor(m,code,status){super(m);this.code=code;this.status=status;}}
  async function req(method,path,body,opt){
    const h={};if(body!==undefined)h['Content-Type']='application/json';if(C.token)h.Authorization='Bearer '+C.token;
    let r;
    try{r=await fetch(API+path,{method,headers:h,body:body!==undefined?JSON.stringify(body):undefined,keepalive:!!(opt&&opt.keepalive)});}
    catch(e){throw new Err('連不上伺服器，請檢查網路後再試。','network',0);}
    let j=null;try{j=await r.json();}catch(e){}
    if(!r.ok||!j||j.ok===false){
      if((r.status===401||(j&&j.code==='banned'))&&C.user){const was=C.char;C.token='';C.user='';try{localStorage.removeItem('l1s_token');}catch(e){}if(was&&C.onKick){try{C.onKick((j&&j.code==='banned')?j.error:'你已被管理員請出遊戲，或是登入已過期。請重新登入。',!!(j&&j.code==='banned'));}catch(e2){}}}
      const er=new Err(((j&&j.error)||'伺服器發生錯誤')+((j&&j.detail)?'（'+j.detail+'）':''),(j&&j.code)||'server',r.status);if(j&&j.fix)er.fix=j.fix;if(j&&typeof j.rev==='string')er.rev=j.rev;if(j&&j.qt){er.qt=j.qt;er.pos=j.pos;er.online=j.online;er.cap=j.cap;}throw er;
    }
    return j;
  }
  C.api=(method,path,body)=>req(method,path,body);
  C.putRaw=async(path,blob,ct)=>{const h={'Content-Type':ct||'application/octet-stream'};if(C.token)h.Authorization='Bearer '+C.token;const r=await fetch(API+path,{method:'POST',headers:h,body:blob});let j=null;try{j=await r.json();}catch(e){}if(!r.ok||!j||j.ok===false)throw new Err((j&&j.error)||('上傳失敗 '+r.status),(j&&j.code)||'server',r.status);return j;};   // GM 傳手機小圖（二進位檔）
  const setTok=(j)=>{C.token=j.token;C.user=j.username;C.gm=!!j.gm;if(MOBILE)try{si.call(localStorage,'l1s_token',j.token);}catch(e){}};
  // ---- 模式偵測 ----
  // 連線版（網址玩）一定要連上伺服器：以前健康檢查 4 秒沒回應就當成單機版，玩家會看到「空的角色欄」以為角色不見（2026-11-14 修正：多試幾次、等久一點，連不上就提示，不再切成單機）
  const ONLINE_BUILD=!!(typeof window.L1S_API==='string'&&window.L1S_API);
  const health=async(ms)=>{try{const ctl=new AbortController();const t=setTimeout(()=>ctl.abort(),ms);const r=await fetch(API+'/api/health',{signal:ctl.signal,cache:'no-store'});clearTimeout(t);const j=await r.json();return !!(j&&j.ok);}catch(e){return false;}};
  C.ready=(async()=>{
    if(!API)return;
    let ok=false;
    for(let i=0;i<(ONLINE_BUILD?4:1)&&!ok;i++){ok=await health(ONLINE_BUILD?8000:4000);if(!ok&&ONLINE_BUILD)await new Promise(r=>setTimeout(r,1500));}
    if(!ok)return;
    C.mode='server';
    if(C.token){try{const m=await req('GET','/api/auth/me');C.user=m.username;C.gm=!!m.gm;C.resumed=true;}catch(e){C.token='';}}
  })();
  C.online=ONLINE_BUILD;
  C.recheck=async()=>{if(C.mode==='server')return true;if(!API)return false;const ok=await health(8000);if(ok)C.mode='server';return ok;};
  // ---- 帳號 ----
  C.login=async(u,p)=>{setTok(await req('POST','/api/auth/login',{username:u,password:p}));};
  C.register=async(u,p)=>{setTok(await req('POST','/api/auth/register',{username:u,password:p}));};
  // 排隊中：用排隊號碼牌回報（不用再送密碼）；輪到時伺服器直接給登入憑證
  C.queue=async(qt)=>{const j=await req('POST','/api/auth/queue',{qt});if(j.token){setTok(j);return {done:true};}return {done:false,pos:j.pos,online:j.online,cap:j.cap,qt:j.qt||qt};};
  C.logout=async()=>{try{await C.flush();await req('POST','/api/auth/logout');}catch(e){}C.token='';C.user='';C.gm=false;C.char='';try{ri.call(localStorage,'l1s_token');}catch(e){}};
  C.changePassword=async(u,oldP,newP)=>{await C.login(u,oldP);await req('POST','/api/auth/password',{oldPassword:oldP,newPassword:newP});};
  // ---- 角色 ----
  C.refreshChars=async()=>{C.chars=(await req('GET','/api/chars')).chars||[];return C.chars;};
  C.createChar=async(o)=>req('POST','/api/chars',o);
  C.deleteChar=async(name)=>{await req('DELETE','/api/chars/'+encodeURIComponent(name));};
  C.attach=(user,name)=>{C.flush();C.user=user||C.user;C.char=name;C.pend={set:{},del:{}};C.runP=null;setTimeout(()=>{try{C.resumePend&&C.resumePend();}catch(e){}},300);};
  // 進遊戲前：把伺服器上的角色存檔放進瀏覽器（取代這個角色在本機的舊資料）
  C.loadChar=async(name)=>{
    const j=await req('GET','/api/chars/'+encodeURIComponent(name)+'/data');
    const suf='@'+C.user+'@'+name;
    try{for(const k of Object.keys(localStorage)){const m=/^(l1s_[a-z0-9]+)@/.exec(k);if(m&&KEYS.has(m[1])&&k.endsWith(suf))ri.call(localStorage,k);}}catch(e){}
    for(const k in j.data){try{si.call(localStorage,k+suf,j.data[k]);}catch(e){}}
    C.revs[name]=(j&&typeof j.rev==='string')?j.rev:'';
    try{const o=JSON.parse(j.data.l1s_save2||'{}');lastQs=JSON.stringify(Array.isArray(o.qs)?o.qs.slice(0,16):[]);}catch(e){lastQs=null;}
    setTimeout(()=>{try{resumePend();}catch(e){}},0);
  };
  // ---- 雲端存檔：遊戲照舊寫 localStorage，這裡自動同步到伺服器 ----
  function match(k){const m=/^(l1s_[a-z0-9]+)@([^@]*)@(.*)$/.exec(k);return(m&&KEYS.has(m[1])&&m[2]===C.user&&m[3]===C.char)?m[1]:null;}
  // 【2026-11-14 伺服器權威】背包、倉庫、金幣、裝備、經驗、強化、娃娃、變身卡、召喚符：伺服器的才算數，玩家端不再上傳（以前每 6 秒整包送上去）。
  //   背包存檔裡只取「快捷格」送出（l1s_qs）；其他非帳務的畫面設定照舊。
  const NOSEND=new Set(['l1s_save2','l1s_wh','l1s_up','l1s_pots','l1s_dolls','l1s_cards','l1s_dtok','l1s_pl']);
  let lastQs=null;
  function track(b,v){
    if(NOSEND.has(b)){if(b==='l1s_save2'){let q=null;try{const o=JSON.parse(v);q=JSON.stringify(Array.isArray(o.qs)?o.qs.slice(0,16):[]);}catch(e){}if(q!=null&&q!==lastQs){lastQs=q;C.pend.set.l1s_qs=q;sched();}}return;}
    C.pend.set[b]=String(v);delete C.pend.del[b];sched();
  }
  Storage.prototype.setItem=function(k,v){si.call(this,k,v);if(this===localStorage&&C.mode==='server'&&C.char){const b=match(k);if(b)track(b,v);}};
  Storage.prototype.removeItem=function(k){ri.call(this,k);if(this===localStorage&&C.mode==='server'&&C.char){const b=match(k);if(b&&!NOSEND.has(b)){C.pend.del[b]=1;delete C.pend.set[b];sched();}}};
  // 存檔有變動就排一次上傳：以前 1.5 秒一次，戰局一直撿東西時幾乎每 1.5 秒就送一次，上千人同時在打會把伺服器塞滿（2026-11-14 改成 6 秒；離開頁面、出征結算等重要時刻照樣立刻送）
  function sched(){if(C.timer)return;C.timer=setTimeout(()=>{C.timer=0;C.flush();},6000);}
  // ---- 第二階段：伺服器是帳房。玩家端只送「請求」，伺服器算結果再把正確的背包、金幣…送回來 ----
  const ECON=new Set(['l1s_save2','l1s_wh','l1s_up','l1s_pots','l1s_dolls','l1s_cards','l1s_dtok','l1s_pl']);
  C.revs={};            // 每個角色「玩家端最後看到的伺服器存檔版本」：存檔時一起送，伺服器發現畫面是舊的就不拿來修正背包（2026-11-14 防止東西消失）
  C.reportFn=null;      // 遊戲提供：回傳「這趟出征到現在」的累計報告
  C.applyHook=null;     // 遊戲提供：把伺服器送回來的存檔套用到畫面上
  C.runP=null;          // 出征開始的請求（報告要等它完成）
  function applyFix(fix,sent){
    if(!fix)return;const suf='@'+C.user+'@'+C.char;
    for(const k in fix){try{si.call(localStorage,k+suf,fix[k]);}catch(e){}delete C.pend.set[k];}
    try{if(C.applyHook)C.applyHook(sent);}catch(e){console.warn(e);}
  }
  // ---- 協議第 2 版（2026-11-14 伺服器權威）：每個操作帶請求編號（rid），伺服器保證同一個編號只執行一次；戰局報告帶戰局編號（bid）與序號（seq）----
  const PV=2;
  C.newRid=()=>'r'+Math.random().toString(36).slice(2,10)+Date.now().toString(36)+Math.random().toString(36).slice(2,6);
  C.runId='';C.repSeq=0;
  const repOut=(r)=>{if(!r)return null;const o=JSON.parse(JSON.stringify(r));if(!o.bid&&C.runId)o.bid=C.runId;if(!Number.isInteger(o.seq))o.seq=++C.repSeq;return o;};
  async function push(ch,snap,report,opName,args,keep,noWait,rid){
    if(C.runP&&opName!=='runStart'&&!noWait){try{await C.runP;}catch(e){}}
    const set=snap.set,del=Object.keys(snap.del);
    if(!opName&&!report&&!Object.keys(set).length&&!del.length)return null;
    report=repOut(report);
    const body={set,del,pv:PV};if(report)body.report=report;if(opName){body.op=opName;body.args=args||{};}if(rid)body.rid=rid;if(C.revs[ch])body.base=C.revs[ch];
    let sent=null;
    try{
      sent=report?{loot:JSON.parse(JSON.stringify(report.loot||{})),use:JSON.parse(JSON.stringify(report.use||{}))}:null;   // 這次送出去時「已撿到／已用掉」的數量；回來時比這個多的＝送出後才撿到的，畫面上要保留
      const j=await req('PUT','/api/chars/'+encodeURIComponent(ch)+'/data',body,{keepalive:!!keep});
      if(j&&typeof j.rev==='string'&&j.rev)C.revs[ch]=j.rev;
      if(j.fix&&C.char===ch)applyFix(j.fix,sent);
      try{if(j.result&&j.result.settle&&C.onSettle&&C.char===ch)C.onSettle(j.result.settle);}catch(e){}
      if(j.gm&&j.gm.length&&C.char===ch&&C.onGm){try{C.onGm(j.gm);}catch(e){console.warn(e);}}
      return j;
    }catch(e){
      if(e.rev)C.revs[ch]=e.rev;if(e.fix&&C.char===ch)applyFix(e.fix,sent);
      if(!opName&&e.code!=='bad_save'&&C.char===ch){for(const k in set)if(!(k in C.pend.set))C.pend.set[k]=set[k];for(const k of del)if(!(k in C.pend.set))C.pend.del[k]=1;if(e.status!==401&&e.status!==400)sched();}
      throw e;
    }
  }
  // 依序送：前一個還沒回來就排隊，避免兩個請求同時改同一份存檔
  let chain=Promise.resolve();
  const queue=(f)=>{const p=chain.then(f,f);chain=p.catch(()=>{});return p;};
  const take=()=>{const s=C.pend;C.pend={set:{},del:{}};return s;};
  C.flush=(keep)=>{if(C.mode!=='server'||!C.char||!C.token)return Promise.resolve();const ch=C.char,snap=take(),rep=C.reportFn?C.reportFn():null;if(rep&&C.inRun&&C.runId){try{const pr=JSON.parse(JSON.stringify(rep));pr.bid=C.runId;pendSave(C.user,ch,{rep:pr,args:{r:'home'},t:Date.now(),rid:C.newRid()});}catch(e){}}if(keep)return push(ch,snap,rep,null,null,true).catch(()=>{});return queue(()=>push(ch,snap,rep,null,null,false)).catch(()=>{});};
  // 送一個操作：同一個請求編號，網路斷掉或伺服器忙（沒有明確答案）就自動重送；伺服器保證只執行一次。
  //   重送幾次都沒有答案：背景每 5 秒用編號查結果（最多 2 分鐘），查到就把畫面校正成伺服器的資料。
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  const unsure=e=>!e||!e.status||e.status>=500||e.status===429;
  // 結果不明（送出後一直沒有明確答案）的操作：進入「待確認」狀態——
  //   不會換新的請求編號重做；背景一直用「同一個編號」重送，直到伺服器給明確答案（成功或拒絕）；待確認期間不接受新的操作，避免玩家重複操作。
  //   這個狀態存在瀏覽器裡，重新整理或重新登入後會接著確認。
  const POK=(u,ch)=>'l1spo@'+u+'@'+ch;
  // 待確認紀錄「每個角色各自一份」（帳號＋角色）：記憶體裡用 PM[key]、瀏覽器裡用 l1spo@帳號@角色；確認程序也是每個角色各自一個，互不清除、互不覆蓋
  const PM={},PBUSY=new Set();const PKEY=(u,ch)=>u+'@'+ch;
  Object.defineProperty(C,'pending',{get:()=>PM[PKEY(C.user,C.char)]||null,configurable:true});   // 目前角色的待確認（給畫面顯示用）
  C.onPend=null;
  const pendMsg=(st,m)=>{try{if(C.onPend)C.onPend(st,m);}catch(e){}};
  // 帳務操作鎖（2026-11-14 修正競態）：
  //   1) 操作一開始（送出之前）就把「這個操作＋請求編號」存進瀏覽器，並鎖住這個角色：重新整理、重新登入、切換角色後都會用同一個編號接著確認
  //   2) 操作在佇列裡真正要執行時再檢查一次：前面有操作進入待確認，就停止，不送出、不換新編號
  //   3) 伺服器給明確答案（成功、拒絕）才解鎖；結果不明就進入待確認，用原本的編號重送到有答案為止
  const pendErr=()=>new Err('上一個操作的結果還在確認中，請稍候再操作','pending',0);
  const lockedFor=(ch,u)=>!!PM[PKEY(u,ch)];
  const STORE_MSG='操作資料無法安全保存，請重新整理或清理瀏覽器空間後再試。';
  const storeErr=()=>new Err(STORE_MSG,'store_fail',0);
  // 存進瀏覽器：寫入後再讀回來比對，完全一樣才算成功（空間滿、被拒絕、讀不回來都算失敗）
  function recSave(ch,u,p){try{const v=JSON.stringify(p);si.call(localStorage,POK(u,ch),v);return localStorage.getItem(POK(u,ch))===v;}catch(e){return false;}}
  // 讀取：{ok:false}＝讀取失敗（不能確定有沒有待確認的操作）；{ok:true,v}＝讀到（v 可能是 null）
  function recRead(ch,u){try{const t=localStorage.getItem(POK(u,ch));return {ok:true,v:t?JSON.parse(t):null};}catch(e){return {ok:false,v:null};}}
  function recGet(ch,u){const r=recRead(ch,u);return r.v;}
  function recDel(ch,u,rid){try{const q=recGet(ch,u);if(q&&q.rid===rid)ri.call(localStorage,POK(u,ch));}catch(e){}}
  function pmDel(ch,u,rid){const k=PKEY(u,ch);if(PM[k]&&PM[k].rid===rid)delete PM[k];}
  async function opPush(ch,snap,rep,name,args,rid){
    const u=C.user,track=name!=='sync';
    if(track){   // 執行前再檢查：這個角色有待確認（或上次沒確認完）的操作 → 停止
      const rd=recRead(ch,u);if(!rd.ok){pendMsg('fail',STORE_MSG);throw storeErr();}   // 讀不到瀏覽器資料：不能確定，先不送
      if(lockedFor(ch,u)||rd.v){
        if(!lockedFor(ch,u)&&rd.v&&rd.v.rid!==rid){PM[PKEY(u,ch)]=Object.assign({ch},rd.v);pendLoop(ch,u);}
        const cur=PM[PKEY(u,ch)];if(!(cur&&cur.rid===rid))throw pendErr();
      }
    }
    const rec={rid,name,args,rep:rep?repOut(rep):null,t:Date.now()};
    if(track&&!recSave(ch,u,rec)){recDel(ch,u,rid);pendMsg('fail',STORE_MSG);throw storeErr();}   // 存不起來就不送出（也不換新編號重試）；只清掉自己這筆，別的紀錄不動
    const waits=[700,1500,3000,6000];
    for(let a=0;;a++){
      try{const j=await push(ch,a?{set:{},del:{}}:snap,rec.rep,name,args,false,name==='runEnd',rid);if(track){recDel(ch,u,rid);pmDel(ch,u,rid);}return j;}
      catch(e){
        if(!unsure(e)){if(track){recDel(ch,u,rid);pmDel(ch,u,rid);}throw e;}   // 伺服器明確拒絕：解鎖
        if(a>=waits.length){if(!track)throw e;goPending(ch,u,rec);throw new Err('網路不穩，這個操作的結果確認中，請稍候（不要重複操作）','unsure',0);}
        await sleep(waits[a]);
      }
    }
  }
  function goPending(ch,u,p){
    const k=PKEY(u,ch);if(PM[k]&&PM[k].rid!==p.rid)return;   // 這個角色已經有一個待確認的：保留原本那一個
    PM[k]=Object.assign({ch},p);   // 瀏覽器裡的紀錄在送出前就已經存好了
    pendMsg('wait','上一個操作的結果確認中…（確認前不能進行新的操作）');pendLoop(ch,u);
  }
  async function pendLoop(ch,u){   // 每個角色一個確認程序；切換角色時也繼續（同一個帳號），用的是那個角色自己的編號
    const k=PKEY(u,ch);if(PBUSY.has(k))return;PBUSY.add(k);let w=5000;
    try{
      while(PM[k]&&C.user===u){
        await sleep(w);w=Math.min(30000,w*2);
        if(!C.token||!PM[k])continue;
        const p=PM[k];
        try{const j=await queue(()=>push(ch,{set:{},del:{}},p.rep||null,p.name,p.args,false,true,p.rid));finishPend(ch,u,p.rid,true,'剛才的操作已經完成。');break;}   // 同一個編號：伺服器做過就回原本結果，沒做過就現在做（只會做一次）
        catch(e){if(e&&(e.status===400||e.status===404||e.status===409)){finishPend(ch,u,p.rid,false,'剛才的操作沒有成功：'+(e.message||''));break;}}   // 只有伺服器明確拒絕才結束；登入過期、網路、伺服器忙都繼續等
      }
    }finally{PBUSY.delete(k);if(PM[k]&&C.user===u)setTimeout(()=>pendLoop(ch,u),0);}
  }
  function finishPend(ch,u,rid,ok,msg){pmDel(ch,u,rid);recDel(ch,u,rid);pendMsg(ok?'ok':'fail',(ch!==C.char?'（'+ch+'）':'')+msg);}   // 只清掉「這個角色、這個編號」
  function resumePend(){   // 重新整理／登入後：接著確認上次沒確認完的操作
    if(C.mode!=='server'||!C.char||!C.user)return;
    const u=C.user,ch=C.char,k=PKEY(u,ch);const rd=recRead(ch,u);const p=rd.v;
    if(p&&p.rid&&p.name){if(!PM[k])PM[k]=Object.assign({ch},p);pendMsg('wait','上次的操作結果確認中…');pendLoop(ch,u);}
  }
  C.resumePend=resumePend;
  C.resync=()=>{if(C.mode!=='server'||!C.char)return Promise.resolve();const ch=C.char;return queue(()=>opPush(ch,{set:{},del:{}},null,'sync',{},C.newRid())).catch(()=>{});};
  C.op=(name,args)=>{try{window.__idleBump&&window.__idleBump();}catch(e){}if(C.mode!=='server'||!C.char)return Promise.reject(new Err('尚未連線','offline',0));if(lockedFor(C.char,C.user)&&name!=='sync')return Promise.reject(new Err('上一個操作的結果還在確認中，請稍候再操作','pending',0));const ch=C.char,snap=take();const rep=(name==='openChest'&&C.reportFn)?C.reportFn():null;   // 開寶箱：同一個請求先把剛撿到的箱子報給伺服器入帳，再開
    const rid=C.newRid();return queue(()=>opPush(ch,snap,rep,name,args,rid)).then(j=>(j&&j.result)||{});};
  C.act=(name,args)=>C.op(name,args).catch(e=>{try{if(window.addChat)window.addChat(e.message||'操作失敗','warn');}catch(_){}C.resync();return null;});   // 使用／丟棄／穿脫／上鎖：不擋畫面，失敗就提示並跟伺服器校正
  // ---- 出征結算保險（2026-11-14）：伺服器塞車時，最後一次結算請求逾時，出征就被結束了 → 剛撿到的東西伺服器沒記到，下次存檔被「修正」掉＝東西消失。
  //   現在：出征中的累計報告存在本機；結束出征時「最後報告＋結束」同一個請求送出；送失敗就留著，之後（回村、下次出征前、重新登入後）自動補送。
  //   伺服器結算是「累計數量比對」，同一份報告送兩次也只會算一次，不會變多。
  const PEK=(u,ch)=>'l1spe@'+u+'@'+ch;
  const pendSave=(u,ch,o)=>{try{si.call(localStorage,PEK(u,ch),JSON.stringify(o));}catch(e){}};
  const pendGet=(u,ch)=>{try{return JSON.parse(localStorage.getItem(PEK(u,ch))||'null');}catch(e){return null;}};
  const pendDel=(u,ch)=>{try{ri.call(localStorage,PEK(u,ch));}catch(e){}};
  C.inRun=false;let replaying=false;
  function sendEnd(u,ch,p){   // 送「最後報告＋結束出征」；成功或伺服器明確拒收才刪掉本機留底
    if(!p||!p.rep)return Promise.resolve(null);
    return queue(()=>push(ch,{set:{},del:{}},p.rep,'runEnd',p.args||{r:'home'},false,true,p.rid||C.newRid())).then(j=>{const q=pendGet(u,ch);if(q&&q.t===p.t)pendDel(u,ch);return j;},e=>{if(e&&(e.status===400||e.status===404)){const q=pendGet(u,ch);if(q&&q.t===p.t)pendDel(u,ch);}return null;});
  }
  function replayEnd(){   // 有沒送成功的出征結算：補送（不在出征中才送）
    if(replaying||C.inRun||C.mode!=='server'||!C.char||!C.token||!C.user)return Promise.resolve();
    const u=C.user,ch=C.char,p=pendGet(u,ch);if(!p)return Promise.resolve();
    replaying=true;return sendEnd(u,ch,p).then(()=>{replaying=false;},()=>{replaying=false;});
  }
  setInterval(()=>{try{replayEnd();}catch(e){}},15000);
  C.runStart=(ev,doll)=>{if(C.mode!=='server'||!C.char)return;{const u0=C.user,c0=C.char,p0=pendGet(u0,c0);if(p0){pendDel(u0,c0);sendEnd(u0,c0,p0);}}C.inRun=true;C.runId='';C.repSeq=0;const ch=C.char,snap=take(),a={};if(ev)a.ev=1;if(doll)a.doll=1;C.runP=queue(()=>opPush(ch,snap,null,'runStart',a,C.newRid())).then(j=>{const r=(j&&j.result)||null;if(r&&r.run)C.runId=r.run;try{if(C.onRun)C.onRun(r);}catch(e){}},()=>{try{if(C.onRun)C.onRun(null);}catch(e){}}).then(()=>{C.runP=null;});};
  C.runEnd=(why,sv,rep)=>{C.inRun=false;if(C.mode!=='server'||!C.char)return Promise.resolve();const u=C.user,ch=C.char,snap=take(),args=sv>0?{r:String(why||''),sv:Math.round(sv)}:{r:String(why||'')};
    if(!rep){const q=pendGet(u,ch);if(q&&q.rep)rep=q.rep;}
    const fin=rep?repOut(rep):null,p=fin?{rep:fin,args,t:Date.now(),rid:C.newRid()}:null;if(p)pendSave(u,ch,p);
    return queue(()=>opPush(ch,snap,fin,'runEnd',args,p?p.rid:C.newRid())).then(j=>{const q=pendGet(u,ch);if(p&&q&&q.t===p.t)pendDel(u,ch);return j;},e=>{
      if(C.char===ch){for(const k in snap.set)if(!(k in C.pend.set))C.pend.set[k]=snap.set[k];for(const k in snap.del)if(!(k in C.pend.set))C.pend.del[k]=1;if(Object.keys(snap.set).length||Object.keys(snap.del).length)sched();}
      if(p&&e&&(e.status===400||e.status===404)){const q=pendGet(u,ch);if(q&&q.t===p.t)pendDel(u,ch);}
    });};

  // ---- GM：每 30 秒問一次有沒有待領取的東西、公告（很輕量；有東西才做一次完整同步）----
  C.onGm=null;C.onAnn=null;C.onKick=null;C.infoFn=null;C.frameFn=null;C.evSvFn=null;C.onEv=null;C.onCnt=null;let watching=false;
  async function pollOnce(){
    let sv=-1;try{if(C.evSvFn)sv=C.evSvFn();}catch(e){}   // 在無限刷怪塔限時活動裡：回報「我還活著、撐了幾秒」；分頁在背景也要回報，不然會被當成已經死亡
    if(C.mode!=='server'||!C.char||!C.token||(document.visibilityState==='hidden'&&!(sv>=0)))return;
    const ch=C.char,ak='l1s_ann@'+C.user;let seen=-1;try{const v=localStorage.getItem(ak);if(v!==null)seen=parseInt(v,10);}catch(e){}
    let inf='';try{if(C.infoFn)inf=encodeURIComponent(JSON.stringify(C.infoFn()));}catch(e){}
    let j;try{j=await req('GET','/api/chars/'+encodeURIComponent(ch)+'/poll?ann='+seen+'&i='+inf+(sv>=0?'&sv='+sv:''));}catch(e){return;}
    if(C.char!==ch)return;
    try{si.call(localStorage,ak,String(j.annMax));}catch(e){}
    if(j.ann&&j.ann.length&&C.onAnn){try{C.onAnn(j.ann);}catch(e){console.warn(e);}}
    try{if(C.onEv)C.onEv(j.ev||null);}catch(e){}
    try{if(j.cnt&&C.onCnt)C.onCnt(j.cnt);}catch(e){}
    if(j.watch&&!watching&&C.frameFn)startWatch(ch);
    if(j.pending>0){const snap=take(),rep=C.reportFn?C.reportFn():null;try{await queue(()=>push(ch,snap,rep,'poll',{},false));}catch(e){}}
  }
  // GM 在觀看時：每 2 秒傳一張縮小的戰鬥畫面（GM 離開後伺服器會回報不用再傳）
  async function startWatch(ch){
    watching=true;
    try{
      while(C.char===ch&&C.token){
        let img=null;try{if(document.visibilityState!=='hidden')img=C.frameFn();}catch(e){}
        if(img){let j;try{j=await req('POST','/api/chars/'+encodeURIComponent(ch)+'/frame',{img});}catch(e){break;}if(!j.watch)break;}
        await new Promise(r=>setTimeout(r,2000));
      }
    }finally{watching=false;}
  }
  setInterval(pollOnce,60000);setTimeout(pollOnce,4000);
  window.addEventListener('pagehide',()=>{C.flush(true);});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')C.flush(true);});
})();
