// ===== 天堂舊版開始畫面（640×480 年代，繁中字）：登入 → 選角色 → 創角色 =====
// 網址加 ?ui=new 可改回新版（韓文）介面
if (/[?&]ui=new/.test(location.search)) { document.write('<script src="lg_new.js"><\/script>'); }
else (function () {
  const GH_ASSETS = 'https://accer0901.github.io/QKQK/assets/';
  const A = GH_ASSETS + 'old/';
  const A2 = 'assets/login/';
  const GH_RESKIN_SET = new Set(['3476h1', '3221h1', '20019k1', '20014b1', '20004k1', '20009r1', '15079k1', '13721k1', '13731p1', '13733g1']);
  function skinMode() { try { return localStorage.getItem('l1s_skin') === 'new' ? 'new' : 'classic'; } catch (e) { return 'classic'; } }
  function setSkinMode(m) {
    const v = m === 'classic' ? 'classic' : 'new';
    try { localStorage.setItem('l1s_skin', v); } catch (e) { }
    try { document.documentElement.dataset.skin = v; } catch (e) { }
  }
  try { document.documentElement.dataset.skin = skinMode(); window.__l1sSkinMode = skinMode; window.__l1sSetSkin = setSkinMode; } catch (e) { }
  const BASE = { str: 8, dex: 12, con: 12, wis: 12, cha: 9, int: 12 }, BONUS = 10, MAXS = 18;
  const SL = [['str', '力量'], ['dex', '敏捷'], ['con', '體質'], ['wis', '精神'], ['cha', '魅力'], ['int', '智力']];
  // [職業名, 圖示, 選中圖示, 可玩, 代號, 站姿圖(男,女), 初始能力值, 可分配點數]
  const B1 = (a, b, c, d, e, f) => ({ str: a, dex: b, con: c, wis: d, cha: e, int: f });
  const CLS = [['王族', 107, 108, 1, 'royal', [139, 164], B1(13, 10, 10, 11, 13, 10), 8], ['騎士', 111, 112, 1, 'knight', [214, 239], B1(16, 12, 14, 9, 12, 8), 4], ['妖精', 109, 110, 1, 'elf', [333, 189], B1(11, 12, 12, 12, 9, 12), 7], ['法師', 113, 114, 1, 'mage', [363, 622], B1(8, 7, 12, 12, 8, 12), 16], ['黑暗妖精', 804, 805, 1, 'darkelf', [830, 855], B1(12, 15, 8, 10, 9, 11), 10], ['龍騎士', '7138c', '7139c', 1, 'dk', null, B1(13, 11, 14, 12, 8, 11), 6], ['幻術師', '7140c', '7141c', 1, 'ill', null, B1(11, 10, 12, 12, 8, 12), 10], ['戰士', '7707c', '7708c', 0, 'warrior', null, B1(16, 12, 14, 9, 12, 8), 4]];
  const CBYKEY = {}; CLS.forEach(c => CBYKEY[c[4]] = c);
  const INTRO = {
    '王族': ['領導血盟的統率者。\n近戰能力出色，並能以威望號召同伴，是團隊中的指揮官。', '可用武器：弓、單手弓、劍、雙手劍、匕首、單手矛、長矛、法杖、雙手法杖、單手鈍器、雙手鈍器'],
    '騎士': ['身穿重甲的近戰戰士。\n擁有最高的生命與防禦，擅長正面抵擋敵人的攻擊。', '可用武器：弓、單手弓、劍、雙手劍、匕首、單手矛、長矛、法杖、單手鈍器、雙手鈍器'],
    '妖精': ['生活在妖精森林的種族，是天生的弓箭手。\n擅長以弓箭從遠處攻擊敵人，並能學習精靈魔法，施展屬性魔法與輔助魔法。\n體力與防禦較低，要靠距離與魔法保護自己。', '可用武器：弓、單手弓、劍、雙手劍、匕首、單手矛、長矛、法杖、單手鈍器、雙手鈍器\n魔法：精靈魔法'],
    '法師': ['精通魔法的智者。\n護盾與魔法傷害出眾，但生命與防禦較低。', '可用武器：弓、單手弓、劍、匕首、單手矛、長矛、法杖、雙手法杖、單手鈍器'],
    '黑暗妖精': ['潛伏在暗處的妖精一族（V187～V241 同步＋保留突襲破控）。\n普攻扇形 5 發高倍率影刃、基礎移動速度 ×2、早期等級減傷、擊殺緩回生命。\n單機保留強化：暗影突襲（被控制滿 1.5 秒自動破控突進，並解除所有異常狀態）。', '可用武器：弓、單手弓、匕首、雙刀、鋼爪等\n武器強化：連擊強化（雙刀）、暴擊強化（鋼爪）'],
    '龍騎士': ['能借用龍之力量的戰士（V200～V241 官方實裝）。\n揮舞 150px 鎖鏈劍橫掃身邊一整圈（鞭梢 1.6× 高傷），累積龍怒進入「龍之覺醒」，共 28 張專屬技能卡（三龍覺醒分支、奪命之雷、屠宰者等）。', '可用武器：劍、雙手劍、鈍器、鎖鏈劍（招式一律為鎖鏈劍橫掃）\n武器強化：鎖鏈強化（距離／貫穿／波及）'],
    '幻術師': ['運用幻術與記憶魔法的職業（V200～V241 官方實裝）。\n本體發射 330px 魔法彈「標記」敵人並擴散，共 28 張專屬技能卡：召喚幻影歐吉／巫妖／鑽石高崙／化身／鏡像，搭配 4 種立方結界與心靈破壞引爆標記。', '可用武器：法杖、雙手法杖、鈍器、奇古獸（近戰時皆發射魔法彈）\n武器強化：精神強化（奇古獸）、魔杖／大法杖強化'],
    '戰士': ['以力量為主的近戰職業。\n擅長揮舞巨大的武器，攻擊力出眾。', '目前還不能玩。']
  };
  const CLS_INFO = {
    royal: {
      excl: [
        ['皇家護衛（主動，上限 2）', '召喚槍兵傭兵共 2～3 名，近戰突刺替你擋怪', ['r_spear']],
        ['軍團擴編（主動，上限 2）', '召喚弓箭手傭兵共 2～3 名，遠距離射擊', ['r_archer']],
        ['藍色鯊魚（主動，上限 2）', '召喚精銳傭兵 1～2 名（血量×2.6、傷害×2.1）', ['r_shark']],
        ['聖堂武士（主動，上限 3）', '召喚 1～2 名菁英傭兵，揮出貫穿一整排怪的劍氣', ['r_templar']],
        ['皇家號令 / 激勵士氣（被動，各上限 5）', '全體傭兵攻速 +15%/級、傷害 +20%/級（弓手多矢貫穿）', ['r_order', 'r_morale']],
        ['戰場統御 / 精準指揮（被動，各上限 5）', '全體傭兵生命 +25%/級並回復、攻擊機率 2× 暴擊', ['r_cmd', 'r_aim']],
        ['1～3 階共享魔法（上限 5）', '光箭、冰箭、風刃、火箭、地獄之牙、極光雷電、寒冰氣息；可抽「施法速度」', ['mg_4', 'mg_6', 'mg_7', 'mg_15', 'mg_16', 'mg_17', 'mg_22']]
      ],
      grow: 'HP 上限 2800 / MP 上限 1000（永久 Lv50）；初始近戰／傭兵指揮均衡，每升 2 戰局等 SP +1（上限 +6）。'
    },
    knight: {
      excl: [
        ['劍氣／數量／貫穿（普攻系）', '解鎖遠程扇形劍氣（最高 5 發、可貫穿），打王貼臉可吃多發', ['k_stun', 'k_wnum', 'k_wpier']],
        ['紫色地獄火 / 地裂術 / 劍氣風暴（主動）', '近身擊退地獄火、砸向怪堆定身地裂、8 方向劍氣風暴', ['k_shield', 'k_quake', 'k_storm']],
        ['破甲劍氣 / 衝擊劍氣（被動）', '劍氣命中有 3 秒增傷破甲、機率暈眩（對王無效）', ['k_break', 'k_wstun']],
        ['尖刺盔甲 / 堅固防護 / 堅固防禦（被動）', '反彈近戰傷害、機率擋下遠/魔攻、常駐百分比減傷', ['k_spike', 'k_solid', 'k_guard']],
        ['騎士的意志 / 魔王殺手 / 嗜血（被動）', '擊殺回最大生命、對首領增傷減傷、攻擊吸血 1%～5%', ['k_will', 'k_slayer', 'k_blood']],
        ['生存危機／死裡逃生（特殊被動）', '升級半血必出保命回血卡；騎士疾風步額外 +15% 攻速；補血球 3 級（20/30/50）', ['k_crisis', 'k_revive']]
      ],
      grow: '起始近戰傷害固定 +25；HP 上限 3200 / MP 上限 800（全職最高血量成長），每升 2 戰局等 SP +1（上限 +6）。'
    },
    elf: {
      excl: [
        ['武器限制與核心強化（弓專屬）', '精靈弓手限用弓類武器；專屬卡池：強力箭矢(+25%)、疾風步(上限8級：移速+10%/攻速+18%)、遠射(+18%)', ['cw_bow', 'c_dmg', 'c_speed', 'c_range']],
        ['多重矢（被動，上限 4）', '一次射出額外箭矢（最多 +4 支）', ['c_132']],
        ['風之神射（被動，上限 6）', '箭矢貫穿 +1～6 隻怪物', ['c_149']],
        ['暴風神射（被動，上限 5）', '遠距離傷害 +3/級；並可搭配元素箭／屬性精靈系統', ['c_166']],
        ['1～6 階共享魔法（上限 5）', '隨戰局等級解鎖 1～6 階攻擊／緩速魔法（不含 29/30/34/38）', ['mg_4', 'mg_15', 'mg_25']]
      ],
      grow: 'HP 上限 2400 / MP 上限 1600；敏捷提供額外遠攻/遠命與防禦，每升 2 戰局等 SP +1（上限 +6）。'
    },
    mage: {
      excl: [
        ['自動純施法輸出（無普攻揮擊）', '專靠 1～10 階魔法自動施放清怪；慎重藥水同時提升施法速度', ['mg_4', 'mg_15', 'mg_25']],
        ['1～10 階完全魔法池（上限 5）', '含火箭、寒冰、火球、電弧(+50%)、冰錐(+50%)、龍捲風、火風暴、流星雨（多顆大範圍）、究極光裂術(+300%)', ['mg_34', 'mg_38', 'mg_53', 'mg_70', 'mg_74', 'mg_77']],
        ['施法速度（主動系通用，上限 8）', '每次選擇縮短所有魔法冷卻 15%', ['c_cast']],
        ['法杖武器強化（魔杖／大法杖）', '直接放大魔法技能傷害（+15%～+20%/級）與範圍魔法半徑（大法杖）', ['cw_staff', 'cw_tohandstaff']]
      ],
      grow: 'HP 上限 2000 / MP 上限 2400（全職最高護盾／MP 成長）；高智力大幅放大魔法係數與暴擊，每升 2 戰局等 SP +1（上限 +6）。'
    },
    darkelf: {
      excl: [
        ['影刃連斬 / 影刃範圍 / 雙重破壞 / 燃燒鬥志（V187）', '普攻固定扇形 5 發影刃（基本倍率 3.75×），可擴增扇形距離與連斬數量（最高 10 隻）及 1.5× 爆擊倍率', ['de_wide', 'de_chain', 'ck_double', 'de_burn']],
        ['暗夜毒牙 / 附加劇毒 / 毒霧爆發（毒素系）', '普攻疊加最多 3 層劇毒，毒霧爆發引爆周圍毒素並對中毒目標造成額外傷害', ['de_fang', 'de_venom', 'de_cloud']],
        ['破壞盔甲 / 暗黑盲咒 / 暗影閃避（控場與破防）', '周圍敵人受傷加深、機率昏睡周圍怪物，以及閃避敵人攻擊', ['de_break', 'de_blind', 'ck_dodge']],
        ['暗影突襲（主動，上限 5）【單機保留強化】', '移動中前方有怪或遭石化／定身／緩速控制滿 1.5 秒自動突進（發動破控並解除所有異常，突進中減傷），沿途造成範圍高傷', ['ck_dash']],
        ['會心一擊 / 暗影分身 / 暗隱術（金色大招）', '連續 6 刀斬過全畫面並觸發斷頭殘影（低血最高 3 倍）、暗影分身繞身加速轉砍、危機隱身並強化普攻暴擊', ['de_final', 'de_clone', 'de_hide']],
        ['聖結界 / 嗜血（防禦續戰）', '受擊自動展開結界擋下 90% 傷害；造成傷害時依嗜血等級吸血 1%～5%', ['ck_holy', 'ck_blood']]
      ],
      grow: '【V187～V241 同步＋單機保留突襲破控】移動速度 2×、前期等級減傷與擊殺緩回、專屬狀態減傷；暗影突襲保留 1.5 秒破控解異常。HP 上限 2400 / MP 上限 1200，每升 2 戰局等 SP +1（上限 +6）。'
    },
    dk: {
      excl: [
        ['鎖鏈劍橫掃 / 鞭梢 / 回鞭 / 龍怒覺醒（V200 官方實裝）', '以自己為圓心橫掃 150px（鞭梢外緣 1.6× 傷害＋燃燒擊砍），滿 100 龍怒進入 7 秒「龍之覺醒」', ['dk_len', 'dk_tip', 'dk_back', 'dk_rage']],
        ['燃燒擊砍 / 護衛毀滅 / 血之渴望 / 衝擊之膚（綠卡）', '鞭梢點燃怪物、目標受傷加深、損血換超高攻速、受擊反震周圍', ['dk_burn', 'dk_brk', 'dk_lust', 'dk_shock']],
        ['岩漿噴吐 / 寒冰噴吐 / 奪命之雷 / 屠宰者 / 驚悚死神（藍卡）', '錐形高傷噴吐、鎖鏈拉怪暈眩、連抽三圈毀滅斬、貼身嚇退並暈眩', ['dk_magma', 'dk_frost', 'dk_grab', 'dk_foe', 'dk_horror']],
        ['覺醒三分支：安塔瑞斯 / 法利昂 / 巴拉卡斯（金卡擇一）', '覺醒時觸發範圍地裂震擊、水流漩渦聚怪，或周身灼熱火環', ['dk_anta', 'dk_fafu', 'dk_vala']],
        ['龍之怒吼 / 龍之護鎧 / 致命身軀（被動與終結）', '覺醒結束引爆全屏怒吼、減傷護鎧、殘血擴大攻擊半徑，全職業被動共 28 張卡', ['dk_roar', 'dk_skin', 'dk_mortal']]
      ],
      grow: '【V200～V241 官方同步】150px 鎖鏈劍橫掃＋龍怒覺醒體系（無原單機 3×／無限吸取／每秒解控）；龍血／鱗甲提供額外 HP 與防禦成長。HP 上限 2600 / MP 上限 1200，每升 2 戰局等 SP +1（上限 +6）。'
    },
    ill: {
      excl: [
        ['魔法彈標記 / 專注 / 精神強化（V200 官方實裝）', '本體 330px 發射單體魔彈並擴散標記（標記目標受幻影／立方增傷），專注每 4 下追加多發鎖敵', ['il_bolt', 'il_focus', 'il_mark']],
        ['幻影召換體系：歐吉 / 巫妖 / 鑽石高崙 / 化身 / 鏡像', '歐吉吸怪坦傷、巫妖遠程轟炸、鑽石高崙護主減傷＋震暈、化身同步發射魔彈、受擊留鏡像反爆', ['il_ogre', 'il_lich', 'il_golem', 'il_avatar', 'il_mirror']],
        ['四元素立方：燃燒 / 地裂 / 衝擊 / 和諧（結界）', '在怪堆或腳下布陣燃燒、緩速地裂、定時震暈衝擊，與和諧結界回血減傷並強化幻影', ['il_cfire', 'il_cquake', 'il_cshock', 'il_charm']],
        ['心靈破壞 / 混亂 / 恐慌 / 疼痛的歡愉 / 幻影獻祭', '引爆全場標記、恐慌震退周圍怪物、幻影被擊反傷與歐吉獻祭連環爆，全職業共 28 張卡', ['il_mind', 'il_conf', 'il_panic', 'il_pain', 'il_sac']]
      ],
      grow: '【V200～V241 官方同步】智力／魔攻雙係數核心＋召喚物與立方陣地輸出；奇古獸「精神強化」回歸武器專屬 5 級強化。HP 上限 2200 / MP 上限 2200，每升 2 戰局等 SP +1（上限 +6）。'
    }
  };
  const GEN_CARDS = [
    ['疾風步（基本強化，上限 5／妖精 8）', '移動速度 +10%/級（騎士額外 +15% 攻速、妖精額外 +18% 攻速）', ['c_speed']],
    ['強健體魄（基本強化，上限 8）', '最大生命 +30 並立刻回復 30 HP', ['c_hp']],
    ['拾取範圍（基本強化，上限 5）', '經驗寶石吸取範圍 +45%/級', ['c_magnet']],
    ['強化補血球（基本強化，上限 10）', '補血球回復 +1/級（共 6～15；騎士專屬 3 級 20/30/50）', ['c_orb']],
    ['大地防護（基本強化，上限 3；妖精除外）', '防禦 AC -5/級（總計最多 AC -15）', ['c_151']],
    ['生命之泉（基本強化，上限 5）', '每秒回復最大生命的 0.5%/級', ['c_158']],
    ['護盾之泉（基本強化，上限 5）', '每秒回復護盾 +0.5/級', ['c_mpr']],
    ['施法速度（條件通用，上限 8）', '僅王族／法師／幻術師出現；縮短魔法冷卻 15%/級（幻術師直接加快 6 發魔法彈施放速度）', ['c_cast']],
    ['武器專屬強化（14 類武器，各上限 5）', '依身上拿的武器出現（劍/雙手劍/匕首/矛/法杖/鈍器/弓/鋼爪/雙刀/鐵手甲/鎖鏈劍/奇古獸）', ['cw_sword', 'cw_tohandsword', 'cw_dagger', 'cw_bow', 'cw_staff', 'cw_edoryu', 'cw_claw', 'cw_chainsword', 'cw_kiringku']],
    ['怪物／圖鑑變身卡（升級卡片）', '白／綠／藍怪物變身與各職業對應紅／紫／金圖鑑卡，提供移速、攻速、擴散與技能傷害加成', ['c_164']]
  ];
  let infoTab = 'all';
  const SW = 640, SH = 520;
  let MALE = null; try { MALE = { gfx: DATA.player.gfx, shadow: DATA.player.shadow, acts: DATA.player.acts }; } catch (e) { }

  const css = document.createElement('style');
  css.textContent = `
#lg{position:fixed;inset:0;background:#000;z-index:60;overflow:hidden;user-select:none;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif}
#lgS{position:absolute;left:50%;top:50%;width:${SW}px;height:${SH}px;margin:-${SH / 2}px 0 0 -${SW / 2}px;background:#000;overflow:hidden}
#lg .lgi{position:absolute;display:block;-webkit-user-drag:none}
#lg .lgb{cursor:pointer}
#lg .lgt{position:absolute;color:#f1e3b8;font-size:12px;line-height:17px;text-shadow:1px 1px 0 #000,-1px 1px 0 #000,1px -1px 0 #000,-1px -1px 0 #000;white-space:nowrap;pointer-events:none}
#lg .lgin{position:absolute;background:transparent;border:0;border-bottom:1px solid #8a7a5080;outline:0;color:#f4e9c8;font:13px "Noto Sans TC","Microsoft JhengHei",sans-serif;padding:0 3px;box-sizing:border-box}
#lg .lgdim{position:absolute;left:0;top:0;width:${SW}px;height:${SH}px;background:rgba(0,0,0,.55)}
#lg .lgml{position:absolute;color:#3a2a14;font-size:13px;line-height:21px;text-align:center;display:flex;align-items:center;justify-content:center;white-space:pre-line}
#lg canvas{position:absolute;image-rendering:pixelated;pointer-events:none}
#lg .lgst{position:absolute;color:#f1e3b8;font-size:12px;text-align:center;width:24px;line-height:16px;text-shadow:1px 1px 0 #000}
#lg .lgsl{position:absolute;width:132px;height:292px;cursor:pointer}
#lgFSc input::placeholder{color:#9a8858;opacity:1}
#lgFSc input:-webkit-autofill,#lgFSc input:-webkit-autofill:hover,#lgFSc input:-webkit-autofill:focus,#lgFSc input:-webkit-autofill:active{-webkit-text-fill-color:#f4e9c8!important;-webkit-box-shadow:0 0 0 2000px transparent inset!important;box-shadow:0 0 0 2000px transparent inset!important;transition:background-color 9999999s ease-in-out 0s;caret-color:#f4e9c8}
`;
  document.head.appendChild(css);

  const root = document.createElement('div'); root.id = 'lg'; root.style.display = 'none';
  root.innerHTML = '<div id="lgS"></div>'; document.body.appendChild(root);
  const S = root.firstChild;
  // 手機直立：640×520 的舊版畫面不縮成一小條，而是放大到手指點得到，再用手指拖曳平移（電腦與手機橫向不變）
  const TCH = /[?&]touch=1/.test(location.search) || ('ontouchstart' in window) || navigator.maxTouchPoints > 0;
  const PTV = () => TCH && innerHeight > innerWidth;
  let V = { k: 0, cx: SW / 2, cy: SH / 2, scr: '' };
  function fit() {
    const fk = Math.min(innerWidth / SW, innerHeight / SH);
    if (!PTV()) { S.style.transform = 'scale(' + fk + ')'; return; }
    const k = Math.max(V.k || fk, fk), hx = innerWidth / 2 / k, hy = innerHeight / 2 / k;
    const cx = SW <= 2 * hx ? SW / 2 : Math.max(hx, Math.min(SW - hx, V.cx)), cy = SH <= 2 * hy ? SH / 2 : Math.max(hy, Math.min(SH - hy, V.cy));
    V.cx = cx; V.cy = cy; S.style.transform = 'scale(' + k + ') translate(' + (SW / 2 - cx) + 'px,' + (SH / 2 - cy) + 'px)';
  }
  function view(scr, k, cx, cy, force) { if (V.scr === scr && !force) { fit(); return; } V = { k, cx, cy, scr }; fit(); }
  addEventListener('resize', fit); fit();
  {
    let pan = null, moved = false;
    root.addEventListener('touchstart', e => { if (!PTV() || e.touches.length !== 1) return; const t = e.touches[0]; pan = { x: t.clientX, y: t.clientY, cx: V.cx, cy: V.cy }; moved = false; }, { passive: true });
    root.addEventListener('touchmove', e => { if (!pan) return; const t = e.touches[0], dx = t.clientX - pan.x, dy = t.clientY - pan.y; if (!moved && Math.hypot(dx, dy) < 10) return; moved = true; const k = Math.max(V.k || 0, Math.min(innerWidth / SW, innerHeight / SH)); V.cx = pan.cx - dx / k; V.cy = pan.cy - dy / k; fit(); e.preventDefault(); }, { passive: false });
    root.addEventListener('touchend', () => { pan = null; setTimeout(() => { moved = false; }, 60); }, { passive: true });
    root.addEventListener('click', e => { if (moved) { e.stopPropagation(); e.preventDefault(); } }, true);
    // 滑鼠也能拖（電腦上的手機版預覽用）
    let md = null;
    root.addEventListener('mousedown', e => { if (!PTV() || e.button !== 0 || (e.target.closest && e.target.closest('input'))) return; md = { x: e.clientX, y: e.clientY, cx: V.cx, cy: V.cy }; moved = false; });
    window.addEventListener('mousemove', e => { if (!md) return; const dx = e.clientX - md.x, dy = e.clientY - md.y; if (!moved && Math.hypot(dx, dy) < 10) return; moved = true; const k = Math.max(V.k || 0, Math.min(innerWidth / SW, innerHeight / SH)); V.cx = md.cx - dx / k; V.cy = md.cy - dy / k; fit(); });
    window.addEventListener('mouseup', () => { if (md) { md = null; setTimeout(() => { moved = false; }, 60); } });
  }

  function E(tag, cls, x, y, par) { const e = document.createElement(tag); if (cls) e.className = cls; e.style.position = 'absolute'; e.style.left = x + 'px'; e.style.top = y + 'px'; (par || S).appendChild(e); return e; }
  function I(id, x, y, par) { const e = E('img', 'lgi', x, y, par); e.src = A + id + '.png'; e.draggable = false; return e; }
  function T(txt, x, y, par, css) { const e = E('div', 'lgt', x, y, par); e.textContent = txt; if (css) e.style.cssText += css; return e; }
  function B(ids, x, y, fn, par, meta) {
    const e = I(ids[0], x, y, par); e.classList.add('lgb');
    e.setAttribute('role', 'button'); e.tabIndex = 0;
    if (meta) {
      if (meta.id) e.id = meta.id;
      if (meta.label) { e.alt = meta.label; e.setAttribute('aria-label', meta.label); e.title = meta.title || meta.label; }
    }
    e.style.filter = 'drop-shadow(1px 1px 0 #000) drop-shadow(0 0 2px #000)';
    const base = 'drop-shadow(1px 1px 0 #000) drop-shadow(0 0 2px #000)';
    const s = k => { e.style.filter = k ? base + ' brightness(1.35) saturate(1.2)' : base; };   // 滑過去只變亮，不換圖（原版 h 圖的字不一樣）
    e.onmouseenter = () => s(1); e.onmouseleave = () => s(0); e.onmousedown = () => s(1); e.onmouseup = () => s(1);
    e.onkeydown = ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); ev.stopPropagation(); fn && fn(ev); } };
    e.onclick = ev => { ev.stopPropagation(); fn && fn(ev); }; return e;
  }
  const OK = (x, y, fn, p, meta) => B([820, '820h', '820h'].map((v, i) => i ? v : '820c'), x, y, fn, p, Object.assign({ label: '確定' }, meta || {}));
  const NO = (x, y, fn, p, meta) => B(['822c', '822h', '822h'], x, y, fn, p, Object.assign({ label: '取消' }, meta || {}));
  function bg(id, rest) { const b = E('div', '', 0, 0); b.style.cssText += `width:${SW}px;height:480px;background:#000`; I(id, 0, 0); }
  let anims = []; let animT = 0;
  let figT = 0, figs = [];
  function stopAnim() { if (animT) clearInterval(animT); animT = 0; anims = []; if (figT) clearInterval(figT); figT = 0; figs = []; }
  const SPIMG = {};
  function spImg(g, n, dir, pre) {
    const d = dir || g, p = pre || g, k = d + '/' + p + '-' + n;
    if (!SPIMG[k]) {
      const im = new Image();
      if (GH_RESKIN_SET.has(String(d))) { im.crossOrigin = 'anonymous'; im.src = GH_ASSETS + d + '/' + p + '-' + n + '.png'; }
      else im.src = 'assets/' + d + '/' + p + '-' + n + '.png';
      SPIMG[k] = im;
    }
    return SPIMG[k];
  }
  // 沒有原版選角站姿圖的職業（龍騎士、幻術師）：用遊戲內的角色待機動作放大顯示
  function spriteFig(x, y, key, sex, sel) {
    const d = (typeof CLSDATA !== 'undefined') && CLSDATA[key] && CLSDATA[key][sex ? 'F' : 'M'];
    const c = E('canvas', '', x - 64, y); c.width = 260; c.height = 277; c.style.width = '260px'; c.style.height = '277px'; c.style.pointerEvents = 'none';
    if (!d) return c;
    const g = d.gfx, m = CLSMETA[g], items = d.acts.idle.seq.filter(q => q[2] > 0);
    sel.sp = t => {
      const q = items[t % items.length], file = q[0] + 4, mm = m[file]; if (!mm) return;
      const im = spImg(g, file); if (!im.complete || !im.naturalWidth) return;
      const cx = c.getContext('2d'); cx.clearRect(0, 0, 260, 277); cx.imageSmoothingEnabled = true;
      const f = Math.min(q[1], mm.frames - 1), sx = (f % mm.cols) * mm.cellW, sy = Math.floor(f / mm.cols) * mm.cellH, k = 2.2;
      cx.drawImage(im, sx, sy, mm.cellW, mm.cellH, Math.round(130 - mm.cellW * k / 2), Math.round(240 - mm.cellH * k), mm.cellW * k, mm.cellH * k);
    };
    figs.push([c, sel]); startFigT(); return c;
  }
  function skinFig(x, y, key, sex, sel) {
    try {
      const SK = window.__l1sSkins; if (!SK) return null;
      let baseGfx = null, clsObj = null;
      if (key === 'elf') {
        clsObj = (sex && typeof FEMALE !== 'undefined') ? FEMALE : (MALE || (typeof DATA !== 'undefined' && DATA.player));
        baseGfx = clsObj && clsObj.gfx;
      } else if (typeof CLSDATA !== 'undefined' && CLSDATA[key]) {
        clsObj = CLSDATA[key][sex ? 'F' : 'M'];
        baseGfx = clsObj && clsObj.gfx;
      }
      if (!baseGfx) return null;
      let drawGfx = null, dirName = null, filePre = null, items = null, m = null;
      if (SK.SKF[baseGfx]) {
        const sf = SK.skFormR(baseGfx, null);
        if (!sf || !sf.acts || !sf.acts.idle || !META[sf.gfx]) return null;
        drawGfx = sf.gfx; dirName = sf.gfx; filePre = sf.gfx; m = META[sf.gfx]; items = sf.acts.idle.seq.filter(q => q[2] > 0);
      } else if (SK.SKO[baseGfx] && clsObj && clsObj.acts) {
        const actIdle = clsObj.acts.staff_idle || clsObj.acts.onehandsword_idle || clsObj.acts.idle;
        if (!actIdle || !CLSMETA[baseGfx]) return null;
        drawGfx = baseGfx; dirName = SK.SKO[baseGfx].d; filePre = String(baseGfx); m = CLSMETA[baseGfx]; items = actIdle.seq.filter(q => q[2] > 0);
      } else return null;
      if (!items || !items.length) return null;
      const c = E('canvas', '', x - 64, y); c.width = 260; c.height = 277; c.style.width = '260px'; c.style.height = '277px'; c.style.pointerEvents = 'none';
      let lastT = 0;
      sel.sp = t => {
        lastT = sel.v ? t : 0;
        const q = items[lastT % items.length], file = q[0] + 4, mm = m[file]; if (!mm) return;
        const im = spImg(drawGfx, file, dirName, filePre);
        if (!im._skHook) { im._skHook = 1; im.addEventListener('load', () => { try { sel.sp(lastT); } catch (e) { } }); }
        if (!im.complete || !im.naturalWidth) return;
        const cx = c.getContext('2d'); cx.clearRect(0, 0, 260, 277); cx.imageSmoothingEnabled = false;
        const f = Math.min(q[1], mm.frames - 1);
        const rk = (mm.cols * mm.cellW) ? (im.naturalWidth / (mm.cols * mm.cellW)) : 1;
        const sx = (f % mm.cols) * mm.cellW * rk, sy = Math.floor(f / mm.cols) * mm.cellH * rk;
        const k = Math.min(2.4, Math.max(1.8, Math.round(136 / Math.max(46, mm.cellH) * 10) / 10));
        cx.drawImage(im, sx, sy, mm.cellW * rk, mm.cellH * rk, Math.round(130 - mm.cellW * k / 2), Math.round(234 - mm.cellH * k), Math.round(mm.cellW * k), Math.round(mm.cellH * k));
      };
      sel.sp(0); figs.push([c, sel]); startFigT(); return c;
    } catch (e) { return null; }
  }
  function startFigT() {
    if (!figT) {
      let t = 0;
      figT = setInterval(() => {
        t++;
        for (const [im, sl] of figs) {
          if (sl.cr) {
            const c = sl.cr, len = c[2] - c[1] + 1;
            if (sl.v) {
              const k = t % len;
              im.src = GH_ASSETS + 'create/' + c[0] + '/' + (c[1] + k) + '.png';
              if (k === 0) { try { if (typeof SND !== 'undefined') SND.play(c[3], 1, 0, true); } catch (e) { } }
            } else im.src = GH_ASSETS + 'create/' + c[0] + '/' + c[1] + '.png';
          } else if (sl.sp) sl.sp(t);
          else im.src = A + 'f' + ((sl.v ? sl.b1 : sl.b0) + t % 12) + '.png';
        }
      }, 82);
    }
  }
  const NEWFIG = { dk: [[881, 905], [938, 965]], ill: [[996, 1036], [1099, 1125]] };   // 新版選角用的人物圖（160×270，龍騎士、幻術師）
  // 創角／選角改用原版創角動畫 assets/create/<資料夾>/<影格>.png＋進場語音
  const CREATE_ANIM = {
    royal: { M: ['prince', 714, 798, 1598], F: ['princess', 629, 710, 1597] },
    knight: { M: ['m_knight', 378, 448, 1602], F: ['f_knight', 315, 374, 1601] },
    elf: { M: ['m_elf', 245, 311, 1596], F: ['f_elf', 166, 241, 1595] },
    mage: { M: ['m_mage', 531, 625, 1600], F: ['f_mage', 452, 527, 1599] },
    darkelf: { M: ['m_dark', 90, 162, 1604], F: ['f_dark', 25, 86, 1603] },
    dk: { M: ['m_Dknight', 841, 905, 4764], F: ['f_Dknight', 908, 965, 4765] },
    ill: { M: ['m_illusionist', 968, 1036, 4766], F: ['f_illusionist', 1039, 1125, 4767] },
    warrior: { M: ['m_warrior', 1992, 2076, 6779], F: ['f_warrior', 1908, 1991, 6787] }
  };
  function createVoice(key, sex) { try { const a = CREATE_ANIM[key] && CREATE_ANIM[key][sex ? 'F' : 'M']; if (a && typeof SND !== 'undefined') SND.play(a[3], 1, 0, true); } catch (e) { } }
  // 預載創角動畫影格（避免播放時臨時抓圖→中途卡住）。載進 Image 快取後直接命中瀏覽器快取
  const _crPre = {}, _crCache = [];
  function preloadCr(f, s, e) { if (_crPre[f]) return; _crPre[f] = 1; for (let n = s; n <= e; n++) { const im = new Image(); im.src = GH_ASSETS + 'create/' + f + '/' + n + '.png'; _crCache.push(im); } }
  const NRIMG = {}, NRKEY = {};
  function nrKeyImg(im) {
    const k = im.src; if (NRKEY[k] !== undefined) return NRKEY[k];
    const cv = document.createElement('canvas'); cv.width = im.naturalWidth || 160; cv.height = im.naturalHeight || 270;
    const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0);
    try {
      const id = cx.getImageData(0, 0, cv.width, cv.height), d = id.data, w = cv.width, h = cv.height, vis = new Uint8Array(w * h), q = [];
      const dark = p => { const o = p * 4; return d[o] <= 14 && d[o + 1] <= 14 && d[o + 2] <= 14; };
      for (let x = 0; x < w; x++) { if (dark(x)) { vis[x] = 1; q.push(x); } const b = (h - 1) * w + x; if (dark(b) && !vis[b]) { vis[b] = 1; q.push(b); } }
      for (let y = 1; y < h - 1; y++) { const l = y * w, r = l + w - 1; if (dark(l) && !vis[l]) { vis[l] = 1; q.push(l); } if (dark(r) && !vis[r]) { vis[r] = 1; q.push(r); } }
      for (let i = 0; i < q.length; i++) {
        const p = q[i]; d[p * 4 + 3] = 0; const x = p % w, y = (p / w) | 0;
        if (x > 0 && !vis[p - 1] && dark(p - 1)) { vis[p - 1] = 1; q.push(p - 1); }
        if (x + 1 < w && !vis[p + 1] && dark(p + 1)) { vis[p + 1] = 1; q.push(p + 1); }
        if (y > 0 && !vis[p - w] && dark(p - w)) { vis[p - w] = 1; q.push(p - w); }
        if (y + 1 < h && !vis[p + w] && dark(p + w)) { vis[p + w] = 1; q.push(p + w); }
      }
      cx.putImageData(id, 0, 0); NRKEY[k] = cv; return cv;
    } catch (e) { NRKEY[k] = null; return null; }
  }
  function fig(x, y, sel, sex, key, useSkin) {
    if (useSkin && skinMode() === 'new') { const sf = skinFig(x, y, key, sex, sel); if (sf) return sf; }
    { const ca = CREATE_ANIM[key] && CREATE_ANIM[key][sex ? 'F' : 'M']; if (ca) { preloadCr(ca[0], ca[1], ca[2]); const e = E('img', 'lgi', x, y); e.src = GH_ASSETS + 'create/' + ca[0] + '/' + ca[1] + '.png'; e.draggable = false; e.style.pointerEvents = 'none'; e.style.mixBlendMode = 'screen'; sel.cr = ca; figs.push([e, sel]); startFigT(); return e; } }
    if (NEWFIG[key]) {
      const r = NEWFIG[key][sex ? 1 : 0], c = E('canvas', '', x - 14, y); c.width = 160; c.height = 270; c.style.width = '160px'; c.style.height = '270px'; c.style.pointerEvents = 'none';
      let lastT = 0;
      sel.sp = t => {
        lastT = t; const id = r[0] + t % (r[1] - r[0] + 1), src = A + 'n' + id + '.png';
        let im = NRIMG[id]; if (!im) { im = new Image(); im.crossOrigin = 'anonymous'; im.onload = () => { if (lastT === t) sel.sp(t); }; im.src = src; NRIMG[id] = im; }
        if (!im.complete || !im.naturalWidth) return;
        const cv = nrKeyImg(im), cx = c.getContext('2d'); cx.clearRect(0, 0, 160, 270);
        if (cv) { c.style.mixBlendMode = ''; cx.drawImage(cv, 0, 0); }
        else { c.style.mixBlendMode = 'screen'; cx.drawImage(im, 0, 0); }
      };
      sel.sp(0); figs.push([c, sel]); startFigT(); return c;
    }
    const k = CBYKEY[key || 'elf'];
    if (!k[5]) return spriteFig(x, y, key, sex, sel);
    const b0 = k[5][sex ? 1 : 0], b1 = b0 + 12; const e = I('f' + b0, x, y); e.style.pointerEvents = 'none'; sel.b0 = b0; sel.b1 = b1; figs.push([e, sel]); startFigT(); return e;
  }
  let fsFit = null;
  function clear() { S.innerHTML = ''; stopAnim(); const q = document.getElementById('lgP'); if (q) q.remove(); const fs = document.getElementById('lgFS'); if (fs) fs.remove(); fsFit = null; }
  // 全螢幕底圖舞台：把一張圖等比例放進視窗,回傳一個「圖原始像素座標」的層,之後用百分比放元素
  function fsStage(url, iw, ih, mode) {
    const old = document.getElementById('lgFS'); if (old) old.remove();
    const lay = document.createElement('div'); lay.id = 'lgFS'; lay.style.cssText = 'position:fixed;left:0;top:0;width:100%;height:100%;overflow:hidden;background:#05060a;z-index:61';
    const st = document.createElement('div'); st.id = 'lgFSc'; st.style.cssText = 'position:absolute;left:0;top:0;width:' + iw + 'px;height:' + ih + 'px;transform-origin:top left;background:url(' + url + ') center/100% 100% no-repeat;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif';
    lay.appendChild(st); root.appendChild(lay);
    fsFit = () => { const vw = lay.clientWidth || innerWidth, vh = lay.clientHeight || innerHeight, k = (mode === 'cover' ? Math.max : Math.min)(vw / iw, vh / ih); st.style.transform = 'scale(' + k + ')'; st.style.left = Math.round((vw - iw * k) / 2) + 'px'; st.style.top = Math.round((vh - ih * k) / 2) + 'px'; };
    fsFit(); return st;
  }
  addEventListener('resize', () => { fsFit && fsFit(); });
  function showChar(x, y, sc) {
    const c = E('canvas', '', x, y); c.width = 100; c.height = 100; c.style.width = (100 * sc) + 'px'; c.style.height = (100 * sc) + 'px';
    anims.push(c.getContext('2d'));
    if (!animT) animT = setInterval(() => { if (window.__lgChar) for (const g of anims) window.__lgChar(g, 4); }, 70);
    return c;
  }

  // ---------- 帳號資料（存在這台電腦的瀏覽器裡） ----------
  const DB = { get() { try { return JSON.parse(localStorage.getItem('l1s_accts') || '{}') || {}; } catch (e) { return {}; } }, set(o) { try { localStorage.setItem('l1s_accts', JSON.stringify(o)); } catch (e) { } } };
  let acct = '', selIdx = 0;
  const hash = s => { let h = 5381; for (const c of s) h = ((h << 5) + h + c.charCodeAt(0)) | 0; return String(h); };
  const srv = () => !!(window.CLOUD && CLOUD.mode === 'server');
  const isAiCloudMode = () => /[?&]ai=1\b/.test(location.search) && /^https?:$/.test(location.protocol) && !srv();
  function parseAiTokenAcct(token) {
    try {
      const dot = String(token || '').indexOf('.');
      if (dot <= 0) return null;
      const b64 = token.slice(0, dot).replace(/-/g, '+').replace(/_/g, '/');
      const pad = b64 + '==='.slice((b64.length + 3) % 4);
      const bin = atob(pad);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const data = JSON.parse(new TextDecoder().decode(bytes));
      if (!data || !data.acct || !data.exp || data.exp < Date.now()) return null;
      return String(data.acct);
    } catch (e) { return null; }
  }
  function consumeAiHashToken() {
    if (!isAiCloudMode()) return null;
    try {
      const h = location.hash || '';
      const m = /(?:^#|&)aitk=([^&]+)/.exec(h);
      if (!m) return null;
      const token = decodeURIComponent(m[1] || '').trim();
      const cleaned = h.replace(/([#&])aitk=[^&]*(&?)/, (all, p1, p2) => (p1 === '#' ? (p2 ? '#' : '') : (p2 ? '&' : '')));
      try { history.replaceState(null, '', location.pathname + location.search + (cleaned === '#' ? '' : cleaned)); } catch (e) { }
      const tokenAcct = parseAiTokenAcct(token);
      if (!tokenAcct) return null;
      setAiCloudSession(tokenAcct, token);
      return window.__AI_CLOUD;
    } catch (e) { return null; }
  }
  function getAiCloudSession() {
    if (!isAiCloudMode()) return null;
    const fromHash = consumeAiHashToken();
    if (fromHash) return fromHash;
    if (window.__AI_CLOUD && window.__AI_CLOUD.token && window.__AI_CLOUD.acct) {
      if (parseAiTokenAcct(window.__AI_CLOUD.token)) return window.__AI_CLOUD;
      clearAiCloudSession();
      return null;
    }
    try {
      const s = JSON.parse(sessionStorage.getItem('l1s_ai_cloud') || 'null');
      if (s && s.token && s.acct && parseAiTokenAcct(s.token)) {
        window.__AI_CLOUD = s;
        return s;
      }
      if (s) clearAiCloudSession();
    } catch (e) { }
    return null;
  }
  function setAiCloudSession(acctName, token) {
    window.__AI_CLOUD = { acct: acctName, token };
    const js = JSON.stringify(window.__AI_CLOUD);
    try { localStorage.removeItem('l1s_ai_cloud'); } catch (e) { }
    try { sessionStorage.setItem('l1s_ai_cloud', js); } catch (e) { }
  }
  function clearAiCloudSession() {
    window.__AI_CLOUD = null;
    try { localStorage.removeItem('l1s_ai_cloud'); } catch (e) { }
    try { sessionStorage.removeItem('l1s_ai_cloud'); } catch (e) { }
  }
  function aiCopyMagicLink(onDone) {
    const ses = getAiCloudSession();
    if (!ses) { if (onDone) onDone(false, '', ''); return Promise.resolve({ ok: false, url: '', acct: '' }); }
    const url = location.origin + location.pathname + '?ai=1#aitk=' + encodeURIComponent(ses.token);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(url).then(() => {
        if (onDone) onDone(true, url, ses.acct);
        return { ok: true, url, acct: ses.acct };
      }).catch(() => {
        if (onDone) onDone(false, url, ses.acct);
        return { ok: false, url, acct: ses.acct };
      });
    }
    if (onDone) onDone(false, url, ses.acct);
    return Promise.resolve({ ok: false, url, acct: ses.acct });
  }
  window.__aiCopyMagicLink = aiCopyMagicLink;
  if (isAiCloudMode()) consumeAiHashToken();
  function aiCloudPack(targetAcct) {
    const a = targetAcct || acct || '';
    const d = DB.get();
    const cs = (d[a] && Array.isArray(d[a].chars)) ? d[a].chars : [];
    const kv = {};
    const mid = '@' + a + '@', end = '@' + a;
    try {
      for (const k of Object.keys(localStorage)) {
        if (k.includes(mid) || k.endsWith(end)) kv[k] = localStorage.getItem(k);
      }
    } catch (e) { }
    const activeName = (function () {
      try {
        if (window.__l1sAcct === a && window.__l1sName) return window.__l1sName;
        if (sessionStorage.getItem('l1s_tab_acct') === a) return sessionStorage.getItem('l1s_tab_name') || '';
        return localStorage.getItem('l1s_acct') === a ? (localStorage.getItem('l1s_name') || '') : '';
      } catch (e) { return ''; }
    })();
    const lead = cs.find(c => c && c.name === activeName) || cs[0] || null;
    const bestLv = lead ? charLvOf(a, lead) : null;
    let bestGold = null;
    if (lead && lead.name) {
      try {
        const s2 = JSON.parse(kv['l1s_save2@' + a + '@' + lead.name] || 'null');
        if (s2 && Array.isArray(s2.inv)) {
          let g = 0;
          for (const it of s2.inv) if (it && it.id === 40308) g += (it.n | 0);
          bestGold = g;
        }
      } catch (e) { }
    }
    return {
      charName: lead ? lead.name : null,
      cls: lead ? (lead.cls || null) : null,
      permLevel: bestLv,
      gold: bestGold,
      saveBlob: { v: 1, chars: cs, kv }
    };
  }
  function aiCloudHydrate(targetAcct, saveRow, pwHash) {
    const blob = saveRow && saveRow.save_blob && typeof saveRow.save_blob === 'object' ? saveRow.save_blob : null;
    const mid = '@' + targetAcct + '@', end = '@' + targetAcct;
    if (blob) {
      try {
        for (const k of Object.keys(localStorage)) {
          if (k.includes(mid) || k.endsWith(end)) localStorage.removeItem(k);
        }
        if (blob.kv && typeof blob.kv === 'object') {
          for (const [k, v] of Object.entries(blob.kv)) {
            if ((k.includes(mid) || k.endsWith(end)) && typeof v === 'string') localStorage.setItem(k, v);
          }
        }
      } catch (e) { }
    }
    const d = DB.get();
    const oldPw = (d[targetAcct] && d[targetAcct].pw) || pwHash || '';
    d[targetAcct] = {
      pw: pwHash || oldPw,
      chars: (blob && Array.isArray(blob.chars)) ? blob.chars : ((d[targetAcct] && d[targetAcct].chars) || [])
    };
    DB.set(d);
  }
  let _aiSaveTimer = null;
  function aiCloudPushSave(opts) {
    const ses = getAiCloudSession();
    const targetAcct = (opts && opts.acct) || acct || (ses && ses.acct) || '';
    if (!ses || !targetAcct || ses.acct !== targetAcct) return Promise.resolve(false);
    const payload = JSON.stringify(aiCloudPack(targetAcct));
    return fetch('/api/ai/save', {
      method: 'POST',
      keepalive: Boolean(opts && opts.keepalive),
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + ses.token },
      body: payload
    }).then(r => r.ok).catch(() => false);
  }
  function queueAiCloudSave(delayMs) {
    const ses = getAiCloudSession();
    if (!ses || ses.acct !== acct) return;
    if (_aiSaveTimer) clearTimeout(_aiSaveTimer);
    _aiSaveTimer = setTimeout(() => { _aiSaveTimer = null; aiCloudPushSave(); }, delayMs == null ? 250 : delayMs);
  }
  async function aiCloudLogin(id, pw) {
    if (!isAiCloudMode()) return null;
    try {
      const resp = await fetch('/api/ai/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: id, password: pw })
      });
      const data = await resp.json().catch(() => null);
      if (resp.status === 401 || (data && data.matched && !data.ok)) {
        clearAiCloudSession();
        return { matched: true, ok: false, error: (data && data.error) || '密碼錯誤，\n請重新輸入。' };
      }
      if (!resp.ok || !data || !data.ok) return { matched: false };
      if (!data.matched) { clearAiCloudSession(); return { matched: false }; }
      if (!data.token) return { matched: true, ok: false, error: 'AI 雲端驗證失敗。' };
      setAiCloudSession(id, data.token);
      aiCloudHydrate(id, data.save, hash(pw));
      return { matched: true, ok: true, hasSave: Boolean(data.save && data.save.save_blob) };
    } catch (e) {
      return { matched: false };
    }
  }
  window.__aiCloudPack = aiCloudPack;
  window.__aiCloudPushSave = aiCloudPushSave;
  window.__getAiCloudSession = getAiCloudSession;
  function chars() { if (srv()) return CLOUD.chars; const d = DB.get(); return (d[acct] && d[acct].chars) || []; }
  function wipeChar(name) { try { const suf = '@' + acct + '@' + name; for (const k of Object.keys(localStorage)) if (k.endsWith(suf)) localStorage.removeItem(k); } catch (e) { } }   // 清掉這個名字留下的所有存檔（避免新角色撿到同名舊角色的東西）
  function applyRenameChar(idx, oldName, newName) {
    const a = chars();
    if (!a[idx] || a[idx].name !== oldName || a.some((c, i) => i !== idx && c.name === newName)) {
      msg('改名失敗，請重新整理後再試。', () => select()); return;
    }
    a[idx].name = newName;
    saveChars(a);
    try {
      const oldSuf = '@' + acct + '@' + oldName, newSuf = '@' + acct + '@' + newName;
      for (const k of Object.keys(localStorage)) {
        if (!k.endsWith(oldSuf)) continue;
        const val = localStorage.getItem(k);
        if (val !== null) localStorage.setItem(k.slice(0, -oldSuf.length) + newSuf, val);
        localStorage.removeItem(k);
      }
      const legOld = 'l1s_save2_' + oldName, legNew = 'l1s_save2_' + newName;
      const lv = localStorage.getItem(legOld);
      if (lv !== null && localStorage.getItem(legNew) === null) { localStorage.setItem(legNew, lv); localStorage.removeItem(legOld); }
      for (const k of Object.keys(localStorage)) {
        if (!k.startsWith('l1s_party@')) continue;
        try {
          const arr = JSON.parse(localStorage.getItem(k) || '[]');
          if (!Array.isArray(arr)) continue;
          let dirty = false;
          for (const m of arr) if (m && m.acct === acct && m.name === oldName) { m.name = newName; dirty = true; }
          if (dirty) localStorage.setItem(k, JSON.stringify(arr));
        } catch (e) { }
      }
      if (window.__l1sAcct === acct && window.__l1sName === oldName) window.__l1sName = newName;
      if (sessionStorage.getItem('l1s_tab_acct') === acct && sessionStorage.getItem('l1s_tab_name') === oldName) {
        sessionStorage.setItem('l1s_tab_name', newName);
      }
      if (localStorage.getItem('l1s_acct') === acct && localStorage.getItem('l1s_name') === oldName) {
        localStorage.setItem('l1s_name', newName);
      }
    } catch (e) { }
    selIdx = idx;
    queueAiCloudSave(50);
    select();
    msg('角色已改名為「' + newName + '」！');
  }
  function renameChar(cur, idx) {
    if (!cur) { msg('請先選擇要改名的角色。'); return; }
    if (srv()) { msg('連線版暫不支援改名，\n請於單機版使用。'); return; }
    msg('請輸入「' + cur.name + '」的新名字\n（最多 12 字，不可含 @ 或重複）', v => {
      const nn = ((v && v[0]) || '').trim();
      if (!nn) { msg('請輸入新的角色名字。', () => renameChar(cur, idx)); return; }
      if (/@/.test(nn)) { msg('角色名字不可包含「@」字元。', () => renameChar(cur, idx)); return; }
      if (nn === cur.name) { msg('新名字與原本相同，未進行變更。'); return; }
      if (chars().some((c, i) => i !== idx && c.name === nn)) { msg('同帳號已有「' + nn + '」，\n請使用其他名字。', () => renameChar(cur, idx)); return; }
      msg('確定將角色「' + cur.name + '」\n改名為「' + nn + '」嗎？\n（等級、裝備、能力與組隊資料皆會完整保留）', () => {
        applyRenameChar(idx, cur.name, nn);
      }, true);
    }, true, [{ ph: '輸入新名字（最多 12 字）', max: 12, val: cur.name }]);
  }
  function saveChars(c) { const d = DB.get(); d[acct] = d[acct] || {}; d[acct].chars = c; DB.set(d); queueAiCloudSave(50); }
  function charLvOf(acctName, c) {
    if (!c) return 1;
    if (srv()) return c.lv || 1;
    try {
      const o = JSON.parse(localStorage.getItem('l1s_pl@' + (acctName || '') + '@' + (c.name || '')) || 'null');
      if (o && (o.lv | 0) > 0) return Math.min(50, Math.max(1, o.lv | 0));
    } catch (e) { }
    return c.lv || 1;
  }

  // 刪除整個單機帳號與其名下所有 localStorage 存檔（角色檔＋倉庫等帳號共用檔）
  function getAcctPw(id) { try { const m = JSON.parse(localStorage.getItem('l1s_acctpws') || '{}') || {}; return typeof m[id] === 'string' ? m[id] : ''; } catch (e) { return ''; } }
  function saveAcctPw(id, pw) { try { const m = JSON.parse(localStorage.getItem('l1s_acctpws') || '{}') || {}; m[id] = pw; localStorage.setItem('l1s_acctpws', JSON.stringify(m)); } catch (e) { } }
  function delAcctPw(id) { try { const m = JSON.parse(localStorage.getItem('l1s_acctpws') || '{}') || {}; delete m[id]; localStorage.setItem('l1s_acctpws', JSON.stringify(m)); } catch (e) { } }
  function wipeAcctStorage(targetAcct) {
    let removed = 0;
    try {
      const mid = '@' + targetAcct + '@', end = '@' + targetAcct;
      for (const k of Object.keys(localStorage)) {
        if (k.includes(mid) || k.endsWith(end)) { localStorage.removeItem(k); removed++; }
      }
      delAcctPw(targetAcct);
      if (localStorage.getItem('l1s_lastacct') === targetAcct) { localStorage.removeItem('l1s_lastacct'); localStorage.removeItem('l1s_lastpw'); }
      if (localStorage.getItem('l1s_acct') === targetAcct) { localStorage.removeItem('l1s_acct'); localStorage.removeItem('l1s_name'); }
    } catch (e) { }
    return removed;
  }
  function calcLocalStorageUsage(acctsObj) {
    let totalBytes = 0, totalKeys = 0;
    const acctBytes = {}, acctKeys = {}, orphanKeys = [];
    let orphanBytes = 0;
    try {
      const keys = Object.keys(localStorage);
      totalKeys = keys.length;
      for (const k of keys) {
        const v = localStorage.getItem(k) || '';
        const bytes = (k.length + v.length) * 2;
        totalBytes += bytes;
        const m = /^[^@]+@([^@]+)(?:@.*)?$/.exec(k);
        if (m) {
          const owner = m[1];
          if (owner) {
            acctBytes[owner] = (acctBytes[owner] || 0) + bytes;
            acctKeys[owner] = (acctKeys[owner] || 0) + 1;
            if (!acctsObj[owner]) { orphanKeys.push(k); orphanBytes += bytes; }
          }
        }
      }
    } catch (e) { }
    return { totalBytes, totalKeys, acctBytes, acctKeys, orphanKeys, orphanBytes };
  }
  function fmtBytes(b) {
    if (b >= 1024 * 1024) return (b / (1024 * 1024)).toFixed(2) + ' MB';
    if (b >= 1024) return (b / 1024).toFixed(1) + ' KB';
    return b + ' B';
  }
  function openAcctManager(idInput, pwInput) {
    const old = document.getElementById('l1sAcctMgrBd'); if (old) old.remove();
    const bd = document.createElement('div');
    bd.id = 'l1sAcctMgrBd';
    bd.style.cssText = 'position:fixed;inset:0;z-index:100050;background:rgba(0,0,0,.74);display:flex;align-items:center;justify-content:center;padding:12px;box-sizing:border-box;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;color:#f1e3b8';
    bd.innerHTML = `
    <div style="width:min(95vw,540px);max-height:86dvh;display:flex;flex-direction:column;background:linear-gradient(180deg,#2a1d10 0%,#160f08 100%);border:2px solid #b79a55;border-radius:10px;box-shadow:inset 0 0 0 1px #523b18,0 16px 44px #000e;overflow:hidden">
      <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:linear-gradient(180deg,#3d2a16,#26190b);border-bottom:2px solid #8a7440;flex:none">
        <div style="font-size:15.5px;font-weight:bold;color:#ffd96a">👤 單機版帳號管理（清理 localStorage）</div>
        <span id="amClose" style="cursor:pointer;padding:4px 12px;background:linear-gradient(#7a261f,#4a130e);border:1.5px solid #b79a55;border-radius:5px;color:#ffe9a8;font-weight:bold;font-size:12.5px">✕ 關閉</span>
      </div>
      <div id="amBody" style="flex:1 1 auto;min-height:0;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:10px;touch-action:pan-y;-webkit-overflow-scrolling:touch"></div>
    </div>`;
    document.body.appendChild(bd);
    const body = bd.querySelector('#amBody');
    let confirmTarget = ''; // 'acct:<name>' | 'orphan' | 'all'
    const close = () => bd.remove();
    bd.querySelector('#amClose').onclick = close;
    bd.onclick = e => { if (e.target === bd) close(); };
    const clsName = k => (CBYKEY[k || 'elf'] || CLS[2])[0];
    const escH = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

    function render() {
      const accts = DB.get();
      const usage = calcLocalStorageUsage(accts);
      const quota = 5 * 1024 * 1024;
      const pct = Math.min(100, (usage.totalBytes / quota) * 100);
      const barCol = pct >= 80 ? '#ef4444' : (pct >= 50 ? '#f59e0b' : '#4ade80');
      let last = ''; try { last = localStorage.getItem('l1s_lastacct') || ''; } catch (e) { }
      const names = Object.keys(accts).sort((a, b) => (a === last ? -1 : b === last ? 1 : a.localeCompare(b)));

      let h = `
      <div style="background:rgba(0,0,0,.38);border:1px solid #5a4421;border-radius:7px;padding:10px">
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:12.5px;margin-bottom:6px;flex-wrap:wrap;gap:6px">
          <span>💾 localStorage 已用空間：<b style="color:${barCol}">${fmtBytes(usage.totalBytes)}</b> / 約 5 MB（共 ${usage.totalKeys} 筆鍵值）</span>
          <span style="color:#ffd96a;font-weight:bold">${pct.toFixed(1)}%</span>
        </div>
        <div style="width:100%;height:8px;background:#0e0a05;border:1px solid #4a371c;border-radius:999px;overflow:hidden">
          <div style="width:${Math.max(pct, pct > 0 ? 2 : 0).toFixed(1)}%;height:100%;background:${barCol};transition:width .2s"></div>
        </div>
        <div style="font-size:11px;color:#c9ba93;margin-top:6px">刪除不需要的帳號會同步清空該帳號底下全部角色與倉庫存檔，避免空間爆滿。</div>
      </div>`;

      if (usage.orphanKeys.length > 0) {
        const askO = confirmTarget === 'orphan';
        h += `
        <div style="background:rgba(120,60,15,.35);border:1px solid #d4ab4a;border-radius:7px;padding:9px 10px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
          <div style="font-size:12px;color:#ffe69a">⚠️ 偵測到 <b>${usage.orphanKeys.length}</b> 筆已刪除帳號的無主殘留存檔（佔 <b>${fmtBytes(usage.orphanBytes)}</b>）</div>
          ${askO
            ? `<div style="display:flex;gap:5px"><span data-act="doCleanOrphan" style="cursor:pointer;padding:4px 10px;background:#7a261f;border:1px solid #e07a6a;border-radius:4px;font-size:12px;font-weight:bold;color:#fff">確認清理</span><span data-act="cancel" style="cursor:pointer;padding:4px 9px;background:#2d2012;border:1px solid #8a7440;border-radius:4px;font-size:12px">取消</span></div>`
            : `<span data-act="askOrphan" style="cursor:pointer;padding:4px 10px;background:linear-gradient(#70551b,#45320d);border:1px solid #d4ab4a;border-radius:4px;font-size:12px;font-weight:bold;color:#ffe68a">🧹 一鍵清理殘留</span>`}
        </div>`;
      }

      if (names.length === 0) {
        h += '<div style="text-align:center;padding:24px 12px;color:#c9ba93;font-size:13px;background:rgba(0,0,0,.28);border:1px solid #4a371c;border-radius:7px">目前沒有已儲存的單機帳號。<br><span style="font-size:11.5px;color:#9d9378">在登入框直接輸入新帳號與密碼即可建立。</span></div>';
      } else {
        h += `<div style="display:flex;justify-content:space-between;align-items:center;font-size:12.5px;color:#ffd96a;font-weight:bold"><span>📋 本機帳號清單（共 ${names.length} 個）</span>`;
        if (confirmTarget === 'all') {
          h += `<span style="display:flex;gap:5px;font-weight:normal"><span data-act="doClearAll" style="cursor:pointer;padding:3px 9px;background:#7a261f;border:1px solid #e07a6a;border-radius:4px;font-size:11.5px;color:#fff">確定全部刪除</span><span data-act="cancel" style="cursor:pointer;padding:3px 8px;background:#2d2012;border:1px solid #8a7440;border-radius:4px;font-size:11.5px;color:#f1e3b8">取消</span></span>`;
        } else {
          h += `<span data-act="askAll" style="cursor:pointer;padding:3px 9px;background:rgba(122,38,31,.65);border:1px solid #a85446;border-radius:4px;font-size:11.5px;color:#ffd0c8;font-weight:normal">🗑 全部清空</span>`;
        }
        h += '</div>';

        for (const nm of names) {
          const entry = accts[nm] || {};
          const cs = Array.isArray(entry.chars) ? entry.chars : [];
          const b = usage.acctBytes[nm] || 0, kc = usage.acctKeys[nm] || 0;
          const isLast = nm === last, isCur = idInput && idInput.value.trim() === nm;
          const askThis = confirmTarget === 'acct:' + nm;
          const charDesc = cs.length
            ? cs.map(c => escH(c.name) + '(' + escH(clsName(c.cls)) + ' Lv.' + charLvOf(nm, c) + ')').join('、')
            : '尚無角色';
          h += `
          <div style="background:rgba(255,255,255,.04);border:1px solid ${isCur ? '#d4ab4a' : '#5a4421'};border-radius:7px;padding:9px 11px;display:flex;flex-direction:column;gap:6px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                <b style="font-size:14px;color:#fff5d1">${escH(nm)}</b>
                ${isLast ? '<span style="font-size:10.5px;padding:1px 6px;border-radius:999px;background:#24496e;border:1px solid #5f8fc4;color:#d6ecff">最近登入</span>' : ''}
                <span style="font-size:11.5px;color:#c9ba93">${cs.length} 角色 · ${kc} 筆 · <b style="color:#ffd96a">${fmtBytes(b)}</b></span>
              </div>
              <div style="display:flex;gap:6px;align-items:center">
                ${askThis
              ? `<span data-act="doDel" data-acct="${escH(nm)}" style="cursor:pointer;padding:4px 10px;background:#8b1e1e;border:1px solid #f87171;border-radius:4px;font-size:12px;font-weight:bold;color:#fff">確定刪除?</span><span data-act="cancel" style="cursor:pointer;padding:4px 9px;background:#2d2012;border:1px solid #8a7440;border-radius:4px;font-size:12px">取消</span>`
              : `<span data-act="fill" data-acct="${escH(nm)}" style="cursor:pointer;padding:4px 10px;background:linear-gradient(#24496e,#142b42);border:1px solid #5f8fc4;border-radius:4px;font-size:12px;font-weight:bold;color:#e6f3ff">填入</span><span data-act="askDel" data-acct="${escH(nm)}" style="cursor:pointer;padding:4px 10px;background:linear-gradient(#6e221d,#44120e);border:1px solid #c46a5a;border-radius:4px;font-size:12px;font-weight:bold;color:#ffe6e2">🗑 刪除</span>`}
              </div>
            </div>
            <div style="font-size:11.5px;color:#cfc29e;line-height:1.45;word-break:break-all">角色：${charDesc}</div>
          </div>`;
        }
      }
      body.innerHTML = h;
    }

    body.onclick = e => {
      const el = e.target && e.target.closest ? e.target.closest('[data-act]') : null;
      if (!el) return;
      const act = el.dataset.act, target = el.dataset.acct || '';
      if (act === 'cancel') { confirmTarget = ''; render(); }
      else if (act === 'askDel') { confirmTarget = 'acct:' + target; render(); }
      else if (act === 'askOrphan') { confirmTarget = 'orphan'; render(); }
      else if (act === 'askAll') { confirmTarget = 'all'; render(); }
      else if (act === 'fill') {
        if (idInput) idInput.value = target;
        const d = DB.get(), spw = getAcctPw(target), okPw = (d[target] && spw && d[target].pw === hash(spw)) ? spw : '';
        try { localStorage.setItem('l1s_lastacct', target); if (okPw) localStorage.setItem('l1s_lastpw', okPw); else localStorage.removeItem('l1s_lastpw'); } catch (ex) { }
        close();
        if (pwInput) { pwInput.value = okPw; pwInput.focus(); }
      } else if (act === 'doDel' && target) {
        const d = DB.get();
        delete d[target];
        DB.set(d);
        wipeAcctStorage(target);
        if (idInput && idInput.value.trim() === target) idInput.value = '';
        if (pwInput) pwInput.value = '';
        confirmTarget = '';
        render();
      } else if (act === 'doCleanOrphan') {
        const accts = DB.get();
        const usage = calcLocalStorageUsage(accts);
        for (const k of usage.orphanKeys) { try { localStorage.removeItem(k); } catch (ex) { } }
        confirmTarget = '';
        render();
      } else if (act === 'doClearAll') {
        const d = DB.get();
        for (const nm of Object.keys(d)) wipeAcctStorage(nm);
        DB.set({});
        try { localStorage.removeItem('l1s_lastacct'); localStorage.removeItem('l1s_lastpw'); localStorage.removeItem('l1s_acctpws'); } catch (ex) { }
        if (idInput) idInput.value = '';
        if (pwInput) pwInput.value = '';
        confirmTarget = '';
        render();
      }
    };
    bd.addEventListener('keydown', e => { if (e.key === 'Escape') close(); e.stopPropagation(); });
    ['mousedown', 'touchstart'].forEach(ev => bd.addEventListener(ev, e => e.stopPropagation(), { passive: true }));
    render();
  }

  // ---------- 訊息視窗（原版羊皮紙 811） ----------
  function msg(text, ok, cancel, inputs) {
    const dim = document.createElement('div'); dim.style.cssText = 'position:fixed;inset:0;z-index:300;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif';
    const SC = Math.min(Math.max(innerHeight / 520, 1), 2.2);
    const W = 320 * SC, H = (inputs ? 250 + Math.max(0, inputs.length - 2) * 32 : 200) * SC;
    const w = document.createElement('div'); w.style.cssText = 'position:relative;width:' + W + 'px;height:' + H + 'px;background:url(' + A + '50.png) center/100% 100% no-repeat'; dim.appendChild(w);
    const l = document.createElement('div'); l.style.cssText = 'position:absolute;left:' + (26 * SC) + 'px;top:' + (22 * SC) + 'px;width:' + (268 * SC) + 'px;height:' + ((inputs ? 60 : 108) * SC) + 'px;display:flex;align-items:center;justify-content:center;text-align:center;white-space:pre-line;color:#f1e3b8;text-shadow:1px 1px 0 #000;font-size:' + (15 * SC) + 'px;line-height:' + (22 * SC) + 'px'; l.textContent = text; w.appendChild(l);
    const ins = [];
    if (inputs) inputs.forEach((p, i) => { const f = document.createElement('input'); f.style.cssText = 'position:absolute;left:' + (82 * SC) + 'px;top:' + ((96 + i * 32) * SC) + 'px;width:' + (156 * SC) + 'px;height:' + (24 * SC) + 'px;background:rgba(0,0,0,.4);border:0;border-bottom:1px solid #8a7a50;color:#f4e9c8;font-size:' + (15 * SC) + 'px;padding:0 6px;box-sizing:border-box;outline:0'; f.type = p.pw ? 'password' : 'text'; f.placeholder = p.ph || ''; f.maxLength = p.max || 16; f.autocomplete = 'off'; if (p.val != null) f.value = p.val; w.appendChild(f); ins.push(f); });
    const close = () => dim.remove();
    const go = () => { const v = ins.map(f => f.value); close(); ok && ok(v); };
    const mkb = (src, cx, fn) => { const lb = src.indexOf('820') >= 0 ? '確定' : '取消'; const b = document.createElement('img'); b.src = A + src + '.png'; b.alt = lb; b.setAttribute('aria-label', lb); b.setAttribute('role', 'button'); b.tabIndex = 0; b.style.cssText = 'position:absolute;left:' + (cx * SC) + 'px;top:' + (H - 52 * SC) + 'px;height:' + (34 * SC) + 'px;cursor:pointer;filter:drop-shadow(1px 1px 0 #000)'; b.draggable = false; b.onmouseenter = () => b.style.filter = 'drop-shadow(1px 1px 0 #000) brightness(1.3)'; b.onmouseleave = () => b.style.filter = 'drop-shadow(1px 1px 0 #000)'; b.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); fn(); } }; b.onclick = e => { e.stopPropagation(); fn(); }; w.appendChild(b); return b; };
    if (cancel) { mkb('820c', 40, go); mkb('822c', 172, close); } else mkb('820c', 108, go);
    if (ins[0]) setTimeout(() => { ins[0].focus(); if (ins[0].select) ins[0].select(); }, 30);
    dim.tabIndex = -1; dim.onkeydown = e => { if (e.isComposing) return; if (e.key === 'Enter') { e.preventDefault(); go(); } else if (e.key === 'Escape' && cancel) close(); };
    root.appendChild(dim); if (!ins[0]) dim.focus();
    return { set: t => { l.textContent = t; }, alive: () => dim.isConnected, close };
  }

  // ---------- 1. 登入畫面 ----------
  let AGREED = false;
  const DISC_TXT = ['《天堂倖存者v1.1》是一項以人工智慧（AI）輔助開發的遊戲研究與技術實驗專案。', '本專案以經典遊戲《天堂》為研究與致敬對象，透過 AI 技術進行遊戲機制分析、資料研究、程式開發及玩法設計，嘗試探索人工智慧在遊戲開發領域的應用。', '一、原作智慧財產權聲明：本專案所涉及之《天堂》原作名稱、角色設定、怪物形象、遊戲素材、圖像、音樂、音效及其他相關智慧財產權，均歸屬於原著作權人及合法權利人所有。本專案不主張擁有上述原作內容之著作權或其他智慧財產權，亦不代表原廠官方立場。', '二、專案性質聲明：《天堂倖存者v1.1》為獨立研究與實驗性開發專案，並非《天堂》原廠官方推出、營運或授權之產品。本專案之遊戲程式、系統架構、玩法設計及 AI 輔助開發成果，應依各自實際創作及權利歸屬認定。', '三、使用與發布聲明：本專案以技術研究、學習及遊戲設計實驗為目的發布，不代表取得原作素材之使用、重製、散布或公開傳輸授權。如涉及原作素材之使用，仍應遵守相關著作權法令及權利人之授權規範。', '四、權利尊重聲明：我們尊重原作開發團隊及所有智慧財產權人的創作成果，並感謝經典《天堂》帶給玩家的回憶。《天堂倖存者v1.1》是一場由 AI 輔助、由玩家創意出發的遊戲開發實驗。本專案與《天堂》原廠及其權利人並無官方隸屬或合作關係。'];
  // 聲明書：進入帳號密碼畫面前先顯示，同意才能繼續（每次開啟遊戲顯示一次）
  function disclaimer() {
    window.__lgStep = 'disclaimer';
    clear();
    const IW = 1536, IH = 1024, st = fsStage(A2 + 'declare.webp', IW, IH, 'contain');
    const PX = p => p / 100 * IW, PY = p => p / 100 * IH;
    const t = document.createElement('div'); t.style.cssText = 'position:absolute;left:' + PX(18) + 'px;top:' + PY(26) + 'px;width:' + PX(64) + 'px;text-align:center;color:#4a2f10;font-weight:bold;font-size:29px;line-height:36px;text-shadow:0 1px 0 #e0bd80;font-family:"Noto Serif TC","DFKai-SB",serif'; t.textContent = '《天堂倖存者v1.1》專案聲明暨智慧財產權公告'; st.appendChild(t);
    const b = document.createElement('div'); b.style.cssText = 'position:absolute;left:' + PX(20) + 'px;top:' + PY(31) + 'px;width:' + PX(60) + 'px;height:' + PY(43) + 'px;overflow-y:auto;color:#3a2410;font-size:19px;line-height:30px;text-align:left;padding-right:10px;box-sizing:border-box;touch-action:pan-y;-webkit-overflow-scrolling:touch';
    b.innerHTML = DISC_TXT.map(x => '<p style="margin:0 0 12px">' + x + '</p>').join(''); st.appendChild(b);
    const bt = (cx, txt, id, fn) => { const d = document.createElement('div'); d.id = id; d.setAttribute('role', 'button'); d.tabIndex = 0; d.setAttribute('aria-label', txt); d.style.cssText = 'position:absolute;left:' + PX(cx - 15.5) + 'px;top:' + PY(83) + 'px;width:' + PX(31) + 'px;height:' + PY(9) + 'px;display:flex;align-items:center;justify-content:center;cursor:pointer;color:#f3d98b;font-weight:bold;font-size:30px;letter-spacing:5px;text-shadow:0 1px 2px #000,0 0 8px #000'; d.textContent = txt; d.onmouseenter = () => d.style.filter = 'brightness(1.35)'; d.onmouseleave = () => d.style.filter = ''; d.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); fn(); } }; d.onclick = e => { e.stopPropagation(); fn(); }; st.appendChild(d); };
    bt(34.8, '同意', 'lgAgree', () => { AGREED = true; login(); });
    bt(65.2, '不同意', 'lgDisagree', () => { try { window.close(); } catch (e) { } location.href = 'about:blank'; });
  }
  let autoTried = false;
  function login(manual) {
    if (!AGREED) { disclaimer(); return; }
    if (manual) clearAiCloudSession();
    window.__lgStep = 'login';
    let last = '', lastPw = '';
    try { last = localStorage.getItem('l1s_lastacct') || ''; lastPw = localStorage.getItem('l1s_lastpw') || ''; } catch (e) { }
    if (!manual && !autoTried && !srv()) {
      const aiSes = getAiCloudSession();
      if (aiSes) {
        autoTried = true;
        fetch('/api/ai/save', { headers: { 'Authorization': 'Bearer ' + aiSes.token } })
          .then(r => r.ok ? r.json() : null)
          .then(data => {
            if (data && data.ok) {
              const realAcct = data.account || aiSes.acct;
              if (realAcct !== aiSes.acct) setAiCloudSession(realAcct, aiSes.token);
              aiCloudHydrate(realAcct, data.save);
              acct = realAcct; try { localStorage.setItem('l1s_lastacct', realAcct); } catch (e) { }
              selIdx = 0; selPg = 0; select();
            } else {
              clearAiCloudSession();
              login(true);
            }
          }).catch(() => { clearAiCloudSession(); login(true); });
        return;
      }
      if (last && lastPw) {
        autoTried = true;
        const d0 = DB.get();
        if (d0[last] && d0[last].pw === hash(lastPw)) { acct = last; selIdx = 0; select(); return; }
        try { localStorage.removeItem('l1s_lastpw'); } catch (e) { }
        lastPw = '';
      }
    }
    clear();
    const IW = 1536, IH = 1024, st = fsStage(A2 + 'login.webp', IW, IH, 'contain');
    const PX = p => p / 100 * IW, PY = p => p / 100 * IH;
    // 左側布告欄文字
    const tx = document.createElement('div'); tx.style.cssText = 'position:absolute;left:' + PX(4.5 - 25 / IW * 100) + 'px;top:' + PY(28 - 150 / IH * 100) + 'px;width:' + PX(25) + 'px;height:' + PY(58) + 'px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#9fd8ff;text-shadow:1px 1px 0 #000,-1px 1px 0 #000;pointer-events:none';
    tx.innerHTML = '<div style="font-size:19px;line-height:26px">歡迎來到</div><div style="font-size:30px;font-weight:bold;line-height:40px;color:#5fb4ff;margin:2px 0 4px">天堂倖存者 單機版<br>(V1.1)</div><div style="font-size:17px;line-height:26px;margin-top:14px;color:#9fd8ff">第一次玩：<br>直接輸入帳號密碼即可登入，<br>或點右下「創建帳號」。</div><div style="font-size:17px;line-height:26px;margin-top:16px;color:#ffd9a0">遊戲持續更新中，平衡、<br>強化與弱化會隨時調整，<br>不合理的狀態會即時修正。</div>';
    st.appendChild(tx);
    // 帳號/密碼輸入框
    const INX = 71 + 50 / IW * 100;
    const mkIn = (cy, pw) => { const f = document.createElement('input'); f.style.cssText = 'position:absolute;left:' + PX(INX) + 'px;top:' + PY(cy - 2.6) + 'px;width:' + PX(20.5) + 'px;height:' + PY(5.2) + 'px;background:transparent;border:0;outline:0;color:#f4e9c8;font-size:26px;padding:0 8px;box-sizing:border-box;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif'; if (pw) f.type = 'password'; f.autocomplete = 'off'; st.appendChild(f); return f; };
    const idI = mkIn(51.46, false); idI.id = 'lgAcct'; idI.name = 'account'; idI.setAttribute('aria-label', '帳號'); idI.maxLength = 14; idI.value = last; idI.placeholder = '帳號';
    const pwI = mkIn(59.46, true); pwI.id = 'lgPw'; pwI.name = 'password'; pwI.setAttribute('aria-label', '密碼'); pwI.maxLength = 16; pwI.placeholder = '密碼';
    try { const dFill = DB.get(); if (last && lastPw && dFill[last] && dFill[last].pw === hash(lastPw)) pwI.value = lastPw; } catch (e) { }
    // 人數已滿：停在「排隊中」視窗，每 5 秒用排隊號碼牌回報一次，輪到就直接進去（不用自己再按登入、不用重新輸入密碼）
    const queueWait = (id, pw, first, after, qt0, pos0, on0, cap0) => {
      const pos = t => { const m = /第\s*(\d+)\s*位/.exec(t || ''); return m ? m[1] : '?'; };
      const t0 = Date.now();
      const txt = (p, on, cap) => {
        const s = Math.round((Date.now() - t0) / 1000), mm = Math.floor(s / 60), ss = s % 60;
        return '人數過多，排隊中…\n您目前排在第 ' + p + ' 位' + (on != null && cap ? '（線上 ' + on + '／' + cap + ' 人）' : '') + '\n已等待 ' + (mm ? mm + ' 分 ' : '') + ss + ' 秒，輪到會自動進入遊戲。\n請不要關閉畫面；要放棄請按「取消」。';
      };
      let qt = qt0 || '', p = pos0 || pos(first), on = on0, cap = cap0;
      const m = msg(txt(p, on, cap), null, true);
      const tick = setInterval(() => { if (!m.alive()) { clearInterval(tick); return; } m.set(txt(p, on, cap)); }, 1000);
      const loop = async () => {
        for (; ;) {
          await new Promise(r => setTimeout(r, 5000));
          if (!m.alive()) { clearInterval(tick); return; }
          try {
            if (qt) { const r = await CLOUD.queue(qt); if (r.done) { clearInterval(tick); m.close(); await after(); return; } if (r.pos) p = r.pos; on = r.online; cap = r.cap; qt = r.qt || qt; continue; }
            await CLOUD.login(id, pw); clearInterval(tick); m.close(); await after(); return;   // 沒有號碼牌（舊伺服器）：照舊重新登入
          } catch (e) {
            if (!m.alive()) { clearInterval(tick); return; }
            if (e.code === 'q_expired') { qt = ''; try { await CLOUD.login(id, pw); clearInterval(tick); m.close(); await after(); return; } catch (e2) { if (e2.code === 'server_full') { qt = e2.qt || ''; p = e2.pos || pos(e2.message); on = e2.online; cap = e2.cap; continue; } e = e2; } }   // 號碼牌過期（例如電腦睡著）：重新排
            if (e.code === 'server_full') { qt = e.qt || qt; p = e.pos || pos(e.message); on = e.online; cap = e.cap; continue; }
            if (e.code === 'network' || e.status >= 500 && e.code !== 'maintenance') { continue; }   // 連線不穩：繼續等，名次保留 30 秒
            clearInterval(tick); m.close(); msg(e.message || '登入失敗'); return;
          }
        }
      };
      loop();
    };
    let aiLoginBusy = false;
    const doLogin = async () => {
      if (aiLoginBusy) return;
      const id = idI.value.trim(), pw = pwI.value;
      if (!/^[A-Za-z0-9_]{2,14}$/.test(id)) { msg('帳號請輸入 2～14 個\n英文字母或數字。'); return; }
      if (!pw) { msg('請輸入密碼。'); return; }
      if (window.CLOUD) { try { await CLOUD.ready; } catch (e) { } }
      if (window.CLOUD && CLOUD.online && !srv()) { let ok = false; try { ok = await CLOUD.recheck(); } catch (e) { } if (!ok) { msg('目前連不上伺服器\n（伺服器忙碌或正在更新）\n請稍等幾秒再按一次登入。\n你的角色都在伺服器上，不會不見。'); return; } }   // 連線版絕不切成單機（以前會顯示空的角色欄）
      if (srv()) {
        const after = async () => { acct = CLOUD.user; try { localStorage.setItem('l1s_lastacct', acct); } catch (e) { } try { await CLOUD.refreshChars(); } catch (e) { msg(e.message); return; } selIdx = 0; selPg = 0; select(); };
        try { await CLOUD.login(id, pw); await after(); }
        catch (e) {
          if (e.code === 'no_account') { msg('帳號「' + id + '」還不存在，\n要用這組密碼建立新帳號嗎？', async () => { try { await CLOUD.register(id, pw); await after(); } catch (e2) { if (e2.code === 'server_full') { queueWait(id, pw, e2.message, after, e2.qt, e2.pos, e2.online, e2.cap); return; } msg(e2.message || '建立帳號失敗'); } }, true); return; }
          if (e.code === 'server_full') { queueWait(id, pw, e.message, after, e.qt, e.pos, e.online, e.cap); return; }
          msg(e.message || '登入失敗'); pwI.value = ''; return;
        }
        return;
      }
      if (isAiCloudMode()) {
        aiLoginBusy = true;
        const aiRes = await aiCloudLogin(id, pw);
        aiLoginBusy = false;
        if (aiRes && aiRes.matched) {
          if (!aiRes.ok) {
            try { if (localStorage.getItem('l1s_lastacct') === id) localStorage.removeItem('l1s_lastpw'); } catch (e) { }
            msg(aiRes.error || '密碼錯誤，\n請重新輸入。'); pwI.value = ''; return;
          }
          acct = id; try { localStorage.setItem('l1s_lastacct', id); localStorage.removeItem('l1s_lastpw'); } catch (e) { }
          selIdx = 0; selPg = 0; select(); return;
        }
      }
      clearAiCloudSession();
      const d = DB.get();
      if (d[id]) { if (d[id].pw !== hash(pw)) { try { if (localStorage.getItem('l1s_lastacct') === id) localStorage.removeItem('l1s_lastpw'); } catch (e) { } msg('密碼錯誤，\n請重新輸入。'); pwI.value = ''; return; } }
      else { d[id] = { pw: hash(pw), chars: [] }; DB.set(d); }
      acct = id; saveAcctPw(id, pw); try { localStorage.setItem('l1s_lastacct', id); localStorage.setItem('l1s_lastpw', pw); } catch (e) { }
      selIdx = 0; selPg = 0; select();
    };
    const changePw = () => msg('更改密碼', async v => {
      if (srv()) { const id = idI.value.trim(); if (!/^[A-Za-z0-9_]{2,14}$/.test(id)) { msg('請先在上面輸入帳號。'); return; } if (!v[1]) { msg('新密碼不可空白。'); return; } try { await CLOUD.changePassword(id, v[0], v[1]); msg('密碼已變更。'); } catch (e) { msg(e.message || '變更失敗'); } return; }
      const d = DB.get(), id = idI.value.trim();
      if (!d[id]) { msg('找不到這個帳號。'); return; }
      if (d[id].pw !== hash(v[0])) { msg('舊密碼錯誤。'); return; }
      if (!v[1]) { msg('新密碼不可空白。'); return; }
      d[id].pw = hash(v[1]); DB.set(d); saveAcctPw(id, v[1]); try { if (localStorage.getItem('l1s_lastacct') === id) localStorage.setItem('l1s_lastpw', v[1]); } catch (e) { } msg('密碼已變更。');
    }, true, [{ pw: 1, ph: '舊密碼' }, { pw: 1, ph: '新密碼' }]);
    const applyDlg = pre => {
      const dim = document.createElement('div'); dim.style.cssText = 'position:fixed;inset:0;z-index:300;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif';
      const SC = Math.min(Math.max(innerHeight / 520, 1), 2.2); const W = 320 * SC, H = 270 * SC;
      const w = document.createElement('div'); w.style.cssText = 'position:relative;width:' + W + 'px;height:' + H + 'px;background:url(' + A2 + 'signup.webp) center/100% 100% no-repeat'; dim.appendChild(w);
      const tt = document.createElement('div'); tt.style.cssText = 'position:absolute;left:0;top:' + (58 * SC) + 'px;width:' + W + 'px;text-align:center;color:#f1e3b8;text-shadow:1px 1px 0 #000;font-size:' + (15 * SC) + 'px'; tt.textContent = '申請新帳號'; w.appendChild(tt);
      const mk = (y, pw, max) => { const f = document.createElement('input'); f.style.cssText = 'position:absolute;left:' + (116 * SC) + 'px;top:' + (y * SC) + 'px;width:' + (160 * SC) + 'px;height:' + (24 * SC) + 'px;background:transparent;border:0;outline:0;color:#f4e9c8;font-size:' + (15 * SC) + 'px;padding:0 6px;box-sizing:border-box'; f.type = pw ? 'password' : 'text'; f.maxLength = max; f.autocomplete = 'off'; w.appendChild(f); return f; };
      const uI = mk(81, 0, 14), p1 = mk(113, 1, 16), p2 = mk(146, 1, 16); uI.value = pre && /^[A-Za-z0-9_]{2,14}$/.test(pre) ? pre : '';
      const er = document.createElement('div'); er.style.cssText = 'position:absolute;left:0;top:' + (176 * SC) + 'px;width:' + W + 'px;text-align:center;color:#ff9a7a;text-shadow:1px 1px 0 #000;font-size:' + (13 * SC) + 'px'; w.appendChild(er);
      const close = () => dim.remove(); let busy = false;
      const go = async () => {
        if (busy) return; const id = uI.value.trim(), a = p1.value, b = p2.value; er.textContent = '';
        if (!/^[A-Za-z0-9_]{2,14}$/.test(id)) { er.textContent = '帳號請輸入 2～14 個英文字母或數字'; return; }
        if (a.length < 1) { er.textContent = '請輸入密碼'; return; }
        if (a !== b) { er.textContent = '兩次輸入的密碼不一樣'; p2.value = ''; return; }
        idI.value = id;
        if (window.CLOUD) { try { await CLOUD.ready; } catch (e) { } }
        if (window.CLOUD && CLOUD.online && !srv()) { let ok = false; try { ok = await CLOUD.recheck(); } catch (e) { } if (!ok) { er.textContent = '目前連不上伺服器，請稍等幾秒再試'; return; } }
        if (srv()) {
          busy = true; er.textContent = '申請中…';
          const after = async () => { acct = CLOUD.user; try { localStorage.setItem('l1s_lastacct', acct); } catch (e) { } try { await CLOUD.refreshChars(); } catch (e) { msg(e.message); return; } selIdx = 0; selPg = 0; select(); };
          try { await CLOUD.register(id, a); close(); msg('帳號「' + id + '」申請完成！', () => { after(); }); }
          catch (e) { busy = false; if (e.code === 'server_full') { close(); msg('帳號「' + id + '」申請完成！\n目前人數已滿，接下來會排隊。', () => queueWait(id, a, e.message, after, e.qt, e.pos, e.online, e.cap)); return; } er.textContent = e.message || '申請失敗'; }
          return;
        }
        const d = DB.get(); if (d[id]) { er.textContent = '這個帳號已經有人用了'; return; }
        d[id] = { pw: hash(a), chars: [] }; DB.set(d); saveAcctPw(id, a); close();
        msg('帳號「' + id + '」申請完成！', () => { acct = id; try { localStorage.setItem('l1s_lastacct', id); localStorage.setItem('l1s_lastpw', a); } catch (e) { } selIdx = 0; selPg = 0; select(); });
      };
      const mkb = (src, cx, fn) => { const bb = document.createElement('img'); bb.src = A + src + '.png'; bb.style.cssText = 'position:absolute;left:' + (cx * SC) + 'px;top:' + (196 * SC) + 'px;height:' + (30 * SC) + 'px;cursor:pointer;filter:drop-shadow(1px 1px 0 #000)'; bb.draggable = false; bb.onmouseenter = () => bb.style.filter = 'drop-shadow(1px 1px 0 #000) brightness(1.3)'; bb.onmouseleave = () => bb.style.filter = 'drop-shadow(1px 1px 0 #000)'; bb.onclick = e => { e.stopPropagation(); fn(); }; w.appendChild(bb); };
      mkb('820c', 44, go); mkb('822c', 176, close);
      uI.onkeydown = e => { if (e.key === 'Enter') p1.focus(); }; p1.onkeydown = e => { if (e.key === 'Enter') p2.focus(); }; p2.onkeydown = e => { if (e.key === 'Enter') go(); };
      root.appendChild(dim); setTimeout(() => (uI.value ? p1 : uI).focus(), 50);
    };
    const pbtn = (cx, cy, txt, id, fn) => { const d = document.createElement('div'); d.id = id; d.setAttribute('role', 'button'); d.tabIndex = 0; d.setAttribute('aria-label', txt); d.style.cssText = 'position:absolute;left:' + PX(cx - 6) + 'px;top:' + PY(cy - 3) + 'px;width:' + PX(12) + 'px;height:' + PY(6) + 'px;box-sizing:border-box;display:flex;align-items:center;justify-content:center;text-align:center;cursor:pointer;color:#f3d98b;font-weight:bold;font-size:27px;letter-spacing:3px;text-shadow:0 1px 2px #000,0 0 8px #000'; d.textContent = txt; d.onmouseenter = () => d.style.filter = 'brightness(1.35)'; d.onmouseleave = () => d.style.filter = ''; d.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); fn(); } }; d.onclick = e => { e.stopPropagation(); fn(); }; st.appendChild(d); return d; };
    pbtn(73.2, 69.28, '登入', 'lgLoginBtn', doLogin);
    pbtn(88.4, 69.28, '創建帳號', 'lgSignupBtn', () => applyDlg(idI.value.trim()));
    pbtn(73.2, 79.48, '修改密碼', 'lgChangePwBtn', changePw);
    pbtn(88.4, 79.48, '離開', 'lgQuitBtn', () => msg('要結束遊戲嗎？', () => { try { window.close(); } catch (e) { } location.href = 'about:blank'; }, true));
    if (!window.L1S_API) {
      const mgrBtn = document.createElement('div');
      mgrBtn.style.cssText = 'position:absolute;left:' + PX(73.2 - 6) + 'px;top:' + PY(85.2) + 'px;width:' + PX(27.2) + 'px;height:' + PY(4.8) + 'px;display:flex;align-items:center;justify-content:center;cursor:pointer;font-size:20px;font-weight:bold;color:#f3d98b;text-shadow:1px 1px 0 #000;border:1.5px solid #b79a55;border-radius:6px;background:rgba(20,14,8,.82);box-sizing:border-box';
      mgrBtn.textContent = '👤 管理本機帳號（清理存檔）';
      mgrBtn.onmouseenter = () => mgrBtn.style.background = 'rgba(120,90,30,.75)';
      mgrBtn.onmouseleave = () => mgrBtn.style.background = 'rgba(20,14,8,.82)';
      mgrBtn.onclick = ev => { ev.stopPropagation(); if (srv()) { msg('連線模式不提供本機帳號刪除。'); return; } openAcctManager(idI, pwI); };
      st.appendChild(mgrBtn);
    }
    idI.onkeydown = e => { if (e.key === 'Enter') pwI.focus(); };
    pwI.onkeydown = e => { if (e.key === 'Enter') doLogin(); };
    setTimeout(() => (last ? pwI : idI).focus(), 50);
    try { if (sessionStorage.getItem('l1s_idlekick')) { sessionStorage.removeItem('l1s_idlekick'); setTimeout(() => msg('您在村莊閒置超過 5 分鐘，\n已自動登出（進度已存檔）。\n要繼續玩請重新登入。'), 300); } } catch (e) { }
    if (window.CLOUD && !CLOUD._shown) { CLOUD._shown = true; CLOUD.ready.then(async () => { if (CLOUD.mode === 'server' && CLOUD.resumed && CLOUD.user) { try { await CLOUD.refreshChars(); acct = CLOUD.user; selIdx = 0; selPg = 0; select(); } catch (e) { } } }); }   // 已登入過：直接進選角
  }

  // ---------- 2. 選擇角色（四個拱門） ----------
  const SLX = [14, 174, 334, 496], SLN = ['100', '101', '102', '103'];
  const SLC = ['100c', '101c', '102c', '103c'], SLH = ['100h', '101h', '102h', '103h'];
  let selPg = 0;   // 選角分頁：每頁 4 個拱門，共 2 頁（最多 8 隻）
  function select() {
    window.__lgStep = 'select';
    if (PTV()) { selectPT(); return; }
    clear(); view('select', 0.95, SLX[selIdx % 4] + 66, 260);
    I('105n', 0, 0);
    const cs = chars();
    if (selIdx >= cs.length) selIdx = Math.max(0, cs.length - 1);
    window.__lgSelChar = (cs[selIdx] && cs[selIdx].name) || '';
    if (!(selPg === 0 || selPg === 1)) selPg = 0;
    for (let j = 0; j < 4; j++) {
      const i = selPg * 4 + j, c = cs[i];
      if (c) {
        const h = E('div', 'lgsl', SLX[j], 0);
        h.setAttribute('role', 'button'); h.tabIndex = 0; h.dataset.charName = c.name; h.setAttribute('aria-label', '選擇角色：' + c.name);
        h.onclick = () => { const t = Date.now(); if (i === selIdx && t - (window.__lastSelClick || 0) < 600) { window.__lastSelClick = 0; enter(); return; } window.__lastSelClick = t; selIdx = i; createVoice(c.cls || 'elf', c.sex); select(); };   // 點一下選角；0.6 秒內再點同一個＝進入（畫面每次選取都會重畫，瀏覽器的雙擊事件會失效，所以自己算）
        fig(SLX[j], 0, { v: i === selIdx }, c.sex, c.cls || 'elf', true);
        if (i === selIdx) { const r = E('div', '', SLX[j] - 2, 6, S); r.style.cssText += 'width:136px;height:266px;border:1px solid #d9b45a;border-radius:70px 70px 6px 6px;pointer-events:none;box-shadow:0 0 10px #d9b45a88 inset'; }
      } else {
        const im = I(SLC[j], SLX[j], 0); im.classList.add('lgb'); im.alt = '建立新角色'; im.setAttribute('role', 'button'); im.setAttribute('aria-label', '建立新角色');
        im.onmouseenter = () => im.src = A + SLH[j] + '.png'; im.onmouseleave = () => im.src = A + SLC[j] + '.png';
        im.onclick = () => create();
      }
    }
    const cur = cs[selIdx];
    if (cur) {
      const st = cur.stats || BASE;
      const L = (v, x, y) => T(String(v), x, y, S, 'font-size:12px;line-height:16px;color:#f1e3b8');
      L(cur.name, 170, 296); L('無', 170, 314); L((CBYKEY[cur.cls || 'elf'] || CLS[2])[0], 170, 340); L('中立', 170, 359);
      L(100, 170, 396); L(40, 170, 415); L(10, 170, 439);
      L(charLvOf(acct, cur), 405, 314);
      ['str', 'dex', 'con', 'wis', 'cha', 'int'].forEach((k, i) => L(st[k], 405, 349 + i * 18));
    }
    OK(110, 490, () => enter(), null, { id: 'lgEnterBtn', label: '確定', title: '確定（進入遊戲）' });
    NO(210, 490, () => login(true), null, { id: 'lgBackLoginBtn', label: '取消', title: '返回登入畫面' });
    B(['308h', '308h', '308h'], 330, 490, () => {
      if (!cur) { msg('請先選擇要刪除的角色。'); return; }
      delChar(cur);
    }, null, { id: 'lgDelCharBtn', label: '刪除角色' });
    if (!srv()) {
      const rb = E('div', 'lgb', 404, 488, S); rb.textContent = '改名';
      rb.style.cssText += 'padding:2px 9px;height:20px;line-height:20px;font-size:12px;font-weight:bold;color:#ffd96a;background:rgba(44,32,14,.92);border:1px solid #b79a55;border-radius:4px;text-shadow:1px 1px 0 #000';
      rb.onmouseenter = () => rb.style.filter = 'brightness(1.25)'; rb.onmouseleave = () => rb.style.filter = '';
      rb.onclick = e => { e.stopPropagation(); renameChar(cur, selIdx); };
    }
    {
      const _showCopyRes = (ok, url, ac) => {
        if (ok) msg('已複製「' + ac + '」7天免密登入連結！\n下次用該網址即可免輸密碼直接選角。');
        else { try { prompt('複製「' + ac + '」7 天免密登入連結：', url); } catch (e) { msg('請複製此 7 天免密連結：\n' + url); } }
      };
      if (getAiCloudSession()) {
        const lb = E('div', 'lgb', 462, 513, S);
        lb.id = 'lgCopyAiLinkBtn';
        lb.setAttribute('role', 'button'); lb.tabIndex = 0;
        lb.textContent = '🔑 複製免密連結';
        lb.title = '複製此帳號 7 天免密登入網址（#aitk=）';
        lb.style.cssText += 'width:166px;height:22px;line-height:20px;text-align:center;font-size:12px;font-weight:bold;box-sizing:border-box;border-radius:4px;text-shadow:1px 1px 0 #000;color:#ffe699;background:rgba(30,58,34,.94);border:1px solid #6fbf73';
        lb.onclick = e => { e.stopPropagation(); aiCopyMagicLink(_showCopyRes); };
      }
      const sk = skinMode();
      const sb = E('div', 'lgb', 462, 487, S);
      sb.textContent = sk === 'new' ? '外觀：新版造型 ⇄' : '外觀：經典舊版 ⇄';
      sb.title = '切換角色與游標外觀（原網站新版造型／經典舊版原圖）';
      sb.style.cssText += 'width:166px;height:22px;line-height:20px;text-align:center;font-size:12px;font-weight:bold;box-sizing:border-box;border-radius:4px;text-shadow:1px 1px 0 #000;'
        + (sk === 'new' ? 'color:#ffe699;background:rgba(68,46,16,.94);border:1px solid #d9b45a' : 'color:#cfe8ff;background:rgba(22,38,58,.94);border:1px solid #6b9cc8');
      sb.onmouseenter = () => sb.style.filter = 'brightness(1.25)'; sb.onmouseleave = () => sb.style.filter = '';
      sb.onclick = e => { e.stopPropagation(); setSkinMode(sk === 'new' ? 'classic' : 'new'); select(); };
    }
    { // 分頁：第 1 頁＝角色 1～4，第 2 頁＝角色 5～8
      const goPg = p => { selPg = p; const f = p * 4; if (cs[f]) selIdx = f; select(); };
      [0, 1].forEach(p => { const on = selPg === p, b = T((on ? '● ' : '○ ') + '第 ' + (p + 1) + ' 頁', 452 + p * 86, 466, S, 'cursor:pointer;font-size:14px;font-weight:bold;color:' + (on ? '#ffd96a' : '#a89c78') + ';text-shadow:1px 1px 0 #000'); b.style.pointerEvents = 'auto'; b.onclick = e => { e.stopPropagation(); goPg(p); }; });
    }
    if (PTV()) T('◀ 左右拖曳畫面，可以看其他角色與資料 ▶', 60, 8, S, 'color:#e8c872;font-size:13px');
  }
  function delChar(cur) {
    msg('確定要刪除角色\n「' + cur.name + '」嗎？\n刪除後無法復原。', async () => { if (srv()) { try { await CLOUD.deleteChar(cur.name); wipeChar(cur.name); await CLOUD.refreshChars(); } catch (e) { msg(e.message || '刪除失敗'); return; } selIdx = 0; selPg = 0; select(); return; } const a = chars(); const dn = (a[selIdx] || {}).name; a.splice(selIdx, 1); saveChars(a); if (dn) wipeChar(dn); selIdx = 0; selPg = 0; select(); }, true);
  }

  // ---------- 手機直立專用選角：一次一個角色，左右滑換人／建立角色 ----------
  let ptPg = 0;
  function selectPT() {
    clear(); view('selectpt', 0.5, 320, 260, true);
    const cs = chars(); if (selIdx >= cs.length) selIdx = Math.max(0, cs.length - 1);
    const canNew = cs.length < 8, np = cs.length + (canNew ? 1 : 0);
    let pg = Math.min(Math.max(0, selIdx), np - 1);
    const H = innerHeight, W = innerWidth;
    const pz = Math.min(1, (W - 12) / 360), pnH = 230 * pz, btH = 21 * 1.5 + 26, hdH = 40;
    const archH = Math.max(200, Math.min(420, H - hdH - pnH - btH - 40)), k = archH / 266, archW = 162 * k;
    const R = document.createElement('div'); R.id = 'lgP';
    R.style.cssText = 'position:absolute;inset:0;z-index:5;display:flex;flex-direction:column;align-items:center;background:#000;color:#f1e3b8;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;touch-action:pan-y;overflow:hidden';
    root.appendChild(R);
    const hd = document.createElement('div'); hd.style.cssText = `height:${hdH}px;line-height:${hdH}px;font-size:16px;font-weight:bold;color:#ffd96a;text-shadow:1px 1px 0 #000;flex:none`; R.appendChild(hd);
    const vp = document.createElement('div'); vp.style.cssText = `position:relative;width:100%;height:${archH}px;overflow:hidden;flex:none`; R.appendChild(vp);
    const tr = document.createElement('div'); tr.style.cssText = `position:absolute;left:0;top:0;height:100%;width:${np * 100}%;display:flex;transition:transform .25s ease`; vp.appendChild(tr);
    for (let i = 0; i < np; i++) {
      const pgd = document.createElement('div'); pgd.style.cssText = `width:${100 / np}%;height:100%;display:flex;justify-content:center;align-items:flex-start`; tr.appendChild(pgd);
      // 原版拱門：直接取選角背景（105n）的第二個拱門
      const arch = document.createElement('div'); arch.style.cssText = `position:relative;flex:none;width:162px;height:266px;zoom:${k};background:url(${A}105n.png) -160px 0 no-repeat;overflow:hidden`; pgd.appendChild(arch);
      const c = cs[i];
      if (c) {
        const w = document.createElement('div'); w.style.cssText = 'position:absolute;left:14px;top:0;width:132px;height:292px;pointer-events:none'; arch.appendChild(w);
        const f = fig(0, 0, { get v() { return i === pg; } }, c.sex, c.cls || 'elf', true); w.appendChild(f);
      } else {
        const im = document.createElement('img'); im.src = A + SLC[1] + '.png'; im.style.cssText = 'position:absolute;left:14px;top:0;cursor:pointer'; im.draggable = false; arch.appendChild(im);
        im.onmouseenter = () => im.src = A + SLH[1] + '.png'; im.onmouseleave = () => im.src = A + SLC[1] + '.png';
        arch.style.cursor = 'pointer'; arch.onclick = () => create();
      }
    }
    // 原版資料框（取自選角畫面的金色花邊），標籤用文字
    const pw = document.createElement('div'); pw.style.cssText = `width:${360 * pz}px;height:${pnH}px;margin-top:6px;flex:none`; R.appendChild(pw);
    const pn = document.createElement('div'); pn.style.cssText = `position:relative;width:360px;height:230px;zoom:${pz};background:url(${A}ptp.png) 0 0/100% 100%`; pw.appendChild(pn);
    const fr = document.createElement('img'); fr.src = A + 'ptf.png'; fr.draggable = false; fr.style.cssText = 'position:absolute;left:0;top:0;width:360px;height:230px;pointer-events:none'; pn.appendChild(fr);
    const tx = document.createElement('div'); tx.style.cssText = 'position:absolute;left:26px;right:26px;top:22px;bottom:22px;display:grid;grid-template-columns:1fr 1fr;column-gap:22px;align-content:space-between;font-size:14px;line-height:20px;text-shadow:1px 1px 0 #000'; pn.appendChild(tx);
    const bt = document.createElement('div'); bt.style.cssText = 'display:flex;flex-wrap:wrap;justify-content:center;gap:10px;margin-top:auto;margin-bottom:12px;flex:none;align-items:center'; R.appendChild(bt);
    const mk = (ids, fn, meta) => { const b = B(ids, 0, 0, fn, bt, meta); b.style.position = 'static'; b.style.zoom = '1.5'; return b; };
    const bEnter = mk([820, '820h', '820h'].map((v, i) => i ? v : '820c'), () => enter(), { id: 'lgEnterBtn', label: '確定', title: '確定（進入遊戲）' }); mk(['822c', '822h', '822h'], () => login(true), { id: 'lgBackLoginBtn', label: '取消' }); const bDel = mk(['308h', '308h', '308h'], () => { const c = cs[pg]; if (c) delChar(c); }, { id: 'lgDelCharBtn', label: '刪除角色' });
    const bRen = document.createElement('div'); bRen.textContent = '改名'; bRen.style.cssText = 'display:none;zoom:1.5;padding:0 10px;height:21px;line-height:21px;font-size:12px;font-weight:bold;color:#ffd96a;background:rgba(44,32,14,.92);border:1px solid #b79a55;border-radius:4px;cursor:pointer;text-shadow:1px 1px 0 #000';
    bRen.onclick = e => { e.stopPropagation(); const c = cs[pg]; if (c) renameChar(c, pg); };
    if (!srv()) bt.appendChild(bRen);
    {
      const _showCopyRes = (ok, url, ac) => {
        if (ok) msg('已複製「' + ac + '」7天免密登入連結！\n下次用該網址即可免輸密碼直接選角。');
        else { try { prompt('複製「' + ac + '」7 天免密登入連結：', url); } catch (e) { msg('請複製此 7 天免密連結：\n' + url); } }
      };
      if (getAiCloudSession()) {
        const lb = E('div', 'lgb', 462, 513, S);
        lb.id = 'lgCopyAiLinkBtn';
        lb.setAttribute('role', 'button'); lb.tabIndex = 0;
        lb.textContent = '🔑 複製免密連結';
        lb.title = '複製此帳號 7 天免密登入網址（#aitk=）';
        lb.style.cssText += 'width:166px;height:22px;line-height:20px;text-align:center;font-size:12px;font-weight:bold;box-sizing:border-box;border-radius:4px;text-shadow:1px 1px 0 #000;color:#ffe699;background:rgba(30,58,34,.94);border:1px solid #6fbf73';
        lb.onclick = e => { e.stopPropagation(); aiCopyMagicLink(_showCopyRes); };
      }
      const sk = skinMode();
      const bSkin = document.createElement('div');
      bSkin.textContent = sk === 'new' ? '外觀:新版 ⇄' : '外觀:經典 ⇄';
      bSkin.style.cssText = 'zoom:1.35;padding:0 8px;height:22px;line-height:20px;box-sizing:border-box;font-size:12px;font-weight:bold;border-radius:4px;cursor:pointer;text-shadow:1px 1px 0 #000;'
        + (sk === 'new' ? 'color:#ffe699;background:rgba(68,46,16,.94);border:1px solid #d9b45a' : 'color:#cfe8ff;background:rgba(22,38,58,.94);border:1px solid #6b9cc8');
      bSkin.onclick = e => { e.stopPropagation(); setSkinMode(sk === 'new' ? 'classic' : 'new'); selectPT(); };
      bt.appendChild(bSkin);
    }
    if (getAiCloudSession()) {
      const bLk = document.createElement('div');
      bLk.id = 'lgCopyAiLinkBtn';
      bLk.setAttribute('role', 'button'); bLk.tabIndex = 0;
      bLk.textContent = '🔑 複製免密連結';
      bLk.style.cssText = 'zoom:1.35;padding:0 8px;height:22px;line-height:20px;box-sizing:border-box;font-size:12px;font-weight:bold;border-radius:4px;cursor:pointer;text-shadow:1px 1px 0 #000;color:#ffe699;background:rgba(30,58,34,.94);border:1px solid #6fbf73';
      bLk.onclick = e => {
        e.stopPropagation();
        aiCopyMagicLink((ok, url, ac) => {
          if (ok) msg('已複製「' + ac + '」7天免密登入連結！\n下次用該網址即可免輸密碼直接選角。');
          else { try { prompt('複製「' + ac + '」7 天免密登入連結：', url); } catch (ex) { msg('請複製此 7 天免密連結：\n' + url); } }
        });
      };
      bt.appendChild(bLk);
    }
    const row = (a, b, col) => `<div style="display:flex;justify-content:space-between"><span style="color:${col || '#e8c872'}">${a}</span><span style="color:#f4ecd0">${b}</span></div>`;
    const upd = () => {
      const c = cs[pg]; tr.style.transform = `translateX(${-pg * 100 / np}%)`;
      hd.innerHTML = (c ? c.name : '建立新角色') + '　<span style="font-size:12px;color:#a89c78;font-weight:normal">' + (pg + 1) + ' / ' + np + '　◀ 左右滑動 ▶</span>';
      if (c) {
        selIdx = pg; window.__lgSelChar = c.name || ''; const st = c.stats || BASE;
        pw.style.visibility = 'visible'; bEnter.style.display = ''; bDel.style.display = ''; if (!srv()) bRen.style.display = '';
        tx.innerHTML = row('角色名稱', c.name) + row('等級', charLvOf(acct, c)) + row('血盟', '無') + row('種族職業', (CBYKEY[c.cls || 'elf'] || CLS[2])[0]) + row('相性', '中立') + row('力量', st.str) + row('體力', 100, '#e89a9a') + row('敏捷', st.dex) + row('魔力', 40, '#8fb0f0') + row('體質', st.con) + row('防禦', 10) + row('精神', st.wis) + row('魅力', st.cha) + row('智力', st.int);
      } else { pw.style.visibility = 'hidden'; bEnter.style.display = 'none'; bDel.style.display = 'none'; bRen.style.display = 'none'; }
    };
    const go = n => { pg = Math.max(0, Math.min(np - 1, n)); const c = cs[pg]; if (c) createVoice(c.cls || 'elf', c.sex); upd(); };
    let sx = 0, sy = 0, dx = 0, on = false, lock = 0;
    const st0 = e => { const t = e.touches ? e.touches[0] : e; sx = t.clientX; sy = t.clientY; dx = 0; on = true; lock = 0; tr.style.transition = 'none'; };
    const mv = e => { if (!on) return; const t = e.touches ? e.touches[0] : e; dx = t.clientX - sx; const dy = t.clientY - sy; if (!lock && Math.hypot(dx, dy) > 8) lock = Math.abs(dx) > Math.abs(dy) ? 1 : 2; if (lock === 1) { tr.style.transform = `translateX(${-pg * W + dx}px)`; } };
    const en = () => { if (!on) return; on = false; tr.style.transition = 'transform .25s ease'; if (lock === 1 && Math.abs(dx) > Math.min(60, W * 0.15)) go(pg + (dx < 0 ? 1 : -1)); else upd(); };
    for (const el of [vp, pw, hd]) {
      el.addEventListener('touchstart', e => { e.stopPropagation(); st0(e); }, { passive: true });
      el.addEventListener('touchmove', e => { e.stopPropagation(); mv(e); }, { passive: true });
      el.addEventListener('touchend', en); el.addEventListener('touchcancel', en);
      el.addEventListener('mousedown', e => { e.stopPropagation(); st0(e); });
    }
    window.addEventListener('mousemove', e => { if (on) mv(e); }); window.addEventListener('mouseup', en);
    vp.addEventListener('click', e => { if (lock === 1) e.stopPropagation(); }, true);
    upd();
  }
  function enter() {
    const c = chars()[selIdx];
    if (!c) { msg('請先選擇角色，\n或建立新角色。'); return; }
    { const cc = CBYKEY[c.cls || 'elf']; if (cc && !cc[3]) { msg('這個職業\n等待更新\n暫無開放'); return; } }   // 未開放職業的既有角色也先鎖住
    if (window.__entering) return; window.__entering = 1;
    { const w = document.createElement('div'); w.id = 'enterLoad'; w.style.cssText = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:100000;background:rgba(0,0,0,.78);border:1px solid #b79a55;color:#ffd96a;font:bold 18px "Microsoft JhengHei",sans-serif;padding:16px 28px;border-radius:6px;text-shadow:1px 1px 0 #000;pointer-events:none'; w.textContent = '進入遊戲中，載入資料請稍候…'; document.body.appendChild(w); setTimeout(() => { try { w.remove(); } catch (e) { } window.__entering = 0; }, 45000); }
    if (srv()) { CLOUD.attach(acct, c.name); CLOUD.loadChar(c.name).then(() => enter2(c)).catch(e => { enterDone(); msg(e.message || '讀取角色失敗'); }); return; }
    enter2(c);
  }
  function enterDone() { window.__entering = 0; const w = document.getElementById('enterLoad'); if (w) w.remove(); }
  function enter2(c) {
    window.__l1sAcct = acct; window.__l1sName = c.name;
    try { sessionStorage.setItem('l1s_tab_acct', acct); sessionStorage.setItem('l1s_tab_name', c.name); } catch (e) { }
    try { if (!isAiCloudMode()) { localStorage.setItem('l1s_name', c.name); localStorage.setItem('l1s_acct', acct); } if (c.fresh || srv()) localStorage.setItem('l1s_fresh@' + acct + '@' + c.name, '1'); } catch (e) { }
    window.__cs = Object.assign({}, c.stats || BASE);
    const key = c.cls || 'elf'; let pre = Promise.resolve(); window.__ck = key; window.__sex = c.sex ? 'F' : 'M'; try { SND.preDeath(); } catch (e) { }
    try {
      if (key === 'elf' || typeof CLSDATA === 'undefined' || !CLSDATA[key]) { delete DATA.player.wmap; Object.assign(DATA.player, c.sex && typeof FEMALE !== 'undefined' ? FEMALE : MALE); }
      else { const d = CLSDATA[key][c.sex ? 'F' : 'M']; META[d.gfx] = CLSMETA[d.gfx]; if (d.shadow) META[d.shadow] = CLSMETA[d.shadow]; Object.assign(DATA.player, { gfx: d.gfx, shadow: d.shadow, acts: d.acts, wmap: d.wmap }); pre = window.__loadGfx ? Promise.all([window.__loadGfx(d.gfx), d.shadow ? window.__loadGfx(d.shadow) : null]) : pre; }
    } catch (e) { }
    pre.then(() => { const b = document.getElementById('btnStart'); if (b) b.click(); root.style.display = 'none'; stopAnim(); setTimeout(enterDone, 2500); });   // 進村莊之後才收起登入畫面，不會先閃出野外
  }

  // ---------- 3. 創角色（職業＋能力值＋名字，同一個畫面） ----------
  const CATYPE = { 0: [[18, 10, 12, 10, 12, 13], [13, 10, 18, 10, 11, 13], [16, 10, 10, 10, 11, 18]], 1: [[20, 12, 14, 8, 9, 12], [16, 12, 18, 8, 9, 12], [18, 13, 15, 8, 9, 12]], 2: [[11, 18, 13, 12, 12, 9], [11, 15, 13, 12, 15, 9], [18, 12, 12, 12, 12, 9]], 3: [[8, 7, 16, 18, 18, 8], [8, 7, 18, 18, 16, 8], [18, 7, 18, 12, 12, 8]], 4: [[18, 15, 12, 11, 10, 9], [12, 15, 18, 11, 10, 9], [18, 17, 8, 11, 12, 9]], 5: [[18, 11, 15, 11, 12, 8], [15, 11, 18, 11, 12, 8], [15, 11, 17, 11, 13, 8]], 6: [[11, 10, 12, 18, 16, 8], [16, 10, 16, 12, 13, 8], [18, 10, 15, 12, 12, 8]] };
  let draft;
  function create() {
    if (chars().length >= 8) { msg('角色數量已達上限。'); return; }
    draft = { cls: 2, sex: 0, stats: Object.assign({}, CLS[2][6]) }; createScene();
  }
  function createScene() {
    window.__lgStep = 'create';
    clear(); view('create', 1.0, 445, 260);
    try { const CK = { '王族': 'royal', '騎士': 'knight', '妖精': 'elf', '法師': 'mage', '黑暗妖精': 'darkelf', '龍騎士': 'dk', '幻術師': 'ill' }[CLS[draft.cls][0]]; if (CK && AUDIO_MUSIC.create[CK]) SND.music([AUDIO_MUSIC.create[CK]]); } catch (e) { }
    // 版面座標＝原版 13081901 創角畫面截圖量測（640×480），背景＝原版圖 2196c
    I('2196c', 0, 0);
    const k = CLS[draft.cls], ORDC = { '王族': 0, '騎士': 1, '妖精': 2, '法師': 3, '黑暗妖精': 4, '龍騎士': 5, '幻術師': 6 }[k[0]] || 0;
    if (k[3] || k[5]) { const f = fig(402, -27, { v: 1 }, draft.sex, k[4]); f.style.mixBlendMode = 'screen'; f.style.transformOrigin = '50% 100%'; f.style.transform = 'scale(.78)'; createVoice(k[4], draft.sex); }
    const st = draft.stats, BASE = k[6], BONUS = k[7], rem = () => BONUS - SL.reduce((a, [q]) => a + st[q] - BASE[q], 0);
    const infoBox = E('div', '', 24, 42, S); infoBox.style.cssText += 'width:282px;height:248px;display:flex;flex-direction:column;background:rgba(16,12,8,.78);border:1px solid #6e5830;border-radius:4px;padding:6px 8px;box-sizing:border-box;z-index:2';
    const infoHd = document.createElement('div'); infoHd.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:4px;padding-bottom:4px;border-bottom:1px solid #5a4624;flex:none'; infoBox.appendChild(infoHd);
    const infoNm = document.createElement('div'); infoNm.style.cssText = 'font-size:15px;font-weight:bold;color:#f3d98b;letter-spacing:2px;white-space:nowrap'; infoNm.textContent = k[0]; infoHd.appendChild(infoNm);
    const tabWrap = document.createElement('div'); tabWrap.style.cssText = 'display:flex;gap:3px;flex-wrap:wrap;justify-content:flex-end'; infoHd.appendChild(tabWrap);
    const infoBody = document.createElement('div'); infoBody.style.cssText = 'flex:1 1 auto;overflow-y:auto;padding-top:5px;padding-right:3px;font-size:11px;line-height:1.48;color:#efe3c0;scrollbar-width:thin;pointer-events:auto'; infoBox.appendChild(infoBody);
    ['touchstart', 'mousedown', 'wheel'].forEach(ev => infoBody.addEventListener(ev, e => e.stopPropagation(), { passive: true }));
    const TABS = [['all', '總覽'], ['excl', '專屬技能'], ['gen', '通用卡片'], ['grow', '能力升級']];
    function renderInfo() {
      const it = INTRO[k[0]] || ['', ''], ci = CLS_INFO[k[4]] || { excl: [], grow: '' };
      tabWrap.innerHTML = '';
      TABS.forEach(([id, lb]) => {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = lb;
        const on = infoTab === id;
        b.style.cssText = 'cursor:pointer;padding:1px 5px;font-size:10.5px;border-radius:3px;border:1px solid ' + (on ? '#e0b860' : '#5a4624') + ';background:' + (on ? '#5c4318' : '#231b10') + ';color:' + (on ? '#ffe9a8' : '#c8b992');
        b.onclick = e => { e.stopPropagation(); infoTab = id; renderInfo(); };
        tabWrap.appendChild(b);
      });
      const rgS = a => a[0] === a[1] ? String(a[0]) : a[0] + '~' + a[1];
      const hpG = typeof STAT !== 'undefined' && STAT.hpUp ? rgS(STAT.hpUp(ORDC, st.con)) : '-';
      const mpG = typeof STAT !== 'undefined' && STAT.mpUp ? rgS(STAT.mpUp(ORDC, st.wis)) : '-';
      const icImg = (id, sz) => '<img src="' + GH_ASSETS + 'spell/' + id + '.png" alt="" style="width:' + sz + 'px;height:' + sz + 'px;object-fit:contain;border:1px solid #6e5830;border-radius:3px;background:#120d06;flex:none;image-rendering:pixelated" onerror="this.style.display=\'none\'">';
      const row = (n, d, ics) => {
        const ih = (ics && ics.length) ? '<div style="display:flex;flex-wrap:wrap;gap:2px;margin-top:3px">' + ics.map(id => icImg(id, 22)).join('') + '</div>' : '';
        return '<div style="margin-bottom:4px;padding:4px 5px;background:rgba(0,0,0,.38);border-left:2px solid #b58d3d"><div style="display:flex;align-items:flex-start;gap:6px">' + (ics && ics.length === 1 ? icImg(ics[0], 26) : '') + '<div style="flex:1;min-width:0"><div style="color:#ffd97d;font-weight:bold">' + n + '</div><div style="color:#dfd4b2">' + d + '</div>' + (ics && ics.length > 1 ? ih : '') + '</div></div></div>';
      };
      if (infoTab === 'all') {
        const uniqIcs = [...new Set(ci.excl.flatMap(x => x[2] || []))].slice(0, 10);
        infoBody.innerHTML = '<div style="white-space:pre-wrap;margin-bottom:4px">' + it[0] + '</div>'
          + '<div style="white-space:pre-wrap;color:#e8c872;font-size:10.5px;margin-bottom:5px">' + it[1] + '</div>'
          + '<div style="color:#9fd8ff;font-weight:bold;margin:4px 0 3px">▶ 專屬技能卡（' + ci.excl.length + ' 項｜點「專屬技能」看細節）</div>'
          + '<div style="display:flex;flex-wrap:wrap;gap:3px;margin-bottom:4px">' + uniqIcs.map(id => icImg(id, 22)).join('') + '</div>'
          + '<div style="color:#e6dcc0;margin-bottom:4px">' + ci.excl.map(x => x[0].split('（')[0]).join('、') + '</div>'
          + '<div style="color:#9fd8ff;font-weight:bold;margin:3px 0 2px">▶ 每級升級成長</div>'
          + '<div style="color:#ffe29a">初始 HP 100 / MP 40｜永久升級：每級 HP +' + hpG + '、MP +' + mpG + '</div>'
          + '<div style="color:#cfc29e;font-size:10.5px">' + ci.grow + '</div>';
      } else if (infoTab === 'excl') {
        infoBody.innerHTML = ci.excl.map(([n, d, ics]) => row(n, d, ics)).join('');
      } else if (infoTab === 'gen') {
        infoBody.innerHTML = GEN_CARDS.map(([n, d, ics]) => row(n, d, ics)).join('');
      } else {
        const O = typeof STAT !== 'undefined' ? STAT.orig(ORDC, st) : {};
        infoBody.innerHTML = row('目前創角素質總覽', '力 ' + st.str + '｜敏 ' + st.dex + '｜體 ' + st.con + '｜精 ' + st.wis + '｜智 ' + st.int + '｜魅 ' + st.cha)
          + row('每級永久升級成長（Lv1→50）', '目前體質每級 HP +' + hpG + '、目前精神每級 MP +' + mpG + '。<br>' + ci.grow)
          + row('永久素質／天賦樹每點效果', '力量：近傷 +1%｜敏捷：遠傷 +1%｜智力：技能／魔法傷 +1%｜精神：每秒回盾 +0.025%｜體質：每秒回血 +0.025%｜魅力：吸寶距離 +3%')
          + row('創角門檻原始加成（即時計算）', '近傷 +' + (O.dmg || 0) + '／近命 +' + (O.hit || 0) + '｜遠傷 +' + (O.bowDmg || 0) + '／遠命 +' + (O.bowHit || 0) + '｜魔攻 +' + (O.magicDmg || 0) + '／魔暴 +' + (O.magicCrit || 0) + '%｜AC -' + (O.ac || 0) + '｜MR +' + (O.mr || 0) + '%｜迴避 +' + (O.er || 0));
      }
    }
    renderInfo();
    // 基本點數加成表（標題與格線在背景圖內；這裡只放項目名稱）
    const LB1 = ['遠距離命中', '遠距離攻擊力', '近距離命中', '近距離攻擊力', '升級體力成長量', '升級護盾成長量', '體力回復量', '護盾回復量'];
    const LB2 = ['魔法命中', '魔法攻擊力', '魔法暴擊率', '護盾消耗', '額外迴避率', '額外魔法防禦', '負重能力', '額外防禦'];
    LB1.forEach((t, i) => T(t, 25, 313 + i * 16, S, 'font-size:12px;line-height:16px;color:#e9dcb6'));
    LB2.forEach((t, i) => T(t, 165, 313 + i * 16, S, 'font-size:12px;line-height:16px;color:#e9dcb6'));
    CLS.forEach((c, i) => {
      if (i > 6) return; const sel = i === draft.cls, SLOT = [[0, 0], [0, 1], [1, 0], [1, 1], [0, 2], [0, 3], [1, 2]][i], x = SLOT[0] ? 572 : 330, r = SLOT[1], hh = String(c[1]).endsWith('c') ? 38 : 48, y = 40 + r * 52 + (48 - hh) / 2;   // 職業圖示：左 4 個、右 3 個，直排在人物兩側
      const w = E('div', 'lgb', x, y); w.style.cssText += 'width:44px;height:' + (String(c[1]).endsWith('c') ? '38' : '48') + 'px;overflow:hidden'; w.title = c[0];
      const e = I(sel ? c[2] : c[1], 0, 0, w); e.style.width = (String(c[1]).endsWith('c') ? '44px' : '46px'); e.style.mixBlendMode = 'screen';
      w.onclick = () => { if (!c[3]) { msg('等待更新\n暫無開放'); return; } draft.cls = i; draft.stats = Object.assign({}, CLS[i][6]); createScene(); };
    });
    const nums = {}, rm = E('div', 'lgst', 468, 332, S); rm.style.fontSize = '13px';
    const pos = { str: [397, 314, 422, 18], dex: [397, 329, 422, 18], con: [397, 344, 422, 18], wis: [534, 314, 507, 17], cha: [534, 329, 507, 17], int: [534, 344, 507, 17] };
    // 基本點數加成：右側數值（全部由目前的能力值即時算出，公式在 stats.js）
    const O = () => STAT.orig(ORDC, st), sg = n => n > 0 ? '+' + n : String(n), rg = a => a[0] === a[1] ? String(a[0]) : a[0] + '~' + a[1];
    const VAL = [
      () => sg(O().bowHit), () => sg(O().bowDmg), () => sg(O().hit), () => sg(O().dmg),
      () => sg(O().hpUp), () => sg(O().mpUp), () => sg(O().hpr), () => sg(O().mpr),
      () => sg(O().magicHit), () => sg(O().magicDmg), () => O().magicCrit + '%', () => sg(-O().consume),
      () => sg(O().er), () => sg(O().mr), () => '+' + O().weight + '%', () => sg(-O().ac)];
    const TIPS = ['遠距離命中', '遠距離攻擊力', '近距離命中', '近距離攻擊力', '升級體力成長（每級）', '升級護盾成長（每級）', '體力回復量', '護盾回復量', '魔法命中（遊戲內沒有效果）', '魔法攻擊力', '魔法暴擊率', '施法護盾消耗', '額外迴避率', '額外魔法防禦', '負重能力（遊戲內沒有效果）', '額外防禦（AC）'];
    const vEls = VAL.map((f, i) => {
      if (!f) return null; const x = i < 8 ? 119 : 262, y = 313 + (i % 8) * 16;
      const e = E('div', 'lgst', x, y, S); e.style.cssText += 'width:38px;text-align:center;font-size:12px;line-height:16px;color:#f3d98b;white-space:nowrap'; e.title = TIPS[i]; return e;
    });
    function refresh() { for (const [q] of SL) nums[q].textContent = st[q]; rm.textContent = rem(); VAL.forEach((f, i) => { if (f && vEls[i]) vEls[i].textContent = f(); }); if (infoTab === 'all' || infoTab === 'grow') renderInfo(); }
    for (const [q] of SL) {
      const [nx, ny, ax, off] = pos[q];
      nums[q] = E('div', 'lgst', nx, ny, S); nums[q].style.fontSize = '12px';
      B([322, 323, 323], ax, ny + 2, () => { if (st[q] > BASE[q]) { st[q]--; refresh(); } });
      B([320, 321, 321], ax + off, ny + 2, () => { if (rem() > 0 && st[q] < Math.min(BASE[q] + BONUS, Math.max(MAXS, ...((typeof CATYPE !== 'undefined' && CATYPE[ORDC]) || []).map(t => t[{ str: 0, dex: 1, con: 2, int: 3, wis: 4, cha: 5 }[q]])))) { st[q]++; refresh(); } });
    }
    refresh();
    // 自動配點 Type1/2/3（資料＝客戶端 CharAttrType.tbl）與 Reset
    {
      const ORD = { '王族': 0, '騎士': 1, '妖精': 2, '法師': 3, '黑暗妖精': 4, '龍騎士': 5, '幻術師': 6 }[k[0]];
      const TY = (typeof CATYPE !== 'undefined' && CATYPE[ORD]) || [];
      const btn = (txt, x, w, fn) => {
        const d = E('div', 'lgb', x, 383, S); d.style.cssText += `width:${w}px;height:19px;line-height:19px;text-align:center;font:italic 13px Georgia,serif;color:#9d8a5a;text-shadow:1px 1px 0 #000`; d.textContent = txt;
        d.onmouseenter = () => d.style.color = '#f3d98b'; d.onmouseleave = () => d.style.color = '#9d8a5a'; d.onclick = e => { e.stopPropagation(); fn(); };
      };
      [0, 1, 2].forEach(i => btn('Type ' + (i + 1), 409 + i * 50, 40, () => {
        const t = TY[i]; if (!t) return;
        const n = { str: t[0], dex: t[1], con: t[2], int: t[3], wis: t[4], cha: t[5] };
        if (SL.some(([q]) => n[q] < BASE[q] || n[q] > BASE[q] + BONUS) || SL.reduce((a, [q]) => a + n[q] - BASE[q], 0) !== BONUS) return;
        Object.assign(st, n); refresh();
      }));
      btn('Reset', 570, 42, () => { Object.assign(st, BASE); refresh(); });
    }
    [[306, 307, 0], [304, 305, 1]].forEach(([d, b, sx], i) => {
      const w = E('div', 'lgb', 429 + i * 50, 252); w.style.cssText += 'width:40px;height:42px;overflow:hidden';
      const e = I(draft.sex === sx ? b : d, 0, 0, w); e.style.mixBlendMode = 'screen'; e.style.width = '40px';
      w.onclick = () => { draft.sex = sx; createScene(); };
    });
    const nm = E('input', 'lgin', 428, 427); nm.style.width = '108px'; nm.style.height = '18px'; nm.maxLength = 12; nm.autocomplete = 'off';
    const ok = async () => {
      const n = nm.value.trim();
      if (!k[3]) { msg('這個職業目前還不能玩，\n請選擇其他職業。'); return; }
      if (!n) { msg('請輸入角色名字。'); return; }
      if (/@/.test(n)) { msg('角色名字不可包含「@」字元。'); return; }
      if (chars().some(c => c.name === n)) { msg('這個名字已經有人用了。'); return; }
      if (rem() > 0) { msg('還有 ' + rem() + ' 點能力值\n沒有分配完。'); return; }
      if (srv()) { try { wipeChar(n); await CLOUD.createChar({ name: n, cls: k[4], sex: draft.sex, stats: Object.assign({}, st) }); await CLOUD.refreshChars(); } catch (e) { msg(e.message || '建立失敗'); return; } selIdx = Math.max(0, chars().findIndex(c => c.name === n)); selPg = Math.floor(selIdx / 4); msg('角色「' + n + '」建立完成！', () => select()); return; }
      const a = chars(), dt = new Date();
      wipeChar(n);
      a.push({ name: n, cls: k[4], sex: draft.sex, lv: 1, fresh: 1, stats: Object.assign({}, st), born: dt.getFullYear() + '/' + (dt.getMonth() + 1) + '/' + dt.getDate() });
      saveChars(a); selIdx = a.length - 1; selPg = Math.floor(selIdx / 4);
      msg('角色「' + n + '」建立完成！', () => select());
    };
    nm.onkeydown = e => { if (e.key === 'Enter') ok(); };
    OK(544, 423, ok); NO(544, 448, () => select());
    setTimeout(() => nm.focus(), 50);
  }

  window.__lgShow = function () {
    if (/[?&]headless=1\b/.test(location.search)) { root.style.display = 'none'; return; }
    root.style.display = 'block'; fit(); login();
  };
})();
if (!/[?&]headless=1\b/.test(location.search)) {
  try { SND.music(AUDIO_MUSIC.login); } catch (e) { }
}

