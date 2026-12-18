// ===== 升級選項設定（第一階段）：基本強化、武器專屬強化、職業技能池分離 =====
// 所有數值都放在這個檔案，改這裡就能調整，不用動 game.js。
const LU=(function(){
  // 資料庫 weapon.type → 強化分組（單手弓併入弓、雙手鈍器併入鈍器）
  const WG={sword:'sword',tohandsword:'tohandsword',dagger:'dagger',singlespear:'singlespear',spear:'spear',staff:'staff',tohandstaff:'tohandstaff',blunt:'blunt',tohandblunt:'blunt',bow:'bow',singlebow:'bow',claw:'claw',edoryu:'edoryu',gauntlet:'gauntlet',chainsword:'chainsword',kiringku:'kiringku'};
  // 武器專屬強化。per＝每級增加的量；max＝上限。
  //  dmg 傷害 +%　rate 攻擊速度 +%　range 攻擊距離 +%　pierce 每級多穿透幾隻　splash 命中後波及半徑（像素，波及傷害為 50%）
  //  critCh 暴擊機率　critMul 暴擊倍率（基礎 + 每級）
  const WENH={
    sword:      {name:'劍術強化',  tag:'劍',     max:5,per:{dmg:.20}},
    tohandsword:{name:'重擊強化',  tag:'雙手劍', max:5,per:{dmg:.25}},
    dagger:     {name:'疾刃強化',  tag:'匕首',   max:5,per:{rate:.12}},
    singlespear:{name:'穿刺強化',  tag:'單手矛', max:5,per:{dmg:.20,pierce:.2}},
    spear:      {name:'長槍強化',  tag:'長矛',   max:5,per:{range:.15,pierce:.5}},
    staff:      {name:'魔杖強化',  tag:'法杖',   max:5,per:{dmg:.20}},
    tohandstaff:{name:'大法杖強化',tag:'雙手法杖',max:5,per:{dmg:.15,splash:14}},
    blunt:      {name:'震擊強化',  tag:'鈍器',   max:5,per:{dmg:.15,splash:12}},
    bow:        {name:'神射強化',  tag:'弓',     max:5,per:{dmg:.20,range:.10}},
    claw:       {name:'暴擊強化',  tag:'鋼爪',   max:5,per:{},critCh:.15,critMul:[1.4,.25]},
    edoryu:     {name:'連擊強化',  tag:'雙刀',   max:5,per:{rate:.15}},
    gauntlet:   {name:'拳擊強化',  tag:'鐵手甲', max:5,per:{rate:.10,dmg:.10,splash:8}},
    chainsword: {name:'鎖鏈強化',  tag:'鎖鏈劍', max:5,per:{range:.12,pierce:.5,splash:10}},
    kiringku:   {name:'精神強化',  tag:'奇古獸', max:5,per:{dmg:.20,pierce:.5,splash:8}},
  };
  const ID={dmg:1,rate:1,range:1,pierce:0,splash:0,critCh:0,critMul:1};
  function wgroup(type){return WG[type]||null;}
  // 目前裝備的武器帶來的加成（換武器就換一組）
  function wmul(ups,type){
    const g=WG[type],c=g&&WENH[g];if(!c)return ID;
    const r=(ups&&ups['w_'+g])||0;if(!r)return ID;
    const p=c.per||{};
    return {dmg:1+(p.dmg||0)*r,rate:1+(p.rate||0)*r,range:1+(p.range||0)*r,pierce:Math.floor((p.pierce||0)*r),splash:p.splash?(22+p.splash*r):0,
      critCh:c.critCh||0,critMul:c.critMul?(c.critMul[0]+c.critMul[1]*r):1};
  }
  function wdesc(g,r){   // 升到 r 級的說明
    const c=WENH[g],p=c.per,o=[];
    if(g==='staff'||g==='tohandstaff'){if(p.dmg)o.push('魔法技能傷害 +'+Math.round(p.dmg*r*100)+'%');if(p.splash)o.push('範圍魔法的範圍 +'+Math.round(p.splash*r)+' 像素');return '裝備'+c.tag+'時：'+o.join('，');}
    if(p.dmg)o.push('普攻與技能傷害 +'+Math.round(p.dmg*r*100)+'%');
    if(p.rate)o.push('攻擊速度與技能冷卻速度 +'+Math.round(p.rate*r*100)+'%');
    if(p.range)o.push('攻擊距離與技能範圍 +'+Math.round(p.range*r*100)+'%');
    if(p.pierce)o.push('多穿透 '+Math.floor(p.pierce*r)+' 隻');
    if(p.splash)o.push('命中後波及半徑 '+Math.round(22+p.splash*r)+'（50% 傷害）');
    if(c.critCh)o.push('暴擊機率 '+Math.round(c.critCh*100)+'%，暴擊倍率 ×'+(c.critMul[0]+c.critMul[1]*r).toFixed(2));
    return '裝備'+c.tag+'時：'+o.join('，');
  }
  // 各職業的專屬技能池（第二階段起逐一加入；妖精沿用原本的被動＋魔法）
  const POOL={elf:{legacy:true},royal:{},knight:{},mage:{},darkelf:{},dk:{},ill:{}};
  // 通用基本強化（全職業；ids 是 game.js 內既有的被動編號）
  const GEN_PASS=[151,158];   // 大地防護、生命之泉
  const MPR={name:'護盾之泉',max:5,desc:r=>'每秒恢復護盾 +'+(0.5*r).toFixed(1)};
  const W_RARE={basic:3,weapon:3,passive:2,active:2,form:1};   // 抽選權重
  // 依權重不重複地抽 n 個
  function draw(pool,n){
    const out=[],a=pool.slice();
    while(out.length<n&&a.length){
      let t=0;for(const u of a)t+=u.wt||1;
      let x=Math.random()*t,i=0;for(;i<a.length;i++){x-=a[i].wt||1;if(x<=0)break;}
      i=Math.min(i,a.length-1);out.push(a.splice(i,1)[0]);
    }
    return out;
  }
  return {WG,WENH,wgroup,wmul,wdesc,POOL,GEN_PASS,MPR,W_RARE,draw};
})();
