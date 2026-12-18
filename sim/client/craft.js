// 通用遞迴製作引擎：不認識任何 NPC、不碰畫面、不碰背包物件。
// 配方資料（craftdb.js）和介面（game.js 的娜魯帕視窗）都跟它分開；以後加奇岩、海音、歐瑞，只要多一份資料。
// plan(db,outId,qty,have)：把成品一路展開成「最底層基礎材料」總需求，並優先使用玩家已有的中間材料。
(function(root){
  'use strict';
  const CE={};
  CE.index=function(db){
    const by=new Map();
    for(const r of db.recipes){if(!by.has(r.out))by.set(r.out,r);}
    return by;
  };
  // 檢查整份資料：循環配方、數量不是正整數、材料指向不存在的道具
  CE.validate=function(db,known){
    const errs=[],by=CE.index(db);
    for(const r of db.recipes){
      if(!(r.yield>=1)||Math.floor(r.yield)!==r.yield)errs.push('產出數量不是正整數：'+r.outName);
      if(!r.inputs.length)errs.push('沒有材料：'+r.outName);
      for(const [id,n] of r.inputs){
        if(!(n>=1)||Math.floor(n)!==n)errs.push('材料數量不是正整數：'+r.outName+' ← '+id);
        if(known&&!known(id))errs.push('材料道具不存在：'+r.outName+' ← '+id);
      }
      if(known&&!known(r.out))errs.push('成品道具不存在：'+r.outName);
    }
    const st=new Map();
    const dfs=(id,path)=>{
      if(st.get(id)===2)return;
      if(st.get(id)===1){errs.push('配方循環：'+path.concat(id).join(' → '));return;}
      st.set(id,1);const r=by.get(id);
      if(r)for(const [c] of r.inputs)dfs(c,path.concat(id));
      st.set(id,2);
    };
    for(const id of by.keys())dfs(id,[]);
    return errs;
  };
  // have：id → 玩家可用的數量（已排除裝備中、上鎖、強化過的）
  CE.plan=function(db,outId,qty,have){
    qty=qty||1;
    const by=CE.index(db),root=by.get(outId);
    if(!root)return {ok:false,error:'沒有這個配方'};
    // 1. 以成品為起點做拓樸排序（父先於子）；遇到循環就停下
    const order=[],st=new Map();let cyc=null;
    const dfs=(id,path)=>{
      if(cyc)return;
      if(st.get(id)===2)return;
      if(st.get(id)===1){cyc=path.concat(id);return;}
      st.set(id,1);const r=by.get(id);
      if(r)for(const [c] of r.inputs)dfs(c,path.concat(id));
      st.set(id,2);order.push(id);
    };
    dfs(outId,[]);
    if(cyc)return {ok:false,error:'配方循環',cycle:cyc};
    order.reverse();
    // 2. 由上往下算需求量；中間材料先用掉玩家手上已有的，不夠才加工
    const need=new Map([[outId,qty]]),avail=new Map(),steps=[],useHeld=[],base=[];
    const av=id=>{if(!avail.has(id))avail.set(id,Math.max(0,have(id)|0));return avail.get(id);};
    for(const id of order){
      const want=need.get(id)||0;if(want<=0)continue;
      const r=by.get(id);
      if(!r){base.push({id,need:want,have:av(id)});continue;}
      let left=want;
      if(id!==outId){const k=Math.min(av(id),left);if(k>0){avail.set(id,av(id)-k);useHeld.push({id,n:k});left-=k;}}
      if(left>0){
        const times=Math.ceil(left/r.yield);
        steps.push({id,times,made:times*r.yield,surplus:times*r.yield-left,recipe:r});
        for(const [c,n] of r.inputs)need.set(c,(need.get(c)||0)+n*times);
      }
    }
    // 3. 基礎材料：需求、持有、缺少
    for(const b of base)b.short=Math.max(0,b.need-b.have);
    const missing=base.filter(b=>b.short>0);
    // 實際要從背包扣的東西 = 基礎材料 + 直接拿來用的中間材料
    const consume=new Map();
    for(const b of base)consume.set(b.id,(consume.get(b.id)||0)+b.need);
    for(const u of useHeld)consume.set(u.id,(consume.get(u.id)||0)+u.n);
    return {ok:missing.length===0,outId,qty,yield:root.yield,gives:root.yield*qty,base,useHeld,steps,missing,consume};
  };
  root.CraftEngine=CE;
  if(typeof module!=='undefined'&&module.exports)module.exports=CE;
})(typeof window!=='undefined'?window:globalThis);

// ---- 把製作資料接進遊戲：只補遊戲目前沒有的道具、沒有的職業使用限制；已有的一律不覆蓋 ----
(function(){
  if(typeof window==='undefined'||!window.CRAFTDB)return;
  const db=window.CRAFTDB;
  try{
    if(typeof ITEMS!=='undefined')for(const k in db.addItems){if(!ITEMS[k])ITEMS[k]=db.addItems[k];}
    if(typeof ITEMUSE!=='undefined')for(const k in db.addUse){if(!ITEMUSE[k])ITEMUSE[k]=db.addUse[k];}
  }catch(e){console.warn('craft install',e);}
})();