// ---- 開場儀式：瀏覽器規定要先點一下才能出聲，所以一開始放一個「點擊進入」畫面，點下去就響起登入音樂 ----
if (!/[?&]headless=1\b/.test(location.search)) (function () {
  try {
    const g = document.createElement('div');
    g.id = 'lgSplash'; g.setAttribute('role', 'button'); g.tabIndex = 0; g.setAttribute('aria-label', '點擊畫面進入');
    g.style.cssText = 'position:fixed;inset:0;z-index:200;background:#000;cursor:pointer;user-select:none;font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;transition:opacity .9s';
    g.innerHTML = '<div style="position:absolute;inset:0;background:url(assets/login/splash.webp) center/cover no-repeat;animation:tpan 40s ease-in-out infinite alternate"></div>'
      + '<div style="position:absolute;left:0;right:0;top:33%;text-align:center;color:#f3dfa2;font-weight:bold;font-size:52px;letter-spacing:10px;text-shadow:0 0 24px #b8892a,2px 2px 0 #000,0 0 8px #000;font-family:\'Noto Serif TC\',\'DFKai-SB\',serif">正統天堂倖存者<span style="font-size:30px;letter-spacing:2px;margin-left:10px">(V1.1)</span></div>'
      + '<div id="gateT" style="position:absolute;left:0;right:0;top:45%;text-align:center;color:#dcc890;font-size:20px;letter-spacing:8px;text-shadow:0 0 10px #000,1px 1px 0 #000;animation:gb 1.6s infinite">— 點擊畫面進入 —</div>'
      + '<style>@keyframes gb{0%,100%{opacity:.3}50%{opacity:1}}@keyframes tpan{from{background-position:48% 50%}to{background-position:52% 50%}}</style>';
    document.body.appendChild(g);
    let mstarted = false;
    const EV = ['pointerdown', 'touchstart', 'keydown', 'click', 'mousedown'];
    const startMusic = () => { if (mstarted) return; try { SND.init(); if (SND.ctx && SND.ctx.state === 'suspended') SND.ctx.resume(); SND.music(AUDIO_MUSIC.login); if (SND.ctx && SND.ctx.state === 'running') { mstarted = true; EV.forEach(ev => window.removeEventListener(ev, startMusic, true)); } } catch (e) { } };
    startMusic();
    EV.forEach(ev => window.addEventListener(ev, startMusic, { capture: true, passive: true }));
    let done = false;
    const go = () => { if (done) return; done = true; startMusic(); g.style.opacity = '0'; g.style.pointerEvents = 'none'; setTimeout(() => g.remove(), 950); };
    g.addEventListener('click', go);
    window.addEventListener('keydown', go, { once: true });
  } catch (e) { }
})();
