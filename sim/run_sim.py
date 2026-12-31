# -*- coding: utf-8 -*-
"""
《天堂倖存者》70 NPC 生態與經濟本機模擬器（未來可直接由 GitHub Actions 排程執行）

特性：
1. 直接解析 1_完整版 內的遊戲真實數值：
   - plevel.js (EXPT / MEXP / BXP / REC / MAXLV)
   - data.js (DATA.monsters 掉寶與等級)
   - items.js / items2.js / items3.js / itemuse.js (ITEMS / GEARCATS / ITEMUSE / STARTW)
   - game.js (STAGES / ENCH / enchRate / SHOPSELL / BUYP / VNPC 商店價格)
2. 固定維護 70 位模擬 NPC（7 職業各 10 位），依真實生態比例分 4 類：
   - whale (7): 重課肝帝 35~50 場/天（7 職業固定各 1 位）
   - regular (33): 一般冒險者 12~25 場/天
   - casual (20): 新手探險家 8~15 場/天（急售便宜貨 0.65~0.85×）
   - scalper (10): 奇岩商人 12~25 場/天（低掃 <=0.80×、加價轉賣 1.04~1.16×，金幣上限 2 億）
3. 具備完整防通膨與資源回收機制：
   - 依真實 enchRate() 衝裝（失敗爆裝消耗裝備與卷軸）
   - 藥水/傳捲消耗、拍賣交易 10% 手續費銷毀
   - Lv.50 畢業老玩家退坑＋同職階 Lv.1 新手補充
   - 動態市場基準價 marketPrice（供需調整 + 全服通膨阻尼）
4. 離線範本台詞與「依正在販賣的商品叫賣」語句生成（亦預留選配 --ai 接口）。
5. 產出 world_state.json 並寫入 1_完整版 根目錄。
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import math
import os
import random
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

CLASSES = ["royal", "knight", "elf", "mage", "darkelf", "dk", "ill"]
CLS_ZH = {
    "royal": "王族",
    "knight": "騎士",
    "elf": "妖精",
    "mage": "法師",
    "darkelf": "黑暗妖精",
    "dk": "龍騎士",
    "ill": "幻術師",
}
TIER_COUNTS = {"whale": 7, "regular": 33, "casual": 20, "scalper": 10}
WHALE_RETIRE_QUOTAS = {"scalper": 2, "regular": 4, "casual": 3}
TIER_ZH = {
    "whale": "重課肝帝",
    "regular": "一般冒險者",
    "casual": "新手探險家",
    "scalper": "奇岩商人",
}
TIER_RUNS_PER_DAY = {
    "whale": (35, 50),
    "regular": (12, 25),
    "casual": (8, 15),
    "scalper": (12, 25),
}
TIER_HEADLESS_RUNS_PER_DAY = {
    "whale": (18, 30),
    "regular": (8, 16),
    "casual": (4, 10),
    "scalper": (6, 14),
}
TIER_SELL_MULT = {
    "whale": (1.00, 1.10),
    "regular": (0.95, 1.05),
    "casual": (0.65, 0.85),
    "scalper": (1.04, 1.16),
}
TIER_BUY_TOL = {
    "whale": 1.25,
    "regular": 1.12,
    "casual": 0.90,
    "scalper": 0.80,
}
TIER_GOLD_CAP = {
    "scalper": 500_000_000,
    "whale": 100_000_000,
    "regular": 80_000_000,
    "casual": 60_000_000,
}
TIER_SINK_CAP = {
    "scalper": 400_000_000,
    "whale": 80_000_000,
    "regular": 60_000_000,
    "casual": 50_000_000,
}

EVENT_CATS = ("weapon", "armor", "gem", "scroll", "spellbook", "material", "potion", "etc")

# 20 張突發每日事件卡（主軸區間 +15% ~ -45%，含 4 張深跌、4 張滿多、6 張品類輪動、6 張規則／生態事件）
DAILY_EVENT_POOL: list[dict[str, Any]] = [
    # --- 4 張大空頭暴跌 (-28% ~ -45%) ---
    {"id": "crash_panic", "title": "📉【股災恐慌拋售潮】", "desc": "黑市傳出崩盤謠言，全服冒險者恐慌殺低變現！", "mults": {"all": 0.55}, "sellUrgency": 0.88},
    {"id": "blackmarket_raid", "title": "🚨【警衛隊查緝走私】", "desc": "奇岩衛兵臨檢黑市倉庫，武器防具與材料大跳水！", "mults": {"weapon": 0.60, "armor": 0.60, "material": 0.66, "scroll": 0.85}, "sellUrgency": 0.90},
    {"id": "dungeon_flood", "title": "🌊【地監產能大過剩】", "desc": "遠征隊大豐收導致武器防具供過於求，裝備行情重挫！", "mults": {"weapon": 0.65, "armor": 0.65, "gem": 0.90}, "sellUrgency": 0.92},
    {"id": "chill_selloff", "title": "❄️【冷清縮手拋售日】", "desc": "市場買氣急凍，各類物資全面折價出清！", "mults": {"all": 0.72}, "sellUrgency": 0.90},
    # --- 4 張多頭採購 (+10% ~ +15%) ---
    {"id": "aden_bull", "title": "📈【亞丁繁榮上漲日】", "desc": "奇岩經濟活絡買氣穩健走強，全品項看漲！", "mults": {"all": 1.15}},
    {"id": "siege_supply", "title": "🔥【皇室攻城大採購】", "desc": "王城備戰急徵武防捲軸與藥水，消耗補給走強！", "mults": {"scroll": 1.15, "potion": 1.15, "armor": 1.10}},
    {"id": "dragon_carnival", "title": "🐉【屠龍慶典備戰】", "desc": "屠龍風潮帶動戰備需求，武器防具與寶石溫和上揚！", "mults": {"weapon": 1.13, "armor": 1.12, "gem": 1.15}},
    {"id": "guild_hype", "title": "📚【商會稀有囤貨潮】", "desc": "大公會收購稀有材料與古法書，稀缺品項走高！", "mults": {"material": 1.14, "spellbook": 1.15, "potion": 0.85}},
    # --- 6 張品類分化（漲幅至 +15%、跌幅至 -35%） ---
    {"id": "gem_boom", "title": "💎【奇岩寶石拍賣盛會】", "desc": "宮廷工匠高價徵收寶石，白裝卻大幅跌價乏人問津！", "mults": {"gem": 1.15, "material": 1.08, "weapon": 0.72, "armor": 0.75}},
    {"id": "smith_week", "title": "⚒️【鐵匠衝裝競賽週】", "desc": "武防捲軸搶破頭，原料價格壓低讓利！", "mults": {"scroll": 1.15, "material": 0.72, "armor": 1.08}},
    {"id": "novice_relief", "title": "🧪【新手補給救濟日】", "desc": "藥水略漲但低中階武器防具大降價出清！", "mults": {"potion": 1.14, "weapon": 0.65, "armor": 0.65}},
    {"id": "mage_symposium", "title": "🔮【象牙塔法師研討會】", "desc": "魔法書與藍寶石系看漲，近戰武器走低！", "mults": {"spellbook": 1.15, "gem": 1.12, "weapon": 0.74}},
    {"id": "armor_repair", "title": "🛡️【前線防具修補潮】", "desc": "防具與防捲喊漲，進攻型武器大幅回檔！", "mults": {"armor": 1.15, "scroll": 1.10, "weapon": 0.74}},
    {"id": "alchemy_boom", "title": "⚗️【鍊金工坊搶料大戰】", "desc": "製作材料走俏，成品裝反而遇冷跌價！", "mults": {"material": 1.15, "weapon": 0.72, "armor": 0.72}},
    # --- 6 張特殊規則／生態事件 ---
    {"id": "berserk_enchant", "title": "🔥【狂戰衝裝祭典】", "desc": "今日全服衝裝上限 +1，捲軸與高強化裝搶手！", "mults": {"scroll": 1.15, "weapon": 1.08, "armor": 1.08}, "enchantBonus": 1},
    {"id": "merchant_monopoly", "title": "💰【大盤商聯合掃貨週】", "desc": "奇岩商人提高收購線至 0.88×，市場流動加速！", "mults": {"all": 1.04}, "scalperBuyMax": 0.88},
    {"id": "tax_holiday", "title": "⚖️【奇岩商會減稅日】", "desc": "今日交易稅由 10% 降至 3%，全服買賣更活絡！", "mults": {"all": 1.02}, "taxRate": 0.03},
    {"id": "nightmare_raid", "title": "☠️【魔王軍團突襲警報】", "desc": "高手勇闖高難路線，藥水微漲但材料因寶物湧入大跌！", "mults": {"potion": 1.14, "material": 0.72, "gem": 1.08}, "forceHard": True},
    {"id": "chest_harvest", "title": "🎁【寶箱開採大豐收】", "desc": "大批寶箱材料與寶石出爐，素材與寶石折價出清！", "mults": {"material": 0.68, "gem": 0.70, "scroll": 0.82}},
    {"id": "steady_calm", "title": "🌤️【奇岩休整微震日】", "desc": "市場回歸平穩微震，主要反映現實台美股與台北氣候。", "mults": {"all": 0.96}},
]

_LIVE_SIGNAL_CACHE: dict[str, Any] | None = None

# 各職業預設基底屬性（僅供隊友招募面板顯示與戰力估算）
CLASS_BASE_STATS = {
    "royal": {"str": 16, "dex": 11, "con": 12, "wis": 12, "cha": 18, "int": 11},
    "knight": {"str": 18, "dex": 14, "con": 16, "wis": 10, "cha": 10, "int": 10},
    "elf": {"str": 11, "dex": 18, "con": 13, "wis": 13, "cha": 9, "int": 12},
    "mage": {"str": 8, "dex": 8, "con": 15, "wis": 17, "cha": 8, "int": 18},
    "darkelf": {"str": 17, "dex": 17, "con": 11, "wis": 11, "cha": 9, "int": 11},
    "dk": {"str": 17, "dex": 12, "con": 15, "wis": 11, "cha": 9, "int": 12},
    "ill": {"str": 11, "dex": 11, "con": 13, "wis": 15, "cha": 10, "int": 17},
}

CLASS_WEAPONS = {
    "royal": {"sword", "dagger", "tohandsword", "spear", "blunt", "staff"},
    "knight": {"sword", "dagger", "tohandsword", "spear", "blunt", "tohandblunt"},
    "elf": {"bow"},  # 遊戲規則：精靈僅用弓
    "mage": {"staff", "dagger", "sword"},
    "darkelf": {"claw", "edoryu", "dagger", "sword"},
    "dk": {"tohandsword", "sword", "blunt", "tohandblunt", "spear", "chainsword"},
    "ill": {"staff", "blunt", "tohandblunt", "kiringku"},
}
TWO_HAND_WEAPONS = {"tohandsword", "tohandblunt", "tohandstaff", "bow", "spear", "claw", "edoryu", "chainsword"}

# 圖鑑變身卡階級（對應 game.js FT / FD / PFAB 稀有度與對群清怪覆蓋率）
CARD_ORDER = ["white", "green", "blue", "red", "purple", "gold"]
CARD_TIERS: dict[str, dict[str, Any]] = {
    "white":  {"rank": 0, "zh": "白卡", "dmg": 1.05, "aspd": 1.00, "aoe": 1.15, "hp": 25,  "ac": 0,  "names": ["哥布林", "骷髏", "狼人", "妖魔鬥士", "骷髏弓箭手"]},
    "green":  {"rank": 1, "zh": "綠卡", "dmg": 1.10, "aspd": 1.05, "aoe": 1.55, "hp": 35,  "ac": -3, "names": ["史巴托", "萊肯", "長者", "黑騎士", "食人妖精", "高侖石頭怪"]},
    "blue":   {"rank": 2, "zh": "藍卡", "dmg": 1.18, "aspd": 1.12, "aoe": 2.25, "hp": 55,  "ac": -7, "names": ["食人妖精王", "精英黑騎士", "歐吉"]},
    "red":    {"rank": 3, "zh": "紅卡", "dmg": 1.32, "aspd": 1.16, "aoe": 3.25, "hp": 65,  "ac": -8, "names": ["紅卡英雄戰士", "紅卡神射手", "紅卡魔導士"]},
    "purple": {"rank": 4, "zh": "紫卡", "dmg": 1.50, "aspd": 1.22, "aoe": 4.30, "hp": 110, "ac": -10, "names": ["傳說戰神", "傳說追風", "傳說大魔導"]},
    "gold":   {"rank": 5, "zh": "金卡", "dmg": 1.82, "aspd": 1.28, "aoe": 5.50, "hp": 160, "ac": -15, "names": ["神話君王", "神話精靈", "神話法皇", "神話龍騎"]},
}

# 道具圖鑑 (對齊 game.js COLL_LOCAL_DEF)
COLL_LOCAL_DEF: dict[str, tuple[str, int, str, int]] = {
    "sword":       ("單手劍", 1, "dmg", 3),
    "tohandsword": ("雙手劍", 1, "dmg", 4),
    "dagger":      ("匕首",   1, "dmg", 2),
    "bow":         ("弓",     1, "dmg", 3),
    "staff":       ("魔杖",   1, "mp",  20),
    "blunt":       ("單手錘斧", 1, "hp", 40),
    "tohandblunt": ("雙手錘斧", 1, "dmg", 3),
    "spear":       ("長矛",   1, "hp",  45),
    "singlespear": ("單手矛", 1, "dmg", 2),
    "edoryu":      ("雙刀",   1, "dmg", 3),
    "claw":        ("鋼爪",   1, "dmg", 3),
    "chainsword":  ("鎖鏈劍", 1, "dmg", 4),
    "kiringku":    ("奇古獸", 1, "mp",  25),
    "helm":        ("頭盔",   0, "hp",  60),
    "armor":       ("盔甲",   0, "dr",  2),
    "cloak":       ("斗篷",   0, "mr",  5),
    "glove":       ("手套",   0, "dmg", 2),
    "boots":       ("長靴",   0, "hp",  40),
    "shield":      ("盾牌",   0, "ac",  2),
    "pants":       ("脛甲／褲子", 0, "hpr", 2),
    "guarder":     ("臂甲",   0, "dr",  1),
    "amulet":      ("項鍊",   0, "mpr", 2),
    "ring":        ("戒指",   0, "hp",  35),
    "earring":     ("耳環",   0, "mr",  4),
    "belt":        ("腰帶",   0, "hp",  30),
    "shirt":       ("內衣／T恤", 0, "ac", 1),
}

# 輔助藥水 (各項最多攜帶 10 瓶；商店錨價對齊 VNPC 70033)
BUFF_POTION_MAX_CARRY = 10
BUFF_VENDOR_FALLBACK: dict[int, int] = {
    40013: 3000,   # 自我加速藥水（綠水，5分鐘）
    40018: 56925,  # 強化自我加速藥水（強化綠水，30分鐘）
    40015: 4500,   # 護盾藥水（藍水）
    40014: 12000,  # 勇敢藥水（近戰二段）
    40016: 9000,   # 慎重藥水（法系二段）
    40068: 10000,  # 精靈餅乾（妖精二段，製作/掉落取得為主）
}
BUFF_POTION_IDS = (40013, 40018, 40015, 40014, 40016, 40068)
_GEAR_ITEM_IDS: set[int] = set()
# 武器對群係數（對應 levelup.js 穿透／擴散／範圍魔法設計）
WEAPON_AOE: dict[str, float] = {
    "staff": 1.75, "tohandstaff": 1.85, "kiringku": 1.80,
    "bow": 1.55, "spear": 1.50, "chainsword": 1.50,
    "tohandblunt": 1.40, "gauntlet": 1.35, "edoryu": 1.25, "tohandsword": 1.22,
    "sword": 1.08, "dagger": 1.08, "singlespear": 1.15, "claw": 1.10, "blunt": 1.18,
}

# 原版 enchRate 常數（見 game.js L1713-1727）
ENCH_BASE = 0.50
ENCH_STEP = 0.06
ENCH_MIN = 0.12
ENCH_HARD = [0.20, 0.10, 0.05, 0.03, 0.01]
ENCH_HARD_W = [0.20, 0.05]
ENCH_MAX = 9
ENCH_MAX_B = 10
ENCH_MAX_BW = 21
ENCH_BLESS_W = [0.50] * 12
ENCH_BLESS_A9 = 0.015
SIM_PLAYER_DR = 0.04  # 對齊單機玩家預設 GMM.dr = 0.04 掉寶倍率（cached 與純 Python 備援共用）
LAWFUL_MIN = -32768
LAWFUL_MAX = 32767
LAWFUL_GOLD_MAX = 3.0
LAWFUL_GOLD_MIN = 0.9


def _npc_lawful_gold_mul(lawful: int | float) -> float:
    """依 NPC 正義值 [-32768, +32767] 線性換算戰鬥金幣倍率 (3.0x ~ 0.9x)。"""
    lf = max(LAWFUL_MIN, min(LAWFUL_MAX, int(lawful)))
    span = float(LAWFUL_MAX - LAWFUL_MIN)
    t = (float(LAWFUL_MAX) - lf) / span
    return LAWFUL_GOLD_MIN + (LAWFUL_GOLD_MAX - LAWFUL_GOLD_MIN) * t


def _update_npc_lawful(cur_lf: int, wiped: bool, kills: int) -> int:
    """正義值更新 (K2)：通關藍+3g/紅+5g贖罪(g=kills//10)；藍人翻車反轉(-1500-0.9×lf)；紅人翻車-2500+g。"""
    g = max(0, int(kills)) // 10
    if not wiped:
        nxt = cur_lf + g * (5 if cur_lf < 0 else 3)
    elif cur_lf >= 0:
        nxt = -1500 - int(cur_lf * 0.9)
    else:
        nxt = cur_lf - 2500 + g
    return max(LAWFUL_MIN, min(LAWFUL_MAX, int(nxt)))


def _npc_combat_gold_factors(npc: dict[str, Any]) -> tuple[int, float, float, float, bool]:
    """回傳 (cur_lf, lf_gold_mul, sc_gold_mul, tot_gold_mul, pot_free)。"""
    cur_lf = int(npc.get("lawful", 0))
    lf_mul = _npc_lawful_gold_mul(cur_lf)
    sc_mul = 2.0 if npc.get("tier") == "scalper" else 1.0
    return cur_lf, lf_mul, sc_mul, lf_mul * sc_mul, (cur_lf < 0)

SCROLL_ARMOR_NORMAL = 40074
SCROLL_WEAPON_NORMAL = 40087
SCROLL_ARMOR_BLESSED = 140074
SCROLL_WEAPON_BLESSED = 140087
SCROLL_ARMOR_PERFECT = 90074
SCROLL_WEAPON_PERFECT = 90087
SCROLL_GOLD_COIN = 49100
GOLD_ID = 40308

NO_DROP = {40738, 40740, 40001, 40065, 40002, 40317, 40315, 41160, 40182, 40189, 40196, 40197, 40208, 40223, 40227, 40229, 40230, 40231, 40261, 40269, 49130, 49133, 49134, 49135, 49136, 41246, 84072, 40056, 40005, 40126, 40119, 40319, 40033, 40034, 40035, 40036, 40037, 40038}
NO_SELL = {172, 40743, 40319, 40308, 49100, 49500}
MATK = {
    40499: 6.75,
    40519: 12.0,
    40507: 12.0,
    40506: 9.0,
    88: 7.5,
    40515: 7.5,
    40496: 6.75,
    40494: 2.7,
}
CHEST_MATS = [40496, 40519, 40515, 40499, 40507, 40045, 40049, 88, 40048, 40509]

AFFIX_POOL = [
    {"k": "atk", "name": "勇猛", "desc": "傷害 +3%"},
    {"k": "hit", "name": "精準", "desc": "命中 +2"},
    {"k": "hp", "name": "體魄", "desc": "HP +35"},
    {"k": "dr", "name": "守護", "desc": "減傷 +1"},
    {"k": "spd", "name": "迅捷", "desc": "攻速 +3%"},
    {"k": "crit", "name": "必殺", "desc": "暴擊 +2%"},
]

WX_DEFS_PY: list[tuple[str, str, int, int, int, str, str]] = [
    ("hit", "命中", 1, 3, 10, "", "+"),
    ("dmg", "額外傷害", 1, 3, 12, "", "+"),
    ("hp", "最大體力", 1, 120, 500, "", "+"),
    ("ac", "物理防禦 AC", 1, 2, 8, "", "-"),
    ("mr", "魔法防禦", 1, 5, 18, "", "+"),
    ("sp", "魔法攻擊", 1, 2, 7, "", "+"),
    ("str", "力量", 1, 1, 4, "", "+"),
    ("dex", "敏捷", 1, 1, 4, "", "+"),
    ("int", "智力", 1, 1, 4, "", "+"),
    ("wis", "精神", 1, 1, 4, "", "+"),
    ("con", "體質", 1, 1, 4, "", "+"),
    ("dr", "傷害減免", 1, 2, 8, "", "+"),
    ("hpTR", "每秒回血", 1, 5, 20, "", "+"),
    ("mpTR", "每秒回魔", 1, 3, 12, "", "+"),
    ("exp", "經驗加成", 1, 8, 25, "%", "+"),
    ("spd", "移動速度", 1, 4, 12, "%", "+"),
    ("mag", "吸寶範圍", 1, 15, 45, "%", "+"),
    ("dmgP", "技能傷害", 2, 6, 18, "%", "+"),
    ("aspd", "攻擊／施法速度", 2, 4, 12, "%", "+"),
    ("crit", "暴擊機率", 2, 3, 10, "%", "+"),
    ("critD", "暴擊傷害", 2, 15, 45, "%", "+"),
    ("ltCd", "技能冷卻縮減", 2, 4, 12, "%", "+"),
    ("skill", "範圍技能半徑", 2, 6, 18, "%", "+"),
    ("sumD", "召喚與幻象傷害", 2, 10, 30, "%", "+"),
    ("leech", "攻擊吸血", 2, 1, 4, "%", "+"),
    ("drain", "攻擊吸護盾", 2, 1, 4, "%", "+"),
    # 【特別版限定】已將錯名詞條 tGold／tBlue／ltTouch 改名並對齊實際功能符號
    ("tGold", "升級金卡權重", 2, 1, 3, "階", "+"),
    ("tBlue", "升級藍卡權重", 2, 1, 3, "階", "+"),
    ("tForm", "變身效益加成", 2, 10, 25, "%", "+"),
    ("rzRes", "毒圈傷害抗性", 2, 10, 30, "%", "+"),
    ("fsRes", "首領紅霧抗性", 2, 10, 30, "%", "+"),
    ("dbRes", "異常狀態抗性", 2, 10, 35, "%", "+"),
    ("ltTouch", "碰撞傷害減免", 2, 10, 30, "%", "-"),
    ("ltLow", "低血狂暴增傷", 3, 18, 45, "%", "+"),
    ("ltFirst", "滿血首擊必殺", 3, 18, 45, "%", "+"),
    ("ltRev", "瀕死反撲傷害", 3, 20, 50, "%", "+"),
    ("ltStack", "連擊疊傷（上限10層）", 3, 2, 6, "%/層", "+"),
    ("ltDbl", "雙倍傷害觸發率", 3, 5, 15, "%", "+"),
    ("ltExec", "殘血（＜20%）斬首率", 3, 15, 45, "%", "+"),
    ("ltGust", "擊殺疾風斬機率", 3, 12, 30, "%", "+"),
    ("orCrit", "神諭：每 N 次必暴擊", 3, 3, 6, "次", "每 "),
    ("orLife", "神諭：不死（每場免死 1 次）", 3, 1, 1, "", ""),
]
WX_BYK_PY: dict[str, tuple[str, str, int, int, int, str, str]] = {d[0]: d for d in WX_DEFS_PY}
WX_OFF_KEYS = {"hit", "dmg", "sp", "str", "dex", "int", "dmgP", "aspd", "crit", "critD", "ltCd", "skill", "sumD", "ltLow", "ltFirst", "ltRev", "ltStack", "ltDbl", "ltExec", "ltGust", "orCrit"}
WX_DEF_KEYS = {"hp", "ac", "mr", "wis", "con", "dr", "hpTR", "mpTR", "leech", "drain", "rzRes", "fsRes", "dbRes", "ltTouch", "orLife"}
# 【特別版限定】抗魔法系列每級強化額外增加魔防（MR %）
_MDEF_ENCH_PER = {20011: 1, 20110: 1, 330005: 1, 20056: 2, 20074: 2}


def wx_roll_py(rng: random.Random, tier_ov: int | None = None, unid: bool = False) -> dict[str, Any]:
    if unid:
        return {"q": 1}
    r = tier_ov
    if r is None:
        x = rng.random()
        r = 1 if x < 0.56 else 2 if x < 0.88 else 3
    if r <= 0:
        return {"a": [], "t": [], "r": 0}
    cnt = (1 if rng.random() < 0.55 else 2) if r == 1 else (2 if rng.random() < 0.45 else 3) if r == 2 else (2 if rng.random() < 0.35 else 3)
    top_pool = [d for d in WX_DEFS_PY if d[2] == r]
    sub_pool = [d for d in WX_DEFS_PY if d[2] <= r]
    used: set[str] = set()
    a: list[list[Any]] = []
    for pool in [top_pool] + [sub_pool] * (cnt - 1):
        cand = [d for d in pool if d[0] not in used]
        if not cand:
            continue
        d = rng.choice(cand)
        used.add(d[0])
        val = d[3] if d[3] == d[4] else rng.randint(d[3], d[4])
        a.append([d[0], val])
    t: list[list[str]] = []
    max_r = 1
    for k, v in a:
        d = WX_BYK_PY[k]
        max_r = max(max_r, d[2])
        t.append([d[1], "每場 1 次" if k == "orLife" else f"{d[6]}{v}{d[5]}"])
    return {"a": a, "t": t, "r": max_r}


def wx_price_mult(wx: dict[str, Any] | None) -> float:
    if not isinstance(wx, dict):
        return 1.0
    if wx.get("q"):
        return 1.15
    a = wx.get("a") or []
    if not a:
        return 1.0
    r = int(wx.get("r") or 1)
    return 1.85 if r >= 3 else 1.45 if r == 2 else 1.22


def wx_power_bonus(wx: dict[str, Any] | None) -> float:
    if not isinstance(wx, dict) or wx.get("q") or not wx.get("a"):
        return 0.0
    r = int(wx.get("r") or 1)
    return 9.5 if r >= 3 else 5.5 if r == 2 else 2.8


def bag_key_build(iid: int, ench: int, aff_k: str = "", wx: dict[str, Any] | None = None) -> str:
    if isinstance(wx, dict) and (wx.get("q") or wx.get("a")):
        raw = json.dumps(wx, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        tok = "wx_" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        return f"{iid}:{ench}:{tok}"
    return f"{iid}:{ench}:{aff_k or ''}"


def bag_key_parse(key: str) -> tuple[int, int, str, dict[str, Any] | None]:
    parts = key.split(":", 2)
    iid = int(parts[0])
    ench = int(parts[1]) if len(parts) > 1 else 0
    tag = parts[2] if len(parts) > 2 else ""
    if tag.startswith("wx_"):
        b64 = tag[3:]
        pad = "=" * (-len(b64) % 4)
        try:
            wx = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
            if isinstance(wx, dict):
                return iid, ench, "", wx
        except Exception:
            pass
        return iid, ench, "", None
    return iid, ench, tag, None

# 奇岩商人（scalper）依性別區分老闆 / 闆娘 / 中性攤位（0=男, 1=女）
SCALPER_NAMES_BY_SEX: dict[int, list[str]] = {
    0: [
        "奇岩大盤商", "老張收武捲", "阿明雜貨鋪", "老K百貨鋪", "阿伯擺地攤",
        "阿強急售屋", "黑心包租公", "祝捲大亨哥", "奇岩盤子哥", "阿財批發部",
    ],
    1: [
        "奇岩小闆娘", "闆娘不二價", "阿珠雜貨店", "美美代購鋪", "紅水批發姐",
        "小資百貨姐", "省錢小闆娘", "珠寶盒闆娘", "歐尼醬收捲", "薇薇安商行",
    ],
}
SCALPER_NAMES_NEUTRAL = [
    "專賣過安定", "物價風向球", "低買高賣王", "奇岩擺攤王", "誠信交易所",
    "貨源充足", "便宜沒好貨", "撿漏達人", "刷卡不手軟", "全服最低價",
    "急售湊結婚基金", "現貨不用等", "不二價謝謝", "盤子回收站", "今天不打折",
]
SCALPER_NAMES = SCALPER_NAMES_BY_SEX[0] + SCALPER_NAMES_BY_SEX[1] + SCALPER_NAMES_NEUTRAL

# 重課肝帝（whale）依職業 × 性別專屬霸氣稱號＋台服天堂傳奇名人（0=男, 1=女）
WHALE_NAMES_BY_CLS_SEX: dict[tuple[str, int], list[str]] = {
    ("royal", 0): ["亞丁霸主", "皇城之巔", "志鴻", "欺善怕惡", "傲慢之塔我開的", "朕不給的你不能搶", "獨斷天下"],
    ("royal", 1): ["亞丁女帝", "緋紅女皇", "薔薇聖姬", "神聖女皇", "古魯丁女帝"],
    ("knight", 0): ["地球心", "波賽頓", "肉王", "傲慢劍聖", "神魔皆斬", "一刀入魂", "不服來龍之谷", "全服第一坦"],
    ("knight", 1): ["娜希雅", "聖盾女武神", "雪嵐女戰神", "不倒騎士姬", "銀鎧戰姬", "白銀女劍聖"],
    ("elf", 0): ["丁特", "絕影神射", "貫日箭尊", "蒼穹風行者", "準到你發寒", "一箭破長空"],
    ("elf", 1): ["月影女神", "霜翼女武神", "星辰箭姬", "森之女帝", "星河璀璨"],
    ("mage", 0): ["滅世大魔導", "究極流星雨", "深淵禁咒師", "決戰黑帝斯", "逆天弑神"],
    ("mage", 1): ["之韻", "冰雪女皇", "星詠大魔導", "天罰聖女", "絕對零度姬", "奧林匹斯聖女"],
    ("darkelf", 0): ["殺手夏雪宜", "亡魂渡眾生", "修羅暗影殺", "無形奪命刃", "暗影狂刀", "夜神無痕", "地獄破壞神"],
    ("darkelf", 1): ["夜煞魅影", "血櫻暗姬", "幽冥女帝", "紫蝶絕殺", "暗夜女皇"],
    ("dk", 0): ["小雨天", "狂暴輝仔", "龍皇屠滅者", "煉獄龍騎皇", "焚天龍尊", "霸王龍血脈", "屠龍戰神"],
    ("dk", 1): ["龍炎女帝", "緋龍戰姬", "赤龍女武神", "蒼龍女騎士", "滅龍女皇"],
    ("ill", 0): ["時空主宰者", "混沌幻術皇", "虛空支配者", "深淵行者", "破滅幻術尊"],
    ("ill", 1): ["夢境女皇", "星穹幻姬", "月華幻術師", "琉璃迷夢姬", "鏡花女帝"],
}

# 一般／新手依職業 × 性別風格與天堂職業梗 ID（0=男, 1=女）
CLS_SEX_NAMES: dict[tuple[str, int], list[str]] = {
    ("royal", 0): ["肯特領主", "亞丁盟主", "紫禁之巔", "奇岩城主", "見習王子", "血盟工具人", "收稅小王子", "血洗古魯丹", "專砍白目", "公會財務長"],
    ("royal", 1): ["亞丁小公主", "肯特女爵", "血盟小秘書", "王城大小姐", "甜心盟主妹", "奇岩女城主", "白馬在哪裡", "晚安大小姐", "古魯丁小姊姊", "傲塔小公主"],
    ("knight", 0): ["鐵血巴拉", "星塵騎士", "全村的肉盾", "水喝最兇的", "一夫當關", "打我啊笨蛋", "鐵拳無敵", "劍意凌風", "夜行孤狼", "重裝大叔"],
    ("knight", 1): ["銀月女騎士", "重裝美少女", "持盾小姊姊", "粉紅女坦克", "白銀女劍士", "防禦點滿妹", "拿盾的萌妹", "不敗女劍客", "銀鎧小甜心", "血騎美眉"],
    ("elf", 0): ["風之精靈", "森野追風", "孤鷹射手", "綠林旅人", "WindElf", "三重矢歪了", "專門打帶跑", "一箭一個小朋友", "御風聽海", "說話島農夫"],
    ("elf", 1): ["艾爾莎弓手", "精靈餅乾控", "微風輕語", "月光精靈妹", "捕風少女", "微風輕輕吹", "風鈴草", "月光下的小鹿", "花漾精靈妹", "香香女精靈"],
    ("mage", 0): ["魔力溢位", "冰錐亂飛", "巴風特之眼", "烈焰風暴", "亞丁大魔導", "抱歉沒點補", "補血靠緣分", "補血要排隊", "深夜按摩師", "魔結晶收藏"],
    ("mage", 1): ["星辰賢者", "Qn的小徒弟", "水魔法甜心", "火焰小魔女", "呆萌小法師", "甜心小補師", "純白萬能藥", "抹茶拿鐵", "糖霜布丁", "魔力不夠用"],
    ("darkelf", 0): ["暗影雙刃", "幽冥利爪", "倫德雙刀控", "暗殺小隊長", "黑夜疾風", "殘月孤星", "墨白", "專業撿骨師", "尾刀大魔王", "暴走黑妖男"],
    ("darkelf", 1): ["黑暗魅影", "影子舞者", "冷豔小刺客", "暗夜貓女郎", "水蛇腰本人", "紫月小黑妖", "背後刺一下", "黑夜小貓咪", "夜影小魔女", "紫霧雙刀妹"],
    ("dk", 0): ["熾炎龍騎", "深紅屠龍者", "龍之血脈", "荒野流浪者", "拿巨斧的哥", "龍谷礦工", "歐吉恐懼症", "阿龍打寶去", "暴走龍騎士", "屠龍大叔"],
    ("dk", 1): ["赤焰龍女", "緋紅龍姬", "龍紋女戰士", "小龍女本尊", "暴力龍妹紙", "龍窟小姊姊", "龍騎美眉", "屠龍美少女", "龍魂小仙女", "炎龍甜心"],
    ("ill", 0): ["幻夢立方", "奇古獸研究員", "精神爆擊哥", "幻覺工程師", "北極星的眼淚", "鏡像分身術", "念力發電哥", "魔法劍少年", "海音魔導男", "幻影魔導師"],
    ("ill", 1): ["幻夢小精靈", "星月幻術娘", "夢遊小仙子", "心靈小魔女", "雲端上的貓", "桃子汽水", "軟綿綿小熊", "琉璃幻術妹", "發光奇古妹", "泡泡幻夢姬"],
}

# 天堂經典幽默惡搞／台服迷因／懷舊 ID（0=男, 1=女）
MEME_NAMES_BY_SEX: dict[int, list[str]] = {
    0: [
        "你噴我撿", "怪很強你先躺", "打我你會噴", "地上都我的", "一刀入寶",
        "掛機中請勿擾", "被白布蓋著的人", "一滴血跟你拼了", "不要打臉拜託", "貧僧法號亂來",
        "全伺服器最窮", "怪很強我先走", "三重金城武", "苗栗小五郎", "溫州大餛飩",
        "大盜韓不住", "悲傷滷肉飯", "差一元買多多", "免費和牛吃到飽", "黑心豆漿",
        "陳地瓜", "卍寂寞卍", "乂煞氣a狂風乂", "oO幻影X狂妄Oo", "一歲就愛玩",
        "三歲抬頭", "八歲嘛ㄟ賽",
        "大叔打電動", "Ken仔", "阿龍上班偷玩", "社畜下班掛機", "房貸還沒繳完",
        "工程師修肝中", "今晚吃泡麵", "微課變重課", "保底必定歪", "再衝一次就睡",
        "老婆不給課", "凌晨三點奇岩", "阿伯騎山豬", "台南無糖綠", "全村的希望",
        "夜市撈金魚王", "非洲酋長本尊", "歐洲機票過期", "單身手速最快", "吉娃娃戰神",
        "老闆在後面看", "外送還沒來", "早餐大冰奶", "雙北通勤族", "別打我會哭",
        "我真的沒開外掛", "台積電員工證", "無課也想飛", "肝帝不睡覺", "只打不強化",
        "爆裝哭哭喔", "今天會掉寶", "加班掛機中", "半夜不睡覺", "裝備衝爆王",
        "紅水喝不完", "菜鳥求帶飛", "螞蟻窩常客", "試煉之路", "老玩家的浪漫",
        "奇岩守門員", "海音漁夫", "不死鳥", "Antares", "Koma77", "LinTaiwan",
        "小資男上班中", "剛領年終全衝了", "不要再問幾等了", "月底吃土中",
    ],
    1: [
        "Momo茶", "水蛇腰", "珍珠微糖少冰", "奶茶喝不完", "姊姊不給追",
        "可愛即是正義", "小仙女掛機中", "閨蜜帶我飛", "網美不打怪", "貓奴打寶中",
        "草莓生乳捲", "粉紅小惡魔", "可鹽可甜妹紙", "傲嬌小公主", "老公幫我刷",
        "追劇順便掛機", "美甲剛做好", "下午茶沒吃飽", "不課金的公主", "小資女要變強",
        "宵夜鹽酥雞", "手搖飲控本人", "全糖去冰謝謝", "加班還要追劇", "貓咪踩到鍵盤",
        "今天也是小仙女", "路過撿個寶", "歐皇小姊姊", "爆裝想喝珍奶", "我只是路過補血",
        "別搶我的怪啦", "乖乖掛機不吵", "奇岩逛街女孩", "台北微涼好睡", "週末不想出門",
        "刷副本等外送", "只買可愛外觀", "非洲小公主", "剛睡醒就掉寶", "奇岩最美風景",
        "不掉寶不睡覺", "掛機喝珍奶", "我真的沒搶怪", "先讓我撿個祝武", "白水背不動了",
    ],
}

NPC_NAME_POOL = [
    *[nm for lst in WHALE_NAMES_BY_CLS_SEX.values() for nm in lst],
    *[nm for lst in CLS_SEX_NAMES.values() for nm in lst],
    *MEME_NAMES_BY_SEX[0],
    *MEME_NAMES_BY_SEX[1],
]


def ench_rate(kind: str, ench: int, safe: int, blessed: bool = False, uncapped: bool = False) -> float:
    """復刻 game.js:enchRate 的真實成功率公式（一般卷最高 +9；祝防最高 +10、祝武最高 +21）"""
    if safe < 0:
        return 0.0
    cap = ENCH_MAX_BW if kind == "weapon" else ENCH_MAX_B
    if not uncapped and ench >= cap:
        return 0.0
    if ench >= ENCH_MAX:
        if not blessed:
            return 0.002 if uncapped else 0.0
        if kind == "weapon":
            idx = ench - ENCH_MAX
            return ENCH_BLESS_W[idx] if 0 <= idx < len(ENCH_BLESS_W) else 0.0
        return ENCH_BLESS_A9
    ch = max(ENCH_MIN, ENCH_BASE - ENCH_STEP * (ench - safe))
    table = ENCH_HARD_W if kind == "weapon" else ENCH_HARD
    hs = 7 if kind == "weapon" else safe + 1
    if ench >= hs:
        idx = min(len(table) - 1, ench - hs)
        ch = min(ch, table[idx])
    if blessed:
        ch = min(1.0, ch * 1.5)
    return max(0.0, min(1.0, ch))


def _npc_enchant_step_prob(
    kind: str, cur_e: int, safe: int, blessed: bool = False, uncapped: bool = False
) -> float:
    """NPC 強化成功率：安定前必過；超過安定值 +2 以內減半；超過安定值 +2 恢復正常機率"""
    if cur_e < safe:
        return 1.0
    p = ench_rate(kind, cur_e, safe, blessed=blessed, uncapped=uncapped)
    if 0 <= safe <= cur_e < safe + 2:
        return p / 2.0
    return p


def _extract_js_object(text: str, marker: str) -> Any:
    """從 JS const X = {...}; 或 Object.assign(ITEMS, {...}); 中安全擷取 JSON 結構"""
    idx = text.find(marker)
    if idx < 0:
        raise ValueError(f"Marker not found: {marker}")
    pos_obj = text.find("{", idx)
    pos_arr = text.find("[", idx)
    cands = [p for p in (pos_obj, pos_arr) if p >= 0]
    if not cands:
        raise ValueError(f"No JSON start after marker: {marker}")
    start = min(cands)
    open_ch = text[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return json.loads(text[start : i + 1])
    raise ValueError(f"Unclosed JSON block for marker: {marker}")


class GameDatabase:
    """從 1_完整版（或指定 --data-dir）解析所有遊戲基礎數值"""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.items: dict[int, dict[str, Any]] = {}
        self.itemuse: dict[int, str] = {}
        self.startw: dict[str, int] = {}
        self.gear_prices: dict[int, int] = {}
        self.monsters: list[dict[str, Any]] = []
        self.monsters_by_id: dict[int, dict[str, Any]] = {}
        self.expt: list[int] = []
        self.mexp: dict[int, int] = {}
        self.bxp: dict[int, int] = {}
        self.rec: dict[int, int] = {}
        self.stages: list[dict[str, Any]] = []
        self.segments: list[dict[str, Any]] = []
        self.diffs: list[dict[str, Any]] = []
        self.stage_mobs: set[int] = set()
        self.recipes: list[dict[str, Any]] = []
        self.recipes_by_out: dict[int, list[dict[str, Any]]] = {}
        self.recipe_inputs: set[int] = set()
        self.base_mat_ids: frozenset[int] = frozenset()
        self.item_fx: dict[int, dict[str, float]] = {}
        self.no_drop: set[int] = set(NO_DROP)
        self.no_sell: set[int] = set(NO_SELL)
        self.matk: dict[int, float] = dict(MATK)
        self.chest_mats: list[int] = list(CHEST_MATS)
        self.box_pool: list[int] = []
        self.shop_anchor: dict[int, int] = {}
        self.vnpc_shop: dict[int, int] = {}
        self.buyp: dict[int, int] = {}
        self.item_base_power0: dict[int, float] = {}
        self.coll_groups: list[dict[str, Any]] = []
        self.market_base: dict[int, int] = {}
        self.dolls: dict[str, dict[str, Any]] = {}
        self.mcards_cat: list[dict[str, Any]] = []
        self.mcard_by_id: dict[int, dict[str, Any]] = {}
        self.mcard_fx: dict[str, tuple[str, list[int]]] = {
            "fire": ("dmgpct", [1, 2, 5]),
            "water": ("shield", [6, 12, 30]),
            "wind": ("hit", [1, 2, 5]),
            "earth": ("hp", [10, 20, 50]),
            "none": ("exppct", [2, 4, 10]),
        }
        self.msock_slots: dict[str, int] = {
            "weapon": 3, "helm": 1, "armor": 1, "pants": 1,
            "boots": 1, "glove": 1, "shield": 1, "cloak": 1,
        }
        self.mcard_drop_mob: float = 0.02
        self.mcard_drop_boss: float = 0.15
        self.mcard_fuse_rate: dict[int, float] = {1: 0.55, 2: 0.30}
        self.mcard_unsock: dict[int, tuple[int, int]] = {
            1: (100_000, 5), 2: (500_000, 20), 3: (2_000_000, 50),
        }

        self._load()

    def _read(self, name: str) -> str:
        return (self.data_dir / name).read_text(encoding="utf-8")

    def _load(self) -> None:
        # 1. items.js / items2.js / items3.js
        for fn, marker in [
            ("items.js", "const ITEMS="),
            ("items2.js", "Object.assign(ITEMS,"),
            ("items3.js", "Object.assign(ITEMS,"),
        ]:
            obj = _extract_js_object(self._read(fn), marker)
            for k, v in obj.items():
                iid = int(k)
                self.items[iid] = v

        # 移除地圖傳送捲或活動/測試專用不可交易品
        gear_text = self._read("items3.js")
        gearcats = _extract_js_object(gear_text, "const GEARCATS=")
        for cat in gearcats:
            for entry in cat.get("ids", []):
                iid, pr = int(entry[0]), int(entry[1])
                if pr > 1:
                    self.gear_prices[iid] = max(self.gear_prices.get(iid, 0), pr * 10)

        # 2. itemuse.js
        iu_txt = self._read("itemuse.js")
        for k, v in _extract_js_object(iu_txt, "const ITEMUSE=").items():
            self.itemuse[int(k)] = str(v)
        for k, v in _extract_js_object(iu_txt, "const STARTW=").items():
            self.startw[str(k)] = int(v)
        self.startw.setdefault("elf", 172)

        # 2b. game.js 內嵌補給道具 (皮革 / 勇敢藥水 / 黃金箭 / 米索莉箭 等) + craftdb.js (44件道具 + 112配方)
        game_txt = self._read("game.js")
        try:
            inline_items = _extract_js_object(game_txt, "Object.assign(ITEMS, Object.fromEntries(Object.entries(")
            for k, v in inline_items.items():
                iid = int(k)
                if iid not in self.items:
                    self.items[iid] = v
        except Exception:
            pass
        # 2b-2. V184 + V357 內嵌道具（含 3 條腰帶、四靈戒、黑暗之劍、鎖鏈劍、藍/綠寶石等）
        v184_357_m = re.search(r"/\*V184.*?\*/(.*?)/\*V390", game_txt, re.S)
        if v184_357_m:
            vtxt_early = v184_357_m.group(1)
            for om in re.finditer(r"Object\.assign\(ITEMS,\s*\{", vtxt_early):
                try:
                    blk_it = _extract_js_object(vtxt_early[om.start():], "Object.assign(ITEMS,")
                    for k, v in blk_it.items():
                        self.items[int(k)] = v
                except Exception:
                    pass
            for um in re.finditer(r"Object\.assign\(ITEMUSE,\s*\{", vtxt_early):
                try:
                    blk_use = _extract_js_object(vtxt_early[um.start():], "Object.assign(ITEMUSE,")
                    for k, v in blk_use.items():
                        self.itemuse[int(k)] = str(v)
                except Exception:
                    pass
            if 23 in self.items and 272 in self.items:
                b23 = self.items[23]
                self.items[272] = {**self.items[272], "dmgS": b23.get("dmgS", 0), "dmgL": b23.get("dmgL", 0), "hit": b23.get("hit", 0), "dmg": b23.get("dmg", 0), "add": {}}
            for nid_s, bid_s, s_nm in re.findall(r"sc\(\s*(\d+)\s*,\s*(\d+)\s*,\s*'([^']+)'\s*\)", vtxt_early):
                bid_i, nid_i = int(bid_s), int(nid_s)
                if bid_i in self.items and nid_i not in self.items:
                    self.items[nid_i] = {**self.items[bid_i], "id": nid_i, "name": s_nm}
        for iid, nm in [(90074, "必成功對盔甲施法的卷軸"), (90087, "必成功對武器施法的卷軸")]:
            self.items.setdefault(iid, {"id": iid, "name": nm, "kind": "etc", "type": "scroll", "use": "zel" if iid == 90074 else "dai", "stack": 1})
        self.items.setdefault(40079, {"id": 40079, "name": "傳送回家的卷軸", "kind": "etc", "type": "scroll", "use": "home", "stack": 1})

        # 2c. V390 新增 13 把武器與 ITEMUSE（從 game.js 解析，不手動硬寫以免日後飄移）
        v390_m = re.search(r"/\*V390.*?\*/(.*?)try\s*\{\s*ITEMS\[49601\]", game_txt, re.S)
        if v390_m:
            vtxt = v390_m.group(1)
            for bm in re.finditer(r"(\d+):\s*B\(\s*\1\s*,\s*'([^']+)'\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*(\{[^}]+\}))?\s*\)", vtxt):
                iid = int(bm.group(1))
                add_o: dict[str, int] = {}
                if bm.group(8):
                    for ak, av in re.findall(r"(\w+)\s*:\s*([0-9-]+)", bm.group(8)):
                        add_o[ak] = int(av)
                self.items[iid] = {"id": iid, "name": bm.group(2), "kind": "weapon", "type": "bow", "inv": int(bm.group(3)), "dmgS": int(bm.group(4)), "dmgL": int(bm.group(5)), "safe": 6, "hit": int(bm.group(6)), "dmg": int(bm.group(7)), "elf": 1, "minlvl": 0, "add": add_o, "bowHit": 0, "bowDmg": 0}
            for km in re.finditer(r"(\d+):\s*K\(\s*\1\s*,\s*'([^']+)'\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*(\{[^}]+\}))?\s*\)", vtxt):
                iid = int(km.group(1))
                add_o = {}
                if km.group(9):
                    for ak, av in re.findall(r"(\w+)\s*:\s*([0-9-]+)", km.group(9)):
                        add_o[ak] = int(av)
                self.items[iid] = {"id": iid, "name": km.group(2), "kind": "weapon", "type": "kiringku", "inv": int(km.group(3)), "dmgS": int(km.group(4)), "dmgL": int(km.group(5)), "safe": int(km.group(8)), "hit": int(km.group(6)), "dmg": int(km.group(7)), "elf": 0, "minlvl": 0, "add": add_o, "bowHit": 0, "bowDmg": 0}
            for lm in re.finditer(r"(\d+):\s*\{\s*id:\s*\1\s*,\s*name:\s*'([^']+)'\s*,\s*kind:\s*'weapon'\s*,\s*type:\s*'([^']+)'\s*,\s*inv:\s*(\d+)\s*,\s*dmgS:\s*(\d+)\s*,\s*dmgL:\s*(\d+)\s*,\s*safe:\s*(\d+)\s*,\s*hit:\s*(\d+)\s*,\s*dmg:\s*(\d+)", vtxt):
                iid = int(lm.group(1))
                self.items[iid] = {"id": iid, "name": lm.group(2), "kind": "weapon", "type": lm.group(3), "inv": int(lm.group(4)), "dmgS": int(lm.group(5)), "dmgL": int(lm.group(6)), "safe": int(lm.group(7)), "hit": int(lm.group(8)), "dmg": int(lm.group(9)), "elf": 0, "minlvl": 0, "add": {}, "bowHit": 0, "bowDmg": 0}
            for um in re.finditer(r"(\d+):\s*'([01]{7})'", vtxt):
                self.itemuse[int(um.group(1))] = um.group(2)

        # 2d. V418 傳奇武器（21 把 601..621：僅惡夢傲慢首領掉落，從 game.js 同步解析，不進一般商店／寶箱）
        v418_m = re.search(r"/\*V418.*?\*/(.*?)window\.LGDESC", game_txt, re.S)
        if v418_m:
            vtxt = v418_m.group(1)
            for k, v in _extract_js_object(vtxt, "Object.assign(ITEMS,").items():
                self.items[int(k)] = v
            if "Object.assign(ITEMUSE," in vtxt:
                for k, v in _extract_js_object(vtxt, "Object.assign(ITEMUSE,").items():
                    self.itemuse[int(k)] = str(v)

        craft_path = self.data_dir / "craftdb.js"
        if craft_path.exists():
            try:
                cdb = _extract_js_object(craft_path.read_text(encoding="utf-8"), "CRAFTDB=")
            except Exception:
                cdb = _extract_js_object(craft_path.read_text(encoding="utf-8"), "CRAFTDB =")
            for k, v in (cdb.get("addItems") or {}).items():
                iid = int(k)
                if iid not in self.items:
                    self.items[iid] = v
            for k, v in (cdb.get("addUse") or {}).items():
                iid = int(k)
                if iid not in self.itemuse:
                    self.itemuse[iid] = str(v)
            for r in (cdb.get("recipes") or []):
                oid = int(r["out"])
                rec = {
                    "out": oid,
                    "outName": r.get("outName", ""),
                    "cat": r.get("cat", "other"),
                    "inputs": [(int(a), int(b)) for a, b in (r.get("inputs") or [])],
                    "yield": max(1, int(r.get("yield", 1))),
                    "gold": int(r.get("gold", 0)),
                    "coin": int(r.get("coin", 0)),
                    "via": r.get("via", ""),
                }
                self.recipes.append(rec)
                self.recipes_by_out.setdefault(oid, []).append(rec)
        self.recipe_inputs = {in_id for r in self.recipes for in_id, _ in r["inputs"]}
        self.base_mat_ids = frozenset(self.recipe_inputs - set(self.recipes_by_out.keys()))

        # 與 game.js 保持一致：精靈餅乾/勇敢藥水標記為藥水類
        if 40068 in self.items:
            self.items[40068] = {**self.items[40068], "type": "potion", "use": "power"}
        if 40014 in self.items:
            self.items[40014] = {**self.items[40014], "type": "potion", "use": "power"}

        # 3. plevel.js
        pl_txt = self._read("plevel.js")
        self.expt = [int(x) for x in _extract_js_object(pl_txt, "const EXPT=")]
        self.mexp = {int(k): int(v) for k, v in _extract_js_object(pl_txt, "const MEXP=").items()}
        self.bxp = {int(k): int(v) for k, v in _extract_js_object(pl_txt, "const BXP=").items()}
        # REC 鍵為數字未加引號，用正則抓出
        rec_m = re.search(r"const REC=\{([^}]+)\}", pl_txt)
        if rec_m:
            for k, v in re.findall(r"(\d+)\s*:\s*(\d+)", rec_m.group(1)):
                self.rec[int(k)] = int(v)

        # 4. data.js + game.js 內嵌 V182 亞丁王國 & V184 傲慢之塔怪物
        data_obj = _extract_js_object(self._read("data.js"), "const DATA=")
        self.monsters = data_obj.get("monsters", [])
        self.monsters_by_id = {int(m["id"]): m for m in self.monsters}
        for pm_push in re.finditer(r"DATA\.monsters\.push\.apply\(DATA\.monsters,\s*(\[[^\n]+\])\s*\)", game_txt):
            try:
                extra_ms = json.loads(pm_push.group(1))
            except Exception:
                continue
            for m in extra_ms:
                if not isinstance(m, dict) or m.get("id") is None:
                    continue
                mid_e = int(m["id"])
                norm_drops: list[dict[str, Any]] = []
                for dr in m.get("drops") or []:
                    if isinstance(dr, list) and len(dr) >= 4:
                        norm_drops.append({"item": int(dr[0]), "min": int(dr[1]), "max": int(dr[2]), "chance": int(dr[3])})
                    elif isinstance(dr, dict) and dr.get("item") is not None:
                        norm_drops.append(dr)
                m_copy = {**m, "id": mid_e, "drops": norm_drops}
                if mid_e in self.monsters_by_id:
                    idx_old = next((idx for idx, om in enumerate(self.monsters) if int(om["id"]) == mid_e), None)
                    if idx_old is not None:
                        self.monsters[idx_old] = m_copy
                else:
                    self.monsters.append(m_copy)
                self.monsters_by_id[mid_e] = m_copy

        # 5. game.js (動態抽取掉落倍率、禁掉品、寶箱池、ITEMFX 特效、商店價格、關卡池與 V082 怪物卡片)
        self._parse_game_constants(game_txt)
        self._parse_item_fx(game_txt)
        self._parse_shop_anchors(game_txt)
        self._build_item_base_powers()
        self._parse_stages(game_txt)
        self._parse_mcards(game_txt)
        if (self.data_dir / "dolls.js").exists():
            try:
                dolls_arr = _extract_js_object(self._read("dolls.js"), "const DOLLS=")
                if isinstance(dolls_arr, list):
                    for d in dolls_arr:
                        if isinstance(d, dict) and d.get("id") is not None:
                            did = str(d["id"])
                            self.dolls[did] = {
                                "id": did,
                                "name": str(d.get("name") or did).strip(),
                                "pw": d.get("pw") if isinstance(d.get("pw"), list) else [],
                            }
            except Exception as e:
                print(f"[WARN] 解析 dolls.js 失敗: {e}", file=sys.stderr)
        self._compute_all_base_prices()
        self._build_coll_groups()

        # 曼孟隨機裝備箱獎池（以 GEARCATS 與有效裝備動態建構，未來加新裝自動進池）
        dyn_box = [iid for iid in self.gear_prices if self.items.get(iid, {}).get("kind") in ("weapon", "armor") and iid != 172 and not self.items.get(iid, {}).get("lg")]
        self.box_pool = dyn_box or [x for x in (180, 169, 125, 29, 47, 52, 102, 148, 20011, 20033, 20063, 20154, 20210, 20264) if x in self.items]

    def _parse_game_constants(self, game_txt: str) -> None:
        m_nd = re.search(r"NO_DROP\s*=\s*new Set\(\[([^\]]+)\]\)", game_txt)
        if m_nd:
            ids = {int(x) for x in re.findall(r"\d+", m_nd.group(1))}
            if ids:
                self.no_drop = ids
        m_ns = re.search(r"const NOSELL\s*=\s*new Set\(\[([^\]]+)\]\)", game_txt)
        if m_ns:
            ids = {int(x) for x in re.findall(r"\d+", m_ns.group(1))}
            if ids:
                self.no_sell = ids
        m_cm = re.search(r"const CHEST_MATS\s*=\s*\[([^\]]+)\]", game_txt)
        if m_cm:
            arr = [int(x) for x in re.findall(r"\d+", m_cm.group(1))]
            if arr:
                self.chest_mats = arr
        m_mk = re.search(r"const MATK\s*=\s*\{([^}]+)\}", game_txt)
        if m_mk:
            parsed: dict[int, float] = {}
            for k_s, v_s in re.findall(r"(\d+)\s*:\s*([0-9.\s/]+)", m_mk.group(1)):
                v_s = v_s.strip()
                if "/" in v_s:
                    parts = v_s.split("/", 1)
                    denom = float(parts[1].strip())
                    if denom > 0:
                        parsed[int(k_s)] = float(parts[0].strip()) / denom
                else:
                    parsed[int(k_s)] = float(v_s)
            if parsed:
                self.matk = parsed

    def _parse_item_fx(self, game_txt: str) -> None:
        m_fx = re.search(r"const ITEMFX\s*=\s*\{(.*?)\n\s*\};", game_txt, re.S)
        if m_fx:
            body = re.sub(r"/\*.*?\*/", "", m_fx.group(1))
            for iid_s, kv_s in re.findall(r"(\d+)\s*:\s*\{([^}]+)\}", body):
                fx: dict[str, float] = {}
                for k, v in re.findall(r"([A-Za-z_]+)\s*:\s*([0-9.+-]+)", kv_s):
                    fx[k] = float(v)
                if fx:
                    self.item_fx[int(iid_s)] = fx
        v184_357_m = re.search(r"/\*V184.*?\*/(.*?)/\*V390", game_txt, re.S)
        if v184_357_m:
            vtxt_fx = v184_357_m.group(1)
            for fx_marker in ("const _v184Fx =", "const F ="):
                if fx_marker in vtxt_fx:
                    try:
                        fx_obj = _extract_js_object(vtxt_fx, fx_marker)
                        for k_s, kv_o in fx_obj.items():
                            if isinstance(kv_o, dict):
                                iid_fx = int(k_s)
                                self.item_fx[iid_fx] = {str(ak): float(av) for ak, av in kv_o.items() if isinstance(av, (int, float))}
                                if iid_fx in self.items:
                                    self.items[iid_fx] = {**self.items[iid_fx], "fx": kv_o, "uq": 1}
                    except Exception:
                        pass

    def _parse_mcards(self, game_txt: str) -> None:
        m_fx = re.search(r"const MCARD_FX\s*=\s*\{([^\n]+)\};", game_txt)
        if m_fx:
            for el_s, k_s, arr_s in re.findall(r"(\w+)\s*:\s*\[\s*'(\w+)'\s*,\s*\[([^\]]+)\]\s*\]", m_fx.group(1)):
                vals = [int(x) for x in re.findall(r"\d+", arr_s)]
                if len(vals) == 3:
                    self.mcard_fx[el_s] = (k_s, vals)

        m_sl = re.search(r"const MSOCK_SLOTS\s*=\s*\{([^}]+)\}", game_txt)
        if m_sl:
            slots: dict[str, int] = {}
            for k_s, v_s in re.findall(r"(\w+)\s*:\s*(\d+)", m_sl.group(1)):
                slots[k_s] = int(v_s)
            if slots:
                self.msock_slots = slots

        m_dm = re.search(r"const MCARD_DROP_MOB\s*=\s*([0-9.]+)\s*,\s*MCARD_DROP_BOSS\s*=\s*([0-9.]+)\s*,\s*MCARD_FUSE_RATE\s*=\s*\{([^}]+)\}", game_txt)
        if m_dm:
            self.mcard_drop_mob = float(m_dm.group(1))
            self.mcard_drop_boss = float(m_dm.group(2))
            for k_s, v_s in re.findall(r"(\d+)\s*:\s*([0-9.]+)", m_dm.group(3)):
                self.mcard_fuse_rate[int(k_s)] = float(v_s)

        m_un = re.search(r"MUNSOCK\s*=\s*\{([^\n]+)\};", game_txt)
        if m_un:
            for s_s, g_s, c_s in re.findall(r"(\d+)\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]", m_un.group(1)):
                self.mcard_unsock[int(s_s)] = (int(g_s), int(c_s))

        m_cat = re.search(r"const MCARD_CAT\s*=\s*\[(.*?)\n\s*\];", game_txt, re.S)
        if m_cat:
            cat: list[dict[str, Any]] = []
            by_id: dict[int, dict[str, Any]] = {}
            for obj_s in re.findall(r"\{[^}]+\}", m_cat.group(1)):
                id_m = re.search(r"id\s*:\s*(\d+)", obj_s)
                n_m = re.search(r"n\s*:\s*'([^']+)'", obj_s)
                el_m = re.search(r"el\s*:\s*'([^']+)'", obj_s)
                lv_m = re.search(r"lv\s*:\s*(\d+)", obj_s)
                ci_m = re.search(r"ci\s*:\s*'([^']+)'", obj_s)
                if id_m and n_m and el_m and lv_m:
                    row = {
                        "id": int(id_m.group(1)),
                        "n": n_m.group(1),
                        "el": el_m.group(1),
                        "lv": int(lv_m.group(1)),
                        "ci": ci_m.group(1) if ci_m else "",
                    }
                    cat.append(row)
                    by_id[row["id"]] = row
            if cat:
                self.mcards_cat = cat
                self.mcard_by_id = by_id

    def _parse_shop_anchors(self, game_txt: str) -> None:
        # 先讀舊版 SHOPSELL 當預設，再以村莊 NPC 商店 (莫瑞塔 70033 等) 實售價優先覆蓋
        m_ss = re.search(r"const SHOPSELL\s*=\s*(\[\[.*?\]\]);", game_txt)
        if m_ss:
            for iid, pr in json.loads(m_ss.group(1)):
                self.shop_anchor[int(iid)] = int(pr)
        for sm in re.finditer(r"shop:\s*\[([^\n;]+)\]", game_txt):
            for iid_s, pr_s in re.findall(r"\[\s*(\d+)\s*,\s*(\d+)\s*\]", sm.group(1)):
                iid, pr = int(iid_s), int(pr_s)
                if iid not in self.vnpc_shop or pr < self.vnpc_shop[iid]:
                    self.vnpc_shop[iid] = pr
        for iid, pr in self.vnpc_shop.items():
            self.shop_anchor[iid] = pr
        m_bp = re.search(r"const BUYP\s*=\s*\{([^}]+)\};", game_txt)
        if m_bp:
            for iid_s, pr_s in re.findall(r"(\d+)\s*:\s*(\d+)", m_bp.group(1)):
                self.buyp[int(iid_s)] = int(pr_s)

    def _build_item_base_powers(self) -> None:
        clss = tuple(CLS_ZH.keys())
        for iid, it in self.items.items():
            if it.get("kind") in ("weapon", "armor"):
                self.item_base_power0[iid] = max((self.item_power_score(c, iid, 0) for c in clss), default=0.0)

    def _build_coll_groups(self) -> None:
        grp: dict[str, list[int]] = {}
        gear_ids: set[int] = set()
        for iid, it in self.items.items():
            kind = it.get("kind")
            if kind not in ("weapon", "armor"):
                continue
            gear_ids.add(int(iid))
            gk = str(it.get("type") or "weapon") if kind == "weapon" else str(it.get("slot") or it.get("type") or "armor")
            grp.setdefault(gk, []).append(int(iid))
        _GEAR_ITEM_IDS.clear()
        _GEAR_ITEM_IDS.update(gear_ids)
        order = list(COLL_LOCAL_DEF.keys()) + [k for k in grp if k not in COLL_LOCAL_DEF]
        groups: list[dict[str, Any]] = []
        for gk in order:
            ids = sorted(grp.get(gk) or [])
            if not ids:
                continue
            is_w = self.items[ids[0]].get("kind") == "weapon"
            c_def = COLL_LOCAL_DEF.get(gk, (gk, 1 if is_w else 0, "hp", 20))
            groups.append({
                "k": gk,
                "n": c_def[0],
                "w": bool(c_def[1]),
                "stat": c_def[2],
                "val": int(c_def[3]),
                "ids": set(ids),
                "total": len(ids),
                "grant": len(ids) > 1,
            })
        self.coll_groups = groups

    def _parse_stages(self, game_txt: str) -> None:
        # 建立怪物名稱索引，方便解析 byNames / byNamesX
        by_name_all: dict[str, list[dict[str, Any]]] = {}
        for m in self.monsters:
            if m.get("boss") or m.get("gi"):
                continue
            by_name_all.setdefault(m.get("name", ""), []).append(m)

        # 動態蒐集所有怪物名稱陣列常數 (如 GL_POOL_D 等) 與首領變數對應 (BX(id) / monsters.find(id))
        named_pools: dict[str, list[str]] = {
            "GL_POOL_D": ["夏洛伯", "骷髏斧手", "骷髏弓箭手", "楊果里恩", "骷髏槍兵", "食屍鬼", "長者", "食人妖精"],
        }
        for pm in re.finditer(r"const ([A-Z0-9_]+)\s*=\s*\[([^\]]+)\]", game_txt):
            vn, raw_arr = pm.group(1), pm.group(2)
            strs = re.findall(r"['\"]([^'\"]+)['\"]", raw_arr)
            if strs and any(s in by_name_all for s in strs):
                named_pools[vn] = strs

        named_boss_map = {
            "BOSS": 45600,
            "BAPH": 45573,
            "UNAW": 45583,
            "OGRE": 107032,
            "DKNIGHT": 45601,
            "MAGEB": 71020,
        }
        for bm in re.finditer(r"const ([A-Z0-9_]+)\s*=\s*(?:BX\((\d+)\)|DATA\.monsters\.find\([^=]+===\s*(\d+)\))", game_txt):
            named_boss_map[bm.group(1)] = int(bm.group(2) or bm.group(3))

        m_st = re.search(r"const STAGES\s*=\s*\[(.*?)\n\s*\];", game_txt, re.S)
        if not m_st:
            return

        # 解析 game.js 的關卡樓層血攻倍率與首領覆蓋血量 (DVHP / DVDMG / BOSSHP / BOSSK)
        dvhp_k = 0.2
        k_m = re.search(r"const DVHP_K\s*=\s*([0-9.]+)", game_txt)
        if k_m:
            dvhp_k = float(k_m.group(1))
        dvhp_map: dict[int, float] = {}
        dvhp_m = re.search(r"const DVHP\s*=\s*\{([^\}]+)\}", game_txt)
        if dvhp_m:
            for km in re.finditer(r"(\d+)\s*:\s*([0-9.]+)(?:\s*\*\s*DVHP_K)?", dvhp_m.group(0)):
                val = float(km.group(2)) * (dvhp_k if "DVHP_K" in km.group(0) else 1.0)
                dvhp_map[int(km.group(1))] = val
        dvdmg_map: dict[int, float] = {}
        dvdmg_m = re.search(r"const DVDMG\s*=\s*\{([^\}]+)\}", game_txt)
        if dvdmg_m:
            for km in re.finditer(r"(\d+)\s*:\s*([0-9.]+)", dvdmg_m.group(1)):
                dvdmg_map[int(km.group(1))] = float(km.group(2))
        boss_hp_map: dict[int, int] = {}
        bh_m = re.search(r"const BOSSHP\s*=\s*\{([^\}]+)\}", game_txt)
        if bh_m:
            for km in re.finditer(r"(\d+)\s*:\s*(\d+)", bh_m.group(1)):
                boss_hp_map[int(km.group(1))] = int(km.group(2))
        boss_k = 2.0
        bk_m = re.search(r"const BOSSK\s*=\s*([0-9.]+)", game_txt)
        if bk_m:
            boss_k = float(bk_m.group(1))

        raw_stages: list[dict[str, Any] | None] = []
        by_map_idx: dict[int, int] = {}
        gm_only_maps = {252, 253, 254, 2005, 610}
        tw_pools: list[list[int]] = []
        twp_m = re.search(r"twPool\.T=\s*(\[\[.*?\]\])", game_txt)
        if twp_m:
            try:
                tw_pools = [[int(x) for x in grp] for grp in json.loads(twp_m.group(1))]
            except Exception:
                tw_pools = []

        for line in m_st.group(1).splitlines():
            mid_m = re.search(r"mapId:\s*(\d+)", line)
            nm_m = re.search(r"name:\s*['\"]([^'\"]+)['\"]", line)
            if not mid_m or not nm_m:
                continue
            mid = int(mid_m.group(1))
            name = nm_m.group(1)
            is_nopool = "nopool: 1" in line

            boss_id = None
            bx_m = re.search(r"boss:\s*BX\((\d+)\)", line)
            bi_m = re.search(r"boss:\s*(\d+)\b", line)
            if bx_m:
                boss_id = int(bx_m.group(1))
            elif bi_m:
                boss_id = int(bi_m.group(1))
            else:
                bn_m = re.search(r"boss:\s*([A-Z0-9_]+)", line)
                if bn_m and bn_m.group(1) in named_boss_map:
                    boss_id = named_boss_map[bn_m.group(1)]

            if boss_id == 71014 and boss_id not in self.monsters_by_id and 45682 in self.monsters_by_id:
                boss_id = 45682

            if mid in gm_only_maps:
                raw_stages.append(None)
                continue

            tw_m = re.search(r"\btw:\s*(\d+)", line)
            tw_floor = int(tw_m.group(1)) if tw_m else 0
            rec_lv = self.rec.get(mid)
            if rec_lv is None:
                rec_lv = (30 + (tw_floor - 1) * 3) if tw_floor else 10
            pool_ids: list[int] = []
            if not is_nopool:
                ids_m = re.search(r"byIds\(\[([^\]]+)\]\)", line)
                names_m = re.search(r"byNamesX?\(\[([^\]]+)\]\)", line)
                twp_idx_m = re.search(r"twPool\((\d+)\)", line)
                if twp_idx_m and int(twp_idx_m.group(1)) < len(tw_pools):
                    pool_ids = [pid for pid in tw_pools[int(twp_idx_m.group(1))] if pid in self.monsters_by_id]
                if not pool_ids and ids_m:
                    pool_ids = [int(x.strip()) for x in ids_m.group(1).split(",") if x.strip().isdigit()]
                elif not pool_ids and names_m:
                    raw_names = re.findall(r"['\"]([^'\"]+)['\"]", names_m.group(1))
                    for rn in raw_names:
                        for mon in by_name_all.get(rn, []):
                            pool_ids.append(int(mon["id"]))
                elif not pool_ids:
                    matched_pool = next((vn for vn in named_pools if re.search(r"\b" + re.escape(vn) + r"\b", line)), None)
                    if matched_pool:
                        for rn in named_pools[matched_pool]:
                            for mon in by_name_all.get(rn, []):
                                pool_ids.append(int(mon["id"]))
                    elif re.search(r"\bMON\b", line):
                        pool_ids = [int(m["id"]) for m in self.monsters if not m.get("boss") and not m.get("gi") and m.get("lvl", 1) <= 18]
                    else:
                        # 未來新增關卡若採用其他寫法，自動依推薦等級 recLv 挑選附近一般怪進池
                        pool_ids = [int(m["id"]) for m in self.monsters if not m.get("boss") and not m.get("gi") and abs(int(m.get("lvl", 1)) - rec_lv) <= 8]
                pool_ids = [pid for pid in pool_ids if pid in self.monsters_by_id]
                if not pool_ids:
                    raw_stages.append(None)
                    continue
            elif boss_id not in self.monsters_by_id:
                raw_stages.append(None)
                continue

            dens_m = re.search(r"dens:\s*([0-9.]+)", line)
            dens_val = float(dens_m.group(1)) if dens_m else 1.0
            has_rush = bool(re.search(r"\brush:", line))
            has_waves = bool(re.search(r"\bwaves:", line))
            is_siege = bool(re.search(r"\bsiege:", line)) or (53 <= mid <= 56)

            pool_ms = [self.monsters_by_id[pid] for pid in pool_ids if pid in self.monsters_by_id]
            avg_mob_hp = (sum(max(30, int(m.get("hp", 60))) for m in pool_ms) / max(1, len(pool_ms))) if pool_ms else float(rec_lv * 8)
            avg_mob_lvl = (sum(max(1, int(m.get("lvl", rec_lv))) for m in pool_ms) / max(1, len(pool_ms))) if pool_ms else float(rec_lv)
            # 亞丁等未列入 plevel REC 表的後期地圖，比照 plevel 註解取怪物真實平均等級為 recLv（不誤當 Lv10 新手圖）
            if self.rec.get(mid) is None and not tw_floor and (mid in (2711, 2712, 3031, 3032, 3033, 3034) or re.search(r"\bad:\s*1\b", line)):
                rec_lv = max(10, int(round(avg_mob_lvl)))
            base_mobs = (20.0 + rec_lv * 1.15) * max(0.75, min(1.5, dens_val))
            if has_rush:
                base_mobs *= 1.25
            if has_waves:
                base_mobs *= 1.30
            if is_siege:
                base_mobs *= 1.32

            b_id = boss_id if boss_id in self.monsters_by_id else None
            b_hp_raw = 0
            b_lvl = rec_lv + 4
            if b_id:
                bmon = self.monsters_by_id[b_id]
                b_lvl = max(rec_lv + 2, int(bmon.get("lvl", rec_lv + 5)))
                b_hp_raw = boss_hp_map.get(mid, int(bmon.get("hp", 3000)))
                if not is_nopool:
                    b_hp_raw = min(200000, int(b_hp_raw * boss_k))

            st_obj = {
                "mapId": mid,
                "name": name,
                "recLv": rec_lv,
                "pool": pool_ids,
                "nopool": is_nopool,
                "bossId": b_id,
                "dens": dens_val,
                "rush": has_rush,
                "waves": has_waves,
                "siege": is_siege,
                "baseMobs": min(80.0, base_mobs),
                "avgMobHp": avg_mob_hp,
                "avgMobLv": avg_mob_lvl,
                "dvhp": dvhp_map.get(mid, 1.0),
                "dvdmg": dvdmg_map.get(mid, 1.0),
                "bossHp": max(2000, b_hp_raw),
                "bossLv": b_lvl,
                "tw": tw_floor,
                "isHighZone": bool(re.search(r"\b(?:or|ad|hl):\s*1\b", line)),
            }
            by_map_idx[mid] = len(raw_stages)
            raw_stages.append(st_obj)
            self.stages.append(st_obj)

        # 解析遊戲難度表 DIFF_NAMES / DIFFT
        diff_names = ["簡單", "普通", "困難", "惡夢"]
        dn_m = re.search(r"const DIFF_NAMES\s*=\s*\[([^\]]+)\]", game_txt)
        if dn_m:
            parsed_dn = re.findall(r"['\"]([^'\"]+)['\"]", dn_m.group(1))
            if len(parsed_dn) == 4:
                diff_names = parsed_dn
        dt_m = re.search(r"const DIFFT\s*=\s*\[(.*?)\];", game_txt, re.S)
        hard_scale = [0.58, 1.00, 1.42, 1.98]
        if dt_m:
            dt_body = re.sub(r"//[^\n]*", "", dt_m.group(1))
            parsed_dt = json.loads(re.sub(r"([a-zA-Z_]+)\s*:", r'"\1":', re.sub(r"1\s*/\s*3", "0.3333", re.sub(r"1\s*/\s*4", "0.25", "[" + dt_body + "]"))))
            for di, row in enumerate(parsed_dt[:4]):
                self.diffs.append({
                    "idx": di,
                    "name": diff_names[di],
                    "mon": float(row.get("mon", 1.0)),
                    "boss": float(row.get("boss", 1.0)),
                    "exp": float(row.get("exp", 1.0)),
                    "drop": float(row.get("drop", 1.0)),
                    "rare": float(row.get("rare", 1.0)),
                    "bossrw": float(row.get("bossrw", 1.0)),
                    "hard": hard_scale[di],
                })
        if not self.diffs:
            self.diffs = [
                {"idx": 0, "name": "簡單", "mon": 0.3333, "boss": 0.25, "exp": 2.0, "drop": 1.0, "rare": 0.5, "bossrw": 0.5, "hard": 0.58},
                {"idx": 1, "name": "普通", "mon": 1.0, "boss": 1.0, "exp": 2.0, "drop": 2.0, "rare": 2.0, "bossrw": 2.0, "hard": 1.00},
                {"idx": 2, "name": "困難", "mon": 2.0, "boss": 2.0, "exp": 4.0, "drop": 3.5, "rare": 4.0, "bossrw": 4.0, "hard": 1.42},
                {"idx": 3, "name": "惡夢", "mon": 4.0, "boss": 4.0, "exp": 7.0, "drop": 6.0, "rare": 8.0, "bossrw": 6.0, "hard": 1.98},
            ]

        # 解析 SEGMENTS 完整流程路線（與前端選單完全一致）
        seg_m = re.search(r"const SEGMENTS\s*=\s*\{(.*?)\n\s*\};", game_txt, re.S)
        if seg_m:
            for item_m in re.finditer(r"label:\s*['\"]([^'\"]+)['\"][^}]*?s:\s*_si\((\d+)\)\s*,\s*e:\s*_si\((\d+)\)", seg_m.group(1)):
                label = item_m.group(1)
                s_mid, e_mid = int(item_m.group(2)), int(item_m.group(3))
                if s_mid in by_map_idx and e_mid in by_map_idx:
                    si, ei = by_map_idx[s_mid], by_map_idx[e_mid]
                    seg_sts = [st for st in raw_stages[si : ei + 1] if st is not None]
                    if seg_sts:
                        entry_rec = seg_sts[0]["recLv"]
                        peak_rec = max(st["recLv"] for st in seg_sts)
                        hi_mids = {2601, 2602, 2603, 360, 2701, 2702, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 2711, 2712, 3031, 3032, 3033, 3034, 101, 111, 121, 131, 141, 151, 161, 171, 181, 191}
                        self.segments.append({
                            "label": label,
                            "stages": seg_sts,
                            "entryRec": entry_rec,
                            "peakRec": peak_rec,
                            "minDiff": 1 if any(int(st.get("mapId", 0)) in hi_mids for st in seg_sts) else 0,
                        })
        if not self.segments:
            hi_mids = {2601, 2602, 2603, 360, 2701, 2702, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 2711, 2712, 3031, 3032, 3033, 3034, 101, 111, 121, 131, 141, 151, 161, 171, 181, 191}
            for st in self.stages:
                self.segments.append({"label": st["name"], "stages": [st], "entryRec": st["recLv"], "peakRec": st["recLv"], "minDiff": 1 if int(st.get("mapId", 0)) in hi_mids else 0})

        self.stages.sort(key=lambda s: (s["recLv"], s["mapId"]))
        self.segments.sort(key=lambda g: (g["entryRec"], g["peakRec"]))
        self.stage_mobs = {pid for s in self.stages for pid in s["pool"]} | {s["bossId"] for s in self.stages if s["bossId"]}

        # 補齊 V390~V392 傲慢之塔 10 段與亞丁 2 段動態掉落，讓 70NPC 估價與刷塔/亞丁可真實取得 13 把新武器
        v392_tw = [[270], [368], [204], [369], [181], [355], [184], [385, 275], [190, 271], [344, 372]]
        kiringku_wids = {270, 368, 369, 355, 385, 271, 344}
        tw_segs = [s for s in self.segments if any(st.get("mapId", 0) // 10 == 10 or st.get("mapId") in (101, 111, 121, 131, 141, 151, 161, 171, 181, 191) for st in s.get("stages", []))]
        def _inject_drop(mid: int, wid: int, ch: int, overwrite: bool = False) -> None:
            m = self.monsters_by_id.get(mid)
            if not m or wid not in self.items:
                return
            dr = m.setdefault("drops", [])
            for x in dr:
                if int(x.get("item", 0)) == wid:
                    if overwrite:
                        x["chance"] = ch
                    return
            dr.append({"item": wid, "min": 1, "max": 1, "chance": ch})
        for si, sg in enumerate(tw_segs[:10]):
            wids = v392_tw[si]
            tw_floor_tier = si + 1
            b_ch = 50000 if tw_floor_tier >= 10 else (45000 if tw_floor_tier >= 8 else 40000)
            for st in sg["stages"]:
                for mid in st.get("pool", []):
                    for wid in wids:
                        _inject_drop(mid, wid, 500 if wid in kiringku_wids else 2000, overwrite=True)
                if st.get("bossId"):
                    bid = st["bossId"]
                    for wid in wids:
                        _inject_drop(bid, wid, b_ch, overwrite=True)
                    bm = self.monsters_by_id.get(bid, {})
                    if bm.get("next"):
                        for wid in wids:
                            _inject_drop(int(bm["next"]), wid, b_ch, overwrite=True)
        ad_mids = {pid for s in self.stages if s.get("mapId") in (2711, 2712, 3031, 3032, 3033, 3034) for pid in (s["pool"] + ([s["bossId"]] if s.get("bossId") else []))}
        for mid in ad_mids:
            is_b = bool(self.monsters_by_id.get(mid, {}).get("boss"))
            for wid in (368, 369):
                _inject_drop(mid, wid, 35000 if is_b else 500, overwrite=True)
        # 補齊 game.js V357 動態注入掉落（含泰坦皮帶 20320、精神腰帶 20319、黑暗腰帶 20313 等）
        v357_drop_m = re.search(r"/\*\s*V357\s*單機模擬掉落補齊.*?\*/(.*?)/\*\s*V390", game_txt, re.S)
        if v357_drop_m:
            dblk = v357_drop_m.group(1)
            for gm in re.finditer(r"giveIds\(\[([^\]]+)\],\s*(\d+),\s*(\d+)\)", dblk):
                wid_g, ch_g = int(gm.group(2)), int(gm.group(3))
                for mid_s in gm.group(1).split(","):
                    if mid_s.strip().isdigit():
                        _inject_drop(int(mid_s.strip()), wid_g, ch_g, overwrite=True)
            for am in re.finditer(r"addDrop\(BX\((\d+)\),\s*(\d+),\s*(\d+)\)", dblk):
                _inject_drop(int(am.group(1)), int(am.group(2)), int(am.group(3)), overwrite=True)

    def _compute_all_base_prices(self) -> None:
        # 蒐集每個道具的所有掉落來源，同時區分是否在主線 43 張地圖內可刷到
        sources_by_item: dict[int, list[tuple[int, int, bool, float, bool]]] = {}
        for m in self.monsters:
            mid = int(m["id"])
            in_stage = mid in self.stage_mobs
            lvl = max(1, int(m.get("lvl", 1)))
            hp = max(1, int(m.get("hp", 1)))
            is_boss = bool(m.get("boss"))
            for dr in m.get("drops", []):
                iid = int(dr["item"])
                if iid == GOLD_ID or iid in self.no_drop:
                    continue
                eff_ch = max(1.0, float(dr.get("chance", 10000)) * self.matk.get(iid, 1.0))
                sources_by_item.setdefault(iid, []).append((lvl, hp, is_boss, eff_ch, in_stage))

        recipe_demand: dict[int, int] = {}
        for rec in self.recipes:
            for in_id, cnt in rec["inputs"]:
                recipe_demand[in_id] = recipe_demand.get(in_id, 0) + cnt

        def calc_drop_floor(iid: int, scale: float = 0.36, cap: int = 22_000_000) -> int:
            all_srcs = sources_by_item.get(iid, [])
            if not all_srcs:
                return 0
            # 若主線地圖中有此怪，優先用主線真實來源估算（避免把無關絕版/高圖拉進來）
            srcs = [s for s in all_srcs if s[4]] or all_srcs
            best_val = None
            all_boss = all(s[2] for s in srcs)
            for lvl, hp, is_boss, eff_ch, _ in srcs:
                toughness = lvl * 1400 + (hp ** 0.52) * 1050 + (180000 if is_boss else 0)
                scarcity = min(190.0, (1_000_000.0 / eff_ch) ** 0.62)
                val = toughness * scarcity * scale
                if best_val is None or val < best_val:
                    best_val = val
            res = int(best_val or 0)
            if all_boss:
                res = int(res * 1.35)
            return min(cap, res)

        FX_VALUE = {
            "leech": 650_000,   # 1% 吸血
            "drain": 720_000,   # 1% 護盾吸收
            "exp": 450_000,     # 經驗加成
            "dr": 420_000,      # 受傷減免
            "spd": 380_000,     # 移速加成
            "hpTR": 320_000,    # 每秒回血
            "mpTR": 320_000,    # 每秒回盾
            "mag": 220_000,     # 拾取範圍
        }

        # 第一階段：武器、防具、消耗品、掉落材料、寶石、魔法書初估底價
        for iid, it in self.items.items():
            if iid == GOLD_ID:
                continue
            kind = it.get("kind")
            typ = it.get("type")
            slot = it.get("slot") or typ
            nm = it.get("name", "")
            if kind in ("weapon", "armor"):
                add = it.get("add") or {}
                stat_score = sum(abs(v) for k, v in add.items() if k != "hp") * 85000 + abs(add.get("hp", 0)) * 4500
                fx_score = 0
                for fk, fv in self.item_fx.get(iid, {}).items():
                    unit_fx = FX_VALUE.get(fk, 180_000)
                    # leech/drain/exp 等百分比以 .01/.03 為基準，hpTR/dr/mpTR 以 1 為基準
                    mult = (fv / 0.01) if fv < 0.5 else fv
                    fx_score += int(unit_fx * max(0.8, min(2.0, mult)))

                power = (
                    it.get("dmgS", 0) * 4500
                    + it.get("dmgL", 0) * 3200
                    + it.get("hit", 0) * 14000
                    + it.get("dmg", 0) * 32000
                    + abs(it.get("ac", 0)) * 13500
                    + it.get("mdef", 0) * 13000  # 【特別版限定】3.80 MR 實裝後由 7500 調升為 13000
                    + it.get("dr", 0) * 75000
                    + it.get("bowHit", 0) * 16500
                    + it.get("bowDmg", 0) * 38000
                    + stat_score
                    + fx_score
                    + (100000 if it.get("minlvl", 0) >= 30 else 0)
                )
                drop_floor = calc_drop_floor(iid, scale=0.36, cap=22_000_000)
                acc_floor = 0
                if slot in ("ring", "amulet", "earring", "belt"):
                    acc_floor = 5_500_000 if (iid in sources_by_item or slot == "earring") else 4_500_000
                elif slot == "guarder":
                    acc_floor = 3_800_000

                # 若有多隻主線低/中階小怪都能掉 (如巨斧 14 隻怪各 1%)，不要被目錄標價×2硬拉太高；無野怪掉落品保留目錄價 2.0x 保底
                srcs = [s for s in sources_by_item.get(iid, []) if s[4]]
                easy_mob_drop = sum(1 for lvl, _, is_boss, eff_ch, _ in srcs if not is_boss and lvl <= 35 and eff_ch >= 8000) >= 2
                gp_raw = self.gear_prices.get(iid, 0)
                gp = gp_raw if easy_mob_drop else gp_raw * 2

                if iid == 172:
                    p = 50
                else:
                    p = max(3500, gp, int(power), drop_floor, acc_floor)
                if it.get("lg"):  # V418 傳奇武器保底高價估值，避免流入平價雜物區間
                    p = max(p, 80_000_000)
                if iid in (20172, 20177, 20181):  # 屬性手套
                    p = max(p, 950_000)
                elif iid == 126:  # 瑪那魔杖（無野怪掉落 + 1% 吸盾續航神器）
                    p = max(p, 1_550_000)
                elif iid == 20187:  # 力量手套（0.04% 怪手 / 食人巨魔血核心製作 + exp+2%）
                    p = max(p, 2_800_000)
                elif iid == 47:  # 沉默之劍
                    p = max(p, 1_650_000)
                elif iid in (20013, 20014, 20015):  # 魔法頭盔系列
                    p = max(p, 420_000)
            elif iid in self.shop_anchor:
                p = self.shop_anchor[iid]
            elif iid == SCROLL_ARMOR_BLESSED:  # 祝防：安定內跳+1~3、過安定×1.5、衝+10唯一通道
                p = 1_450_000
            elif iid == SCROLL_WEAPON_BLESSED:  # 祝武：同上，且武器需求極大
                p = 2_600_000
            elif iid == SCROLL_ARMOR_PERFECT:
                p = 6_500_000
            elif iid == SCROLL_WEAPON_PERFECT:
                p = 12_000_000
            elif iid in (240074, 240087):
                p = 160_000
            elif iid == 40088:  # 變形卷軸
                p = 12_000
            elif iid == 40513:  # 食人巨魔的血 (MATK=1/3, 力量手套核心卡關材，目標 155~210萬)
                p = min(2_100_000, max(1_550_000, int(calc_drop_floor(iid, scale=0.42))))
            elif iid == 84072:  # 純白的萬能藥 (Boss 25% / 菁英 4% 額外掉落，10個約680萬換一瓶萬能藥)
                p = 680_000
            elif iid == 80019:  # 哈爾巴斯的執念 (Lv63+ 高階掉落)
                p = min(240_000, max(110_000, int(calc_drop_floor(iid, scale=0.16))))
            elif iid == 40524:  # 黑色血痕
                p = min(120_000, max(48_000, int(calc_drop_floor(iid, scale=0.14))))
            elif iid == 40318:  # 魔法寶石 (65張配方核心觸媒)
                p = 18_000
            elif iid == 40405:  # 皮革 (一般大量製裝原料)
                p = 2_800
            elif iid in (40014, 40068):  # 勇敢藥水 / 精靈餅乾
                p = 15_000
            elif iid == 40070:  # 進化果實
                p = 50_000
            elif iid == 40743:  # 普通箭
                p = 5
            elif iid == 40744:  # 銀箭
                p = 15
            elif iid == 40745:  # 黃金箭
                p = 50
            elif iid == 40746:  # 米索莉箭
                p = 80
            elif iid == 40017:  # 解毒藥水
                p = 450
            elif iid == 40025:  # 失明藥水
                p = 150
            elif iid in (40499, 40496):  # 蘑菇汁 / 粗糙米索莉塊 (高MATK初階大量素材)
                p = 1_200 if iid == 40499 else 1_500
            elif iid in (40507, 40519):  # 安特之樹枝 / 潘的鬃毛 (MATK=12，一場掉3~6個)
                p = 1_800
            elif iid == 40506:  # 安特的水果 (MATK=9)
                p = 2_000
            elif iid == 40515:  # 元素石 (MATK=7.5)
                p = 2_500
            elif iid == 40494:  # 純粹的米索莉塊 (MATK=2.7 + 1:1 提煉自粗糙)
                p = 3_500
            elif iid == 88:  # 潘的角 (MATK=7.5)
                p = 5_500
            elif typ == "spellbook":
                df = calc_drop_floor(iid, scale=0.22, cap=2_500_000)
                if df > 0:
                    p = max(75_000, df)
                elif iid in (40223, 49135):  # 絕對屏障 / 幻覺：化身
                    p = 650_000
                elif iid >= 49130 or iid in (40230, 40231, 40269):
                    p = 480_000
                elif iid == 40196:  # 召喚術
                    p = 180_000
                else:
                    p = 95_000
            elif typ == "scroll":
                p = max(25_000, calc_drop_floor(iid, scale=0.12, cap=400_000)) if it.get("use") == "spell" else max(8_000, calc_drop_floor(iid, scale=0.08, cap=120_000))
            elif typ == "gem" or iid in (40044, 40045, 40048, 40049, 40052):
                # 依主線地圖實際會掉落的怪物數量、最低怪等級、是否進首領寶箱與配方搶奪量，精算每顆寶石真實稀缺價
                st_srcs = [s for s in sources_by_item.get(iid, []) if s[4]] or sources_by_item.get(iid, [])
                norm_srcs = [s for s in st_srcs if not s[2]]
                src_cnt = max(1, len(st_srcs))
                min_lvl = min((s[0] for s in st_srcs), default=30)
                in_chest = iid in self.chest_mats
                demand = recipe_demand.get(iid, 0)

                base_df = calc_drop_floor(iid, scale=0.075, cap=650_000)
                # 來源越少 (如高品藍主線僅3隻)、入門怪等級越高 (Lv.30+/40+)、且首領箱不會開出者，價格大幅拉開
                scarcity_mul = 1.0
                if src_cnt <= 3:
                    scarcity_mul *= 2.05
                elif src_cnt <= 6:
                    scarcity_mul *= 1.72
                elif src_cnt >= 13:
                    scarcity_mul *= 0.65
                if min_lvl >= 38:
                    scarcity_mul *= 1.45
                elif min_lvl >= 28:
                    scarcity_mul *= 1.38
                elif min_lvl <= 16 and len(norm_srcs) >= 4:
                    scarcity_mul *= 0.68
                if in_chest:
                    scarcity_mul *= 0.72

                if "高品質" in nm:
                    tier_floor = 120_000
                elif "品質" in nm:
                    tier_floor = 32_000
                else:
                    tier_floor = 18_000
                demand_add = demand * (14_000 if "高品質" in nm else 7_500 if "品質" in nm else 3_000)
                raw_p = int((max(tier_floor, base_df) * scarcity_mul) + demand_add)
                p = min(950_000 if "高品質" in nm else 360_000 if "品質" in nm else 90_000, max(tier_floor, raw_p))
            elif typ == "material":
                df = calc_drop_floor(iid, scale=0.05, cap=380_000)
                matk = self.matk.get(iid, 1.0)
                demand_bonus = 0 if matk >= 2.0 else min(8_000, recipe_demand.get(iid, 0) * 180)
                if "奧里哈魯根" in nm or "金屬板" in nm:
                    floor = 18_000
                else:
                    floor = 3_500
                p = max(floor + demand_bonus, df)
            elif typ == "potion":
                p = max(1_200, calc_drop_floor(iid, scale=0.04, cap=35_000))
            elif typ == "food" or "煙火" in nm or "仙女棒" in nm or iid in (40001, 40002, 40003, 40005, 40315):
                p = 90
            elif str(iid).startswith("81"):
                p = 260_000
            else:
                df = calc_drop_floor(iid, scale=0.06, cap=180_000)
                p = max(500, df)
            self.market_base[iid] = max(5, int(round(p / 10.0) * 10) if p >= 100 else int(p))

        # 第二階段：沿 CRAFTDB 112 張配方做由下而上成本傳導（合成料與成品裝價格貼合真實成本，避免中間料過度滾雪球）
        coin_val = 45_000
        for _pass in range(4):
            for rec in self.recipes:
                oid = rec["out"]
                if oid not in self.items or oid in self.no_sell or oid in (40068, 40494):
                    continue
                in_cost = sum(self.market_base.get(in_id, 2_000) * cnt for in_id, cnt in rec["inputs"])
                total_cost = in_cost + rec["gold"] + rec["coin"] * coin_val
                unit_cost = total_cost / max(1, rec["yield"])
                it = self.items[oid]
                kind = it.get("kind")
                has_mob_drop = oid in sources_by_item
                if not has_mob_drop and kind == "etc":
                    # 純製作中間素材：加上合理工本溢價 (1.06x)
                    target_p = int(round((unit_cost * 1.06) / 10.0) * 10)
                    self.market_base[oid] = max(self.market_base.get(oid, 500), target_p)
                elif kind in ("weapon", "armor"):
                    # 僅針對純製作或極稀有掉落裝備強制高於材料成本；一般普怪會大量掉落的裝 (如巨斧/戰斧) 不受過高配方成本綁架
                    st_eq_srcs = [s for s in sources_by_item.get(oid, []) if s[4]]
                    easy_eq = any(not is_b and lv <= 35 and ch >= 8000 for lv, _, is_b, ch, _ in st_eq_srcs)
                    if not easy_eq:
                        target_p = int(round((unit_cost * 1.15) / 10.0) * 10)
                        if target_p > self.market_base.get(oid, 0):
                            self.market_base[oid] = target_p

    def can_equip(self, cls: str, iid: int) -> bool:
        it = self.items.get(iid)
        if not it:
            return False
        kind = it.get("kind")
        if kind not in ("weapon", "armor"):
            return False
        if cls == "elf":
            if not it.get("elf"):
                return False
            if kind == "weapon" and it.get("type") != "bow":
                return False
        u = self.itemuse.get(iid)
        if u and cls != "elf":
            # itemuse 順序：royal(0), knight(1), mage(2), elf(3), darkelf(4), dk(5), ill(6)
            order = ["royal", "knight", "mage", "elf", "darkelf", "dk", "ill"]
            idx = order.index(cls)
            if u[idx] == "0":
                return False
        if kind == "weapon":
            if it.get("type") not in CLASS_WEAPONS.get(cls, set()):
                return False
        return True

    def item_power_score(self, cls: str, iid: int, ench: int = 0) -> float:
        it = self.items.get(iid)
        if not it:
            return -1.0
        kind = it.get("kind")
        add = it.get("add") or {}
        if kind == "weapon":
            typ = it.get("type", "")
            safe = max(0, int(it.get("safe", 6)))
            e = max(0, int(ench))
            # 【特別版限定】法杖滿安定 +1 SP、過安定每 +1 再 +1 SP（奇古獸不重複套用）
            staff_sp = (e - safe + 1 if e >= safe else 0) if (typ in ("staff", "tohandstaff") and safe > 0) else (e if typ in ("staff", "tohandstaff") else 0)
            if cls == "mage":
                # 【特別版限定】法師無普攻，武器以 SP／INT／魔法吸血吸盾特效為主，降低純物理傷害權重
                base = (it.get("dmgS", 0) + it.get("dmgL", 0)) * 0.1 + it.get("dmg", 0) * 0.2 + it.get("hit", 0) * 0.1
                base += (add.get("sp", 0) + staff_sp) * 5.0 + add.get("int", 0) * 2.5
                ench_pts = e * 0.4
            else:
                base = (it.get("dmgS", 0) + it.get("dmgL", 0)) * 0.5 + it.get("dmg", 0) * 1.4 + it.get("hit", 0) * 0.7
                if cls == "ill":
                    base += (add.get("sp", 0) + staff_sp) * 5.0 + add.get("int", 0) * 2.5
                elif cls == "elf":
                    base += it.get("bowDmg", 0) * 1.8 + it.get("bowHit", 0) * 0.9
                elif cls == "royal":
                    base += (add.get("sp", 0) + staff_sp) * 1.2
                ench_pts = e * 2.1
            fx = self.item_fx.get(iid, {})
            fx_pts = fx.get("leech", 0) * 450 + fx.get("drain", 0) * 500 + fx.get("exp", 0) * 120 + fx.get("spd", 0) * 100 + fx.get("hpTR", 0) * 2.5 + fx.get("mpTR", 0) * 2.5
            return base + ench_pts + sum(add.values()) * 1.2 + fx_pts
        if kind == "armor":
            ac_pts = abs(it.get("ac", 0)) + ench
            eff_mr = it.get("mdef", 0) + max(0, int(ench)) * _MDEF_ENCH_PER.get(iid, 0)  # 【特別版限定】含抗魔裝強化加 MR
            fx = self.item_fx.get(iid, {})
            fx_pts = fx.get("dr", 0) * 4.0 + fx.get("exp", 0) * 100 + fx.get("spd", 0) * 80 + fx.get("hpTR", 0) * 2.5 + fx.get("mpTR", 0) * 2.5
            return (
                ac_pts * 2.0
                + it.get("dr", 0) * 5.0
                + eff_mr * 1.2  # 【特別版限定】3.80 MR 實裝後由 0.6 調升至 1.2
                + it.get("bowDmg", 0) * (3.5 if cls == "elf" else 0.2)
                + it.get("bowHit", 0) * (2.0 if cls == "elf" else 0.1)
                + it.get("dmg", 0) * (3.0 if cls != "elf" else 0.5)
                + add.get("hp", 0) * 0.08
                + sum(v for k, v in add.items() if k != "hp") * 2.5
                + fx_pts
            )
        return 0.0

    def item_potential_score(self, cls: str, iid: int, ench: int = 0, extra_steps: int | None = None) -> float:
        """以（現有強化 vs 安全值上限）潛力計算裝備評分；用於穿裝與市集比價，避免 +0 高階裝被 +7/+8 基礎裝壓死。"""
        it = self.items.get(iid)
        if not it:
            return -1.0
        kind = it.get("kind")
        default_safe = 6 if kind == "weapon" else 4 if kind == "armor" else 0
        safe = max(0, int(it.get("safe", default_safe)))
        cur_e = max(0, int(ench))
        target = max(cur_e, safe) if extra_steps is None else max(cur_e, min(safe, cur_e + max(0, int(extra_steps))))
        return self.item_power_score(cls, iid, target)


def _town_scroll_cost(db: GameDatabase, kind: str) -> int:
    """回傳村莊莫瑞塔實售一般捲軸價格（1 倍：武卷 150,000／防卷 85,000）。"""
    scr_id = SCROLL_WEAPON_NORMAL if kind == "weapon" else SCROLL_ARMOR_NORMAL
    fallback = 150_000 if kind == "weapon" else 85_000
    return int(db.shop_anchor.get(scr_id, fallback))


def _system_sell_unit_price(
    db: GameDatabase,
    iid: int,
    ench: int,
    market: dict[str, int],
    est_override: int | None = None,
) -> int:
    """統一賣系統回收單價：+0 以 BUYP 優先；其餘依估價分三級 10% (<=1萬) / 5% (<=50萬) / 1% (>50萬)。"""
    if ench == 0 and iid in db.buyp:
        return max(1, int(db.buyp[iid]))
    est = max(1, int(est_override if est_override is not None else calc_expected_price(db, iid, ench, market)))
    if est <= 10_000:
        return max(1, int(est * 0.10))
    if est <= 500_000:
        return max(1, int(est * 0.05))
    return max(1, int(est * 0.01))


def _item_ench_quality_weight(db: GameDatabase, iid: int, it: dict[str, Any], base: float) -> float:
    """依武器／防具戰力與初始武資格算出品質折減係數，防止闊劍・皮帽等爛裝靠捲軸膨脹。"""
    kind = it.get("kind", "armor")
    safe = max(0, int(it.get("safe", 6 if kind == "weapon" else 4)))
    pwr0 = float(db.item_base_power0.get(iid, 0.0))
    if kind == "weapon":
        q = max(0.08, min(1.0, (max(0.5, pwr0) / 10.0) ** 1.5))
        if iid in db.startw.values():
            q = min(q, 0.35)
        return q
    if safe == 0 and base >= 1_000_000:
        return 1.0
    slot = it.get("slot", "armor")
    eff_pwr = pwr0 + max(0, safe - 4) * 2.0  # safe=6 精靈防具補回 +2 安全強化潛力
    slot_ref = 12.0 if slot == "armor" else 8.0 if slot == "pants" else 2.5
    return max(0.12, min(1.0, (max(0.4, eff_pwr) / slot_ref) ** 1.3))


def _expected_ench_price(
    db: GameDatabase,
    iid: int,
    ench: int,
    base_override: int | None = None,
    market: dict[str, int] | None = None,
) -> int:
    base = int(base_override if base_override is not None else db.market_base.get(iid, 1000))
    if ench <= 0:
        return base
    it = db.items.get(iid)
    if not it:
        return base
    safe = max(0, int(it.get("safe", 6 if it.get("kind") == "weapon" else 4)))
    kind = it.get("kind", "armor")
    scr_cost = float(_town_scroll_cost(db, kind))
    bscr_id = SCROLL_WEAPON_BLESSED if kind == "weapon" else SCROLL_ARMOR_BLESSED
    live_b = (market or {}).get(f"{bscr_id}_0")
    bscr_cost = float(live_b if live_b and live_b > 0 else db.market_base.get(bscr_id, int(scr_cost * 16)))

    qual = _item_ench_quality_weight(db, iid, it, float(base))
    base_ratio = min(1.0, max(0.10, float(base) / max(1.0, scr_cost)))
    scr_eff = (min(scr_cost * 1.08, max(8_000.0, float(base) * 0.45)) * qual) if base < scr_cost else (scr_cost * 1.08 * qual)
    bscr_eff = bscr_cost * qual * (0.35 + 0.65 * base_ratio)

    val = float(base)
    for step_e in range(ench):
        nxt = step_e + 1
        if step_e < safe:
            val += scr_eff
        elif safe == 0:
            p = max(0.015, ench_rate(kind, step_e, safe, blessed=True))
            raw_m = min(1.65 if nxt <= 9 else 1.35, 1.0 / (p ** 0.42))
            step_m = 1.0 + (raw_m - 1.0) * qual
            val = (val + bscr_eff) * step_m
        elif nxt <= 9:
            use_b = (step_e >= safe + 1)
            add_c = bscr_eff if use_b else min(scr_eff, val * 0.35)
            step_m = 1.0 + 1.5 * qual
            val = (val + add_c) * step_m
        else:
            step_m = 1.0 + 0.5 * qual
            val = (val + bscr_eff) * step_m
    return max(base, int(round(val / 10.0) * 10))


def calc_expected_price(db: GameDatabase, iid: int, ench: int, market: dict[str, int]) -> int:
    key = f"{iid}_{ench}"
    if key in market:
        return market[key]
    base_ov = market.get(f"{iid}_0") if ench > 0 else None
    res = _expected_ench_price(db, iid, ench, base_override=base_ov, market=market)
    if ench > 0:
        it_c = db.items.get(iid, {})
        q_c = _item_ench_quality_weight(db, iid, it_c, float(base_ov if base_ov is not None else db.market_base.get(iid, 1000))) if it_c.get("kind") in ("weapon", "armor") else 1.0
        step_mono_c = min(1.25, 1.06 + 0.19 * q_c)
        for prev_e in range(ench - 1, -1, -1):
            pk = f"{iid}_{prev_e}"
            if pk in market:
                floor_p = int(round((market[pk] * (step_mono_c ** (ench - prev_e))) / 5.0) * 5)
                if res < floor_p:
                    res = floor_p
                break
    market[key] = res
    return res


def item_event_cat(db: GameDatabase, iid: int) -> str:
    it = db.items.get(iid, {})
    kind = it.get("kind")
    if kind == "weapon":
        return "weapon"
    if kind == "armor":
        return "armor"
    t = it.get("type")
    if t == "gem" or 40044 <= iid <= 40055:
        return "gem"
    if t == "scroll" or iid in (40074, 40087, 140074, 140087, 90074, 90087, 40079):
        return "scroll"
    if t == "spellbook":
        return "spellbook"
    if t in ("potion", "arrow") or iid in (40010, 40011, 40012, 40014, 40068, 40743):
        return "potion"
    if t == "material" or iid in (88, 89, 100, 80019, 84072):
        return "material"
    return "etc"


def item_event_mult(db: GameDatabase, state: dict[str, Any], iid: int) -> float:
    ev = state.get("dailyEvent")
    if not ev:
        return 1.0
    mults = ev.get("mults") or {}
    cat = item_event_cat(db, iid)
    return float(mults.get(cat, mults.get("all", 1.0)))


def calc_live_price(db: GameDatabase, iid: int, ench: int, market: dict[str, int], state: dict[str, Any]) -> int:
    base_p = calc_expected_price(db, iid, ench, market)
    mult = item_event_mult(db, state, iid)
    return max(15, int(round(base_p * mult / 5.0) * 5))


def _parse_yahoo_chart(res_item: dict[str, Any]) -> tuple[float, dt.date, float, float] | None:
    """解析 Yahoo Finance chart 回應，依市場本地交易日去重並結合 regularMarketPrice"""
    meta = res_item.get("meta") or {}
    gmtoffset = int(meta.get("gmtoffset") or 0)
    timestamps = res_item.get("timestamp") or []
    closes_raw = ((res_item.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    daily_closes: dict[dt.date, float] = {}
    for ts, c in zip(timestamps, closes_raw):
        if ts is None or c is None:
            continue
        c_val = float(c)
        if c_val <= 0:
            continue
        d = dt.datetime.fromtimestamp(int(ts) + gmtoffset, dt.timezone.utc).date()
        daily_closes[d] = c_val

    mkt_ts = float(meta.get("regularMarketTime") or 0)
    mkt_price = float(meta.get("regularMarketPrice") or 0)
    if mkt_ts > 0 and mkt_price > 0:
        mkt_date = dt.datetime.fromtimestamp(int(mkt_ts) + gmtoffset, dt.timezone.utc).date()
        daily_closes[mkt_date] = mkt_price

    dates = sorted(daily_closes.keys())
    if len(dates) < 2:
        return None
    prev_d, cur_d = dates[-2], dates[-1]
    prev_c, cur_c = daily_closes[prev_d], daily_closes[cur_d]
    ret = (cur_c - prev_c) / prev_c
    return ret, cur_d, cur_c, mkt_ts


def _fetch_yahoo_daily_return(symbol: str, timeout: float = 5.0) -> tuple[float | None, float | None, str]:
    """抓取 Yahoo Finance 最新兩個有效交易日計算漲跌幅並回傳即時點數（不計算休市、直接取最新行情）"""
    best: tuple[float, dt.date, float, float] | None = None
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    for host in ("query1", "query2"):
        try:
            url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}?range=1mo&interval=1d"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            res = (data.get("chart") or {}).get("result") or []
            if not res:
                continue
            parsed = _parse_yahoo_chart(res[0])
            if parsed is not None:
                if best is None or (parsed[1], parsed[3]) > (best[1], best[3]):
                    best = parsed
        except Exception:
            continue
    if best is None:
        return None, None, "無資料"
    ret, cur_d, cur_c, _ = best
    return ret, cur_c, f"{cur_c:,.2f} ({ret * 100:+.2f}% · {cur_d.month}/{cur_d.day})"


def fetch_real_world_signals(timeout: float = 5.0) -> dict[str, Any]:
    global _LIVE_SIGNAL_CACHE
    if _LIVE_SIGNAL_CACHE is not None:
        return _LIVE_SIGNAL_CACHE

    temp_c = 22.0
    precip = 0.0
    wcode = 3
    w_ok = False
    try:
        w_url = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=25.033&longitude=121.5654"
            "&current=temperature_2m,precipitation,weather_code&timezone=Asia%2FTaipei"
        )
        req = urllib.request.Request(w_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            wd = json.loads(resp.read().decode("utf-8"))
        cur = wd.get("current") or {}
        if "temperature_2m" in cur:
            temp_c = float(cur["temperature_2m"])
            precip = float(cur.get("precipitation") or 0.0)
            wcode = int(cur.get("weather_code") or 0)
            w_ok = True
    except Exception:
        pass

    tw_ret, tw_price, tw_lbl = None, None, "無資料"
    us_ret, us_price, us_lbl = None, None, "無資料"
    try:
        tw_ret, tw_price, tw_lbl = _fetch_yahoo_daily_return("%5ETWII", timeout=timeout)
    except Exception:
        pass
    try:
        us_ret, us_price, us_lbl = _fetch_yahoo_daily_return("%5EGSPC", timeout=timeout)
    except Exception:
        pass

    rets = [r for r in (tw_ret, us_ret) if r is not None]
    avg_ret = weighted_stock_ret(tw_ret, us_ret)
    _LIVE_SIGNAL_CACHE = {
        "liveWeather": w_ok,
        "tempC": temp_c,
        "precip": precip,
        "wcode": wcode,
        "twRet": tw_ret,
        "usRet": us_ret,
        "twPrice": tw_price,
        "usPrice": us_price,
        "twLabel": tw_lbl,
        "usLabel": us_lbl,
        "avgRet": avg_ret,
        "liveStocks": bool(rets),
    }
    return _LIVE_SIGNAL_CACHE


def weighted_stock_ret(tw_ret: float | None, us_ret: float | None) -> float:
    """取波動較強市場佔 70%、另一方佔 30%，避免一漲一跌過度互相抵銷"""
    if tw_ret is not None and us_ret is not None:
        return (tw_ret * 0.70 + us_ret * 0.30) if abs(tw_ret) >= abs(us_ret) else (us_ret * 0.70 + tw_ret * 0.30)
    if tw_ret is not None:
        return tw_ret
    if us_ret is not None:
        return us_ret
    return 0.0


def calc_stock_mult(avg_ret: float) -> float:
    """三段式股市曲線（0~1% 靈敏 ×10、1~3% ×4、3~10% ×1.5，最高 ±28.5%）"""
    a = abs(avg_ret)
    if a <= 0.01:
        delta = a * 10.0
    elif a <= 0.03:
        delta = 0.10 + (a - 0.01) * 4.0
    else:
        delta = min(0.285, 0.18 + (a - 0.03) * 1.5)
    return round(1.0 + delta if avg_ret >= 0 else 1.0 - delta, 4)


def weather_theme_mults(temp_c: float, precip: float, wcode: int) -> tuple[str, dict[str, float]]:
    """台北真實天氣次輔：偏多頭題材小加持 (+4%~+8%)，主波動仍交給事件卡與股市"""
    if precip >= 3.0 or wcode >= 80:
        return f"⛈️ 台北豪雨 ({temp_c:.1f}°C)", {"gem": 1.08, "armor": 1.05, "potion": 1.04}
    if precip > 0.1 or (51 <= wcode <= 77):
        return f"🌧️ 台北降雨 ({temp_c:.1f}°C)", {"armor": 1.06, "scroll": 1.06}
    if temp_c >= 29.0:
        return f"☀️ 台北高溫 ({temp_c:.1f}°C)", {"potion": 1.07}
    if temp_c <= 16.0:
        return f"❄️ 台北低溫 ({temp_c:.1f}°C)", {"weapon": 1.06, "scroll": 1.05, "material": 1.05}
    return f"🌤️ 台北晴陰 ({temp_c:.1f}°C)", {}


def _apply_event_signals(
    ev: dict[str, Any],
    card_mults: dict[str, float],
    temp_c: float,
    precip: float,
    wcode: int,
    avg_ret: float,
    tw_lbl: str,
    us_lbl: str,
    tw_price: float | None = None,
    us_price: float | None = None,
) -> None:
    """依事件卡底率 × 即時台美股 × 台北天氣更新 dailyEvent 的倍率與顯示來源"""
    stock_mult = calc_stock_mult(avg_ret)
    w_label, w_mults = weather_theme_mults(temp_c, precip, wcode)
    resolved: dict[str, float] = {}
    for cat in EVENT_CATS:
        m_card = float(card_mults.get(cat, 1.0))
        m_weath = float(w_mults.get(cat, 1.0))
        final_m = max(0.39, min(1.59, m_card * stock_mult * m_weath))
        resolved[cat] = round(final_m, 3)

    stock_pct = (stock_mult - 1.0) * 100
    ev["cardMults"] = card_mults
    ev["stockMult"] = round(stock_mult, 3)
    ev["weatherLabel"] = w_label
    ev["weatherMults"] = w_mults
    ev["mults"] = resolved
    ev["source"] = f"台股 {tw_lbl} · 美股 {us_lbl} (大盤輔 {stock_pct:+.1f}%) ｜ {w_label}"
    if tw_price is not None:
        ev["twIndex"] = round(tw_price, 2)
    if us_price is not None:
        ev["usIndex"] = round(us_price, 2)


def refresh_daily_event_signals(state: dict[str, Any]) -> dict[str, Any] | None:
    """不因 tick 換卡週期限制，每次執行皆重抓即時台美股（含即時點數）與台北天氣"""
    ev = state.get("dailyEvent")
    if not isinstance(ev, dict) or not ev.get("id"):
        return None
    sig = fetch_real_world_signals(timeout=5.0)
    if not sig.get("liveStocks") and not sig.get("liveWeather"):
        return ev

    card_mults = ev.get("cardMults")
    if not isinstance(card_mults, dict):
        old_stock = float(ev.get("stockMult") or 1.0) or 1.0
        old_w = ev.get("weatherMults") or {}
        old_mults = ev.get("mults") or {}
        card_base = next((c.get("mults", {}) for c in DAILY_EVENT_POOL if c["id"] == ev["id"]), {})
        def_m = float(card_base.get("all", 1.0))
        recovered: dict[str, float] = {}
        for cat in EVENT_CATS:
            base_c = float(card_base.get(cat, def_m))
            if cat in old_mults and old_stock > 0:
                est = float(old_mults[cat]) / (old_stock * float(old_w.get(cat, 1.0)))
                recovered[cat] = round(max(0.55, min(1.15, est)), 4)
            else:
                recovered[cat] = round(max(0.55, min(1.15, base_c)), 4)
        card_mults = recovered

    if sig.get("liveStocks"):
        avg_ret = float(sig["avgRet"])
        tw_lbl, us_lbl = sig["twLabel"], sig["usLabel"]
        tw_price, us_price = sig.get("twPrice"), sig.get("usPrice")
    else:
        # 股市 API 暫時無法連線時保留既有股票數值，不覆蓋為無資料
        old_sm = float(ev.get("stockMult") or 1.0)
        avg_ret = 0.0
        if old_sm != 1.0:
            d = abs(old_sm - 1.0)
            avg_ret = (d / 10.0) if d <= 0.10 else ((0.01 + (d - 0.10) / 4.0) if d <= 0.18 else (0.03 + (d - 0.18) / 1.5))
            if old_sm < 1.0:
                avg_ret = -avg_ret
        src_old = str(ev.get("source") or "")
        m_tw = re.search(r"台股\s+([^·]+)", src_old)
        m_us = re.search(r"美股\s+([^(｜]+)", src_old)
        tw_lbl = m_tw.group(1).strip() if m_tw else "無資料"
        us_lbl = m_us.group(1).strip() if m_us else "無資料"
        tw_price, us_price = ev.get("twIndex"), ev.get("usIndex")

    _apply_event_signals(
        ev,
        card_mults,
        float(sig["tempC"]),
        float(sig["precip"]),
        int(sig["wcode"]),
        avg_ret,
        tw_lbl,
        us_lbl,
        tw_price=tw_price,
        us_price=us_price,
    )
    return ev


def roll_daily_event(state: dict[str, Any], rng: random.Random, tick_id: int, allow_live: bool = False) -> dict[str, Any]:
    """三層疊乘物價公式：20張突發事件卡(主 +15%~-45%) × 台美股(輔三段式 ±28.5%) × 台北天氣(次輔 +4%~+8%)"""
    recent: list[str] = state.setdefault("recentEventIds", [])
    cands = [c for c in DAILY_EVENT_POOL if c["id"] not in recent[-5:]] or DAILY_EVENT_POOL
    card = rng.choice(cands)
    recent.append(card["id"])
    if len(recent) > 12:
        state["recentEventIds"] = recent[-12:]

    jitter = rng.uniform(0.96, 1.04)
    base_map = card["mults"]
    default_card_m = float(base_map.get("all", 1.0))
    card_mults: dict[str, float] = {
        cat: round(max(0.55, min(1.15, float(base_map.get(cat, default_card_m)) * jitter)), 4)
        for cat in EVENT_CATS
    }

    tw_price: float | None = None
    us_price: float | None = None
    if allow_live:
        sig = fetch_real_world_signals(timeout=5.0)
        temp_c, precip, wcode = sig["tempC"], sig["precip"], sig["wcode"]
        avg_ret = sig["avgRet"]
        tw_lbl, us_lbl = sig["twLabel"], sig["usLabel"]
        tw_price, us_price = sig.get("twPrice"), sig.get("usPrice")
    else:
        # 大量歷史預演不洗外部 API，使用逼真亂數氣候＋股價分布
        r_w = rng.random()
        if r_w < 0.10:
            temp_c, precip, wcode = rng.uniform(20, 27), rng.uniform(3.5, 12.0), 95
        elif r_w < 0.25:
            temp_c, precip, wcode = rng.uniform(18, 25), rng.uniform(0.3, 2.5), 61
        elif r_w < 0.45:
            temp_c, precip, wcode = rng.uniform(29.2, 34.5), 0.0, 1
        elif r_w < 0.60:
            temp_c, precip, wcode = rng.uniform(11.0, 15.8), 0.0, 2
        else:
            temp_c, precip, wcode = rng.uniform(18.0, 27.5), 0.0, 3
        if rng.random() < 0.28:
            tw_ret, us_ret = 0.0, 0.0
            tw_lbl, us_lbl = "平盤", "平盤"
        else:
            tw_ret = max(-0.045, min(0.045, rng.gauss(0.0, 0.013)))
            us_ret = max(-0.045, min(0.045, rng.gauss(0.0, 0.013)))
            tw_lbl, us_lbl = f"{tw_ret * 100:+.2f}%", f"{us_ret * 100:+.2f}%"
        avg_ret = weighted_stock_ret(tw_ret, us_ret)

    ev: dict[str, Any] = {
        "id": card["id"],
        "title": card["title"],
        "desc": card["desc"],
        "sellUrgency": float(card.get("sellUrgency", 1.0)),
        "taxRate": float(card.get("taxRate", 0.10)),
        "scalperBuyMax": float(card.get("scalperBuyMax", 0.80)),
        "enchantBonus": int(card.get("enchantBonus", 0)),
        "forceHard": bool(card.get("forceHard", False)),
        "startTick": tick_id,
        "untilTick": tick_id + 23,
    }
    _apply_event_signals(
        ev,
        card_mults,
        temp_c,
        precip,
        wcode,
        avg_ret,
        tw_lbl,
        us_lbl,
        tw_price=tw_price,
        us_price=us_price,
    )
    state["dailyEvent"] = ev
    return ev


def _generate_merchant_loss_story_llm(
    m_npc: dict[str, Any],
    lost: int,
    old_g: int,
    bearish: bool,
    state: dict[str, Any],
    db: GameDatabase | None = None,
) -> str:
    """事件觸發時呼叫 Gemini 依當下市況與商人庫存生成不重複的鉅虧原因（無金鑰／失敗回傳空字串走預設）。"""
    key_cands = _resolve_gemini_api_keys()
    if not key_cands:
        return ""
    ev = state.get("dailyEvent") or {}
    ev_title = str(ev.get("title") or "平常市況")
    # 蒐集商人手邊最顯眼的 3 樣商品名稱增加真實感
    item_names: list[str] = []
    if db is not None:
        for lst in sorted(m_npc.get("shop") or [], key=lambda x: int(x.get("price", 0)), reverse=True):
            if "mcard" not in lst:
                nm = (db.items.get(int(lst.get("item", 0))) or {}).get("name")
                if nm and nm not in item_names:
                    item_names.append(nm)
            if len(item_names) >= 3:
                break
        if len(item_names) < 3:
            for bk in (m_npc.get("bag") or {}):
                bi, _, _, _ = bag_key_parse(bk)
                nm = (db.items.get(bi) or {}).get("name")
                if nm and nm not in item_names and db.market_base.get(bi, 0) >= 50_000:
                    item_names.append(nm)
                if len(item_names) >= 3:
                    break
    goods_txt = "、".join(item_names) if item_names else "高價武防捲軸與稀有裝備"
    recent_used = [str(s) for s in (state.get("recentLossStories") or [])[-6:]]
    avoid_txt = ("；避免重複這些句子：" + "／".join(recent_used)) if recent_used else ""
    prompt = (
        f"你是奇幻 RPG《天堂倖存者》的奇岩財經記者。奇岩商人「{m_npc['name']}」剛發生資產蒸發：\n"
        f"- 原本現金：{old_g:,} 金幣，損失：{lost:,} 金幣\n"
        f"- 今日全服市況：{ev_title}（{'偏空低迷' if bearish else '一般波動'}）\n"
        f"- 手邊主要商品：{goods_txt}\n"
        f"請想 1 個生動合理又帶點黑色幽默的鉅虧原因（限繁體中文 14～28 字，主詞不要寫角色名，不要引號或句尾標點，"
        f"須能直接放進「「{m_npc['name']}」____，資產蒸發 {lost:,} 金幣！」裡讀起來通順）{avoid_txt}。"
    )
    director_model = (os.environ.get("GEMINI_DIRECTOR_MODEL") or GEMINI_FREE_MODEL).strip()
    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.9,
                "maxOutputTokens": 128,
                "thinkingConfig": {"thinkingLevel": "low"},
            },
        },
        ensure_ascii=False,
    ).encode("utf-8")
    tried_models: list[tuple[str, str]] = []
    for cand_tier, cand_key in key_cands:
        if cand_tier == "free":
            for fm in [director_model] + [m for m in GEMINI_FREE_FALLBACK_MODELS if m != director_model]:
                tried_models.append((fm, cand_key))
        else:
            tried_models.append((director_model, cand_key))
    for cand_model, cand_key in tried_models[:4]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand_model}:generateContent"
        try:
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json", "x-goog-api-key": cand_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_txt = str(data["candidates"][0]["content"]["parts"][0]["text"] or "").strip()
            line = raw_txt.splitlines()[0].strip().strip("「」『』\"'。，！!、 ")
            npc_nm = str(m_npc.get("name") or "")
            if npc_nm and line.startswith(npc_nm):
                line = line[len(npc_nm):].lstrip("因被遭在 ")
            if 8 <= len(line) <= 48:
                return line
        except Exception:
            continue
    return ""


def apply_merchant_loss_event(
    npcs: list[dict[str, Any]],
    state: dict[str, Any],
    rng: random.Random,
    tick_id: int,
    ticker: list[str],
    db: GameDatabase | None = None,
) -> None:
    """奇岩商人每 3~5 天 (72~120 ticks) 遭遇鉅額虧損風險（不破產、保留至少 50 萬營運金）；有金鑰時由 LLM 動態撰寫理由"""
    next_loss = state.get("nextMerchantLossTick")
    if next_loss is None:
        state["nextMerchantLossTick"] = tick_id + rng.randint(72, 120)
        return
    if tick_id < next_loss:
        return

    cands = [n for n in npcs if n["tier"] == "scalper" and n.get("ageTicks", 0) >= 72 and n["gold"] >= 50_000_000]
    ev = state.get("dailyEvent") or {}
    avg_m = sum((ev.get("mults") or {}).values()) / max(1, len(ev.get("mults") or {})) if ev.get("mults") else 1.0
    bearish = avg_m < 0.90

    if cands:
        n_hit = 2 if (bearish and len(cands) >= 2 and rng.random() < 0.55) else 1
        # 資產越高的富商越容易成為目標
        weights = [max(1.0, float(n["gold"])) for n in cands]
        picked: list[dict[str, Any]] = []
        pool = list(zip(cands, weights))
        for _ in range(min(n_hit, len(pool))):
            chosen = rng.choices([x[0] for x in pool], weights=[x[1] for x in pool], k=1)[0]
            picked.append(chosen)
            pool = [x for x in pool if x[0]["id"] != chosen["id"]]

        stories = [
            "遠洋商船遇暴風沉沒，囤貨大筆賠付",
            "高價接盤遇到行情反轉慘遭套牢",
            "違規走私被奇岩商會重罰查扣保證金",
            "合夥投資古龍期貨槓桿爆倉認賠",
        ]
        for m_npc in picked:
            loss_pct = rng.uniform(0.14, 0.20) if bearish else rng.uniform(0.10, 0.16)
            old_g = m_npc["gold"]
            new_g = max(500_000, int(old_g * (1.0 - loss_pct)))
            lost = old_g - new_g
            if lost > 0:
                m_npc["gold"] = new_g
                state["merchantLossCount"] = state.get("merchantLossCount", 0) + 1
                story = _generate_merchant_loss_story_llm(m_npc, lost, old_g, bearish, state, db)
                if not story:
                    story = rng.choice(stories)
                hist = state.setdefault("recentLossStories", [])
                hist.append(story)
                if len(hist) > 8:
                    state["recentLossStories"] = hist[-8:]
                m_npc["lastEvent"] = f"{story}，痛失 {lost:,} 金幣…"
                ticker.append(f"💸【商會鉅虧】「{m_npc['name']}」{story}，資產蒸發 {lost:,} 金幣！")

    state["nextMerchantLossTick"] = tick_id + rng.randint(72, 120)


def npc_base_hp_mp(cls: str, lv: int, cs: dict[str, int]) -> tuple[int, int]:
    ct = {"royal": 0, "knight": 1, "elf": 2, "mage": 3, "darkelf": 4, "dk": 5, "ill": 6}[cls]
    hpb = [11, 17, 10, 7, 10, 13, 9][ct]
    maxhp = [2800, 3200, 2400, 2000, 2400, 2600, 2200][ct]
    maxmp = [1000, 800, 1600, 2400, 1200, 1200, 2200][ct]
    con = cs.get("con", 12)
    wis = cs.get("wis", 12)
    y = 2 if (wis < 9 or (9 < wis < 12)) else 3 if (wis == 9 or 12 <= wis <= 17) else 4 if (18 <= wis <= 23 or wis in (25, 26, 29, 30, 33, 34)) else 5
    z = 0 if wis <= 9 else 1 if wis <= 14 else 2 if wis <= 20 else 3 if wis <= 24 else 4 if wis <= 28 else 5 if wis <= 32 else 6
    mp_mult = [1.0, 2 / 3, 1.5, 2.0, 1.5, 2 / 3, 5 / 3][ct]
    hp_g = min(maxhp - 100, int((lv - 1) * (max(0, con - 15) + hpb + 0.6)))
    mp_g = min(maxmp - 40, int((lv - 1) * (((y + 1) / 2 + z) * mp_mult)))
    return max(0, hp_g), max(0, mp_g)


_CLS_ORD = {"royal": 0, "knight": 1, "elf": 2, "mage": 3, "darkelf": 4, "dk": 5, "ill": 6}
_ORIG_AC_TBL = [
    [(12, 14, 1), (15, 15, 2), (16, 16, 2), (17, 999, 3)],
    [(13, 13, 1), (14, 14, 1), (15, 999, 3)],
    [(15, 17, 1), (18, 18, 2)],
    [(8, 8, 1), (9, 9, 1), (10, 999, 2)],
    [(17, 999, 1)],
    [(12, 12, 1), (13, 13, 1), (14, 999, 2)],
    [(11, 11, 1), (12, 12, 1), (13, 999, 2)],
]
_ORIG_MR_TBL = [
    [(12, 12, 1), (13, 13, 1), (14, 999, 2)],
    [(10, 10, 1), (11, 11, 1), (12, 999, 2)],
    [(13, 15, 1), (16, 999, 2)],
    [(15, 999, 1)],
    [(11, 13, 1), (14, 14, 2), (15, 15, 3), (16, 999, 4)],
    [(14, 999, 2)],
    [(15, 17, 2), (18, 18, 4)],
]


def _stat_mr(w: int) -> int:
    if w <= 14: return 0
    if w <= 16: return 3
    if w == 17: return 6
    if w == 18: return 10
    if w == 19: return 15
    if w == 20: return 21
    if w == 21: return 28
    if w == 22: return 37
    if w == 23: return 47
    if w <= 29: return 50
    if w <= 34: return 52
    if w <= 39: return 55
    if w <= 43: return 59
    if w <= 46: return 62
    if w <= 49: return 64
    return 65


_BASE_MR_CLS = {"royal": 5, "knight": 0, "elf": 15, "mage": 25, "darkelf": 15, "dk": 5, "ill": 20}  # 【特別版限定】各職業基底 MR
def calc_npc_def_stats(npc: dict[str, Any], db: GameDatabase) -> dict[str, int]:
    """依 game.js recalcActor + stats.js 精確計算 NPC 面板防禦 (ac)、魔防 (mr)、物理減傷 (dr)"""
    cls = str(npc.get("cls") or "elf")
    ci = _CLS_ORD.get(cls, 2)
    lv = max(1, int(npc.get("lv") or 1))
    cs = npc.get("stats") or {}
    base_dex = int(cs.get("dex") or 12)
    base_wis = int(cs.get("wis") or 12)
    dex = base_dex
    wis = base_wis
    ac = 10
    mr = _BASE_MR_CLS.get(cls, 0)
    dr = 0

    tal = npc.get("tal") or {}
    tal_n = tal.get("n") if isinstance(tal.get("n"), dict) else {}
    dex += int(tal_n.get("t2") or 0) + (2 if int(tal_n.get("t7") or 0) > 0 else 0) + (3 if int(tal_n.get("t8") or 0) > 0 else 0)
    wis += int(tal_n.get("t5") or 0) + (2 if int(tal_n.get("t7") or 0) > 0 else 0) + (3 if int(tal_n.get("t8") or 0) > 0 else 0)

    eq = npc.get("eq") or {}
    eq_items = eq.values() if isinstance(eq, dict) else (eq if isinstance(eq, list) else [])
    for item in eq_items:
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        it = db.items.get(int(item["id"])) or {}
        ench = int(item.get("ench") or 0)
        if it.get("kind") == "armor":
            ac += int(it.get("ac") or 0) - ench
            mr += int(it.get("mdef") or 0) + max(0, ench) * _MDEF_ENCH_PER.get(int(item["id"]), 0)
            dr += int(it.get("dr") or 0)
        add = it.get("add") or {}
        if isinstance(add, dict):
            ac += int(add.get("ac") or 0)
            mr += int(add.get("mr") or 0)
            dr += int(add.get("dr") or 0)
            dex += int(add.get("dex") or 0)
            wis += int(add.get("wis") or 0)
        wx_o = item.get("wx")
        if isinstance(wx_o, dict) and not wx_o.get("q"):
            for wk, wv in (wx_o.get("a") or []):
                val = int(wv or 0)
                if wk == "ac": ac -= val
                elif wk == "mr": mr += val
                elif wk == "dr": dr += val
                elif wk == "dex": dex += val
                elif wk == "wis": wis += val

    d_obj = npc.get("dolls") or {}
    sel_id = str(d_obj.get("sel") or "") if isinstance(d_obj, dict) else ""
    if sel_id and sel_id in db.dolls:
        dadd = {26: {"dex": 5}, 151: {"ac": -5}, 168: {"ac": -7}, 68: {"dr": 3}}
        for pw in (db.dolls[sel_id].get("pw") or []):
            if not isinstance(pw, (list, tuple)) or len(pw) < 2:
                continue
            c, v = pw[0], int(pw[1] or 0)
            if c == "Doll_Ac": ac += v
            elif c == "Doll_Mr": mr += v
            elif c == "Doll_DmgDown": dr += v
            elif c == "Doll_Stat_Dex": dex += v
            elif c == "Doll_Stat_Wis": wis += v
            elif c == "Doll_Add_Skill" and v in dadd:
                for ak, av in dadd[v].items():
                    if ak == "ac": ac += av
                    elif ak == "dr": dr += av
                    elif ak == "dex": dex += av

    for lo, hi, v in _ORIG_AC_TBL[ci]:
        if lo <= int(cs.get("dex") or 12) <= hi:
            ac -= v
            break
    for lo, hi, v in _ORIG_MR_TBL[ci]:
        if lo <= int(cs.get("wis") or 12) <= hi:
            mr += v
            break

    ac_n = 8 if dex <= 9 else 7 if dex <= 12 else 6 if dex <= 15 else 5 if dex <= 17 else 4
    ac -= lv // ac_n
    mr += _stat_mr(wis)

    cb_n = int((npc.get("cardCodex") or {}).get("bonus") or 0)
    if cb_n > 0:
        ac -= cb_n
        mr += cb_n
        dr += cb_n
    else:
        card_info = npc.get("card") or {}
        c_tier = card_info.get("tier") if isinstance(card_info, dict) else None
        if c_tier in ("red", "purple", "gold"):
            ac += {"red": -8, "purple": -10, "gold": -15}[c_tier]

    coll_b = npc_coll_bonuses(npc, db)
    ac -= int(coll_b.get("ac") or 0)
    mr += int(coll_b.get("mr") or 0)
    dr += int(coll_b.get("dr") or 0)

    return {"ac": int(ac), "mr": int(mr), "dr": int(dr)}


def pick_unused_name(
    used: set[str], rng: random.Random, tier: str = "regular", cls: str = "knight", sex: int = 0
) -> str:
    """依階層（商人／肝帝／一般）、職業與性別（0=男, 1=女）挑選未重複的角色 ID"""
    sx = 1 if sex else 0
    if tier == "scalper":
        cands = [n for n in (SCALPER_NAMES_BY_SEX.get(sx, []) + SCALPER_NAMES_NEUTRAL) if n not in used]
        if not cands:
            cands = [n for n in MEME_NAMES_BY_SEX.get(sx, []) if n not in used]
    elif tier == "whale":
        cands = [n for n in WHALE_NAMES_BY_CLS_SEX.get((cls, sx), []) if n not in used]
        if not cands:
            cands = [n for (_c, s_k), lst in WHALE_NAMES_BY_CLS_SEX.items() if s_k == sx for n in lst if n not in used]
        if not cands:
            cands = [n for n in CLS_SEX_NAMES.get((cls, sx), []) if n not in used]
    else:
        cls_avail = [n for n in CLS_SEX_NAMES.get((cls, sx), []) if n not in used]
        meme_avail = [n for n in MEME_NAMES_BY_SEX.get(sx, []) if n not in used]
        if cls_avail and meme_avail:
            cands = cls_avail if rng.random() < 0.45 else meme_avail
        else:
            cands = cls_avail or meme_avail
        if not cands:
            cands = [n for n in MEME_NAMES_BY_SEX.get(sx, []) + CLS_SEX_NAMES.get((cls, sx), []) if n not in used]
    if not cands:
        cands = [n for n in NPC_NAME_POOL if n not in used]
    if cands:
        nm = rng.choice(cands)
        used.add(nm)
        return nm
    base_pool = (
        WHALE_NAMES_BY_CLS_SEX.get((cls, sx))
        or CLS_SEX_NAMES.get((cls, sx))
        or MEME_NAMES_BY_SEX.get(sx)
        or NPC_NAME_POOL
    )
    for i in range(1, 999):
        cand = f"{rng.choice(base_pool)}{i}"
        if cand not in used:
            used.add(cand)
            return cand
    return f"冒險者{rng.randint(1000,9999)}"


def create_new_npc(
    idx: int | str,
    cls: str,
    tier: str,
    used_names: set[str],
    db: GameDatabase,
    rng: random.Random,
    whale_retire: bool = False,
    fixed_name: str | None = None,
    fixed_sex: int | None = None,
) -> dict[str, Any]:
    sex = fixed_sex if fixed_sex in (0, 1) else rng.randint(0, 1)
    if fixed_name:
        name = str(fixed_name)
        used_names.add(name)
    else:
        name = pick_unused_name(used_names, rng, tier, cls=cls, sex=sex)
    base_st = dict(CLASS_BASE_STATS[cls])
    for k in base_st:
        base_st[k] = max(7, min(20, base_st[k] + rng.choice([-1, 0, 0, 1])))
    start_w = db.startw.get(cls, 172)
    eq = {"weapon": {"id": start_w, "ench": 0, "n": 1}}
    gold = 0
    npc_id = idx if isinstance(idx, str) and idx.startswith("npc_") else f"npc_{int(idx):02d}"

    npc_obj: dict[str, Any] = {
        "id": npc_id,
        "name": name,
        "cls": cls,
        "sex": sex,
        "tier": tier,
        "lv": 1,
        "exp": 0,
        "gold": gold,
        "lawful": 0,
        "kills": 0,
        "runs": 0,
        "ageTicks": 0,
        "maxLvTicks": 0,
        "stats": base_st,
        "eq": eq,
        "bag": {},  # { "itemId_ench": count }
        "shop": [],  # list of listing dicts
        "card": init_npc_card(tier, 1, rng),
        "mcards": {"own": {}, "sock": {}},
        "tal": {
            "n": {},
            "fk": [],
            "route": ["G", "S", "C", "A", "T"] if tier == "scalper" else (["C", "A", "S", "G", "T"] if tier == "whale" else ["C", "S", "A", "G", "T"]),
        },
        "upg": {k: 0 for k in ("hp", "mp", "atk", "spd", "int", "mag", "mv")},
        "dolls": {"own": [], "tok": 0, "sel": ""},
        "dq": {"day": -1, "list": [], "bGot": False},
        "combatLog": [],
        "lastEvent": f"剛加入奇岩冒險的小{CLS_ZH[cls]}",
        "state": "village",
    }
    if tier in WHALE_RETIRE_QUOTAS and whale_retire:
        npc_obj["whaleRetire"] = True
    return npc_obj


def ensure_whale_retire_elites(
    npcs: list[dict[str, Any]], quotas: dict[str, int] | None = None
) -> None:
    """確保指定職業層（商人 2、一般 4、新手 3）套用肝帝退坑機制（不吃年齡與35~45等退坑）"""
    q = quotas if quotas is not None else WHALE_RETIRE_QUOTAS
    for n in npcs:
        if n.get("tier") not in q and n.get("whaleRetire"):
            n.pop("whaleRetire", None)
    for tier_key, target in q.items():
        members = [n for n in npcs if n.get("tier") == tier_key]
        marked = [n for n in members if n.get("whaleRetire")]
        if len(marked) > target:
            for extra in marked[target:]:
                extra.pop("whaleRetire", None)
        elif len(marked) < target:
            need = target - len(marked)
            cands = [n for n in members if not n.get("whaleRetire")]
            cands.sort(key=lambda n: (-int(n.get("gold", 0)), -int(n.get("lv", 0)), str(n.get("id", ""))))
            for n in cands[:need]:
                n["whaleRetire"] = True


def init_npc_card(tier: str, lv: int, rng: random.Random) -> dict[str, str]:
    """初始化或為舊存檔補齊變身圖鑑卡"""
    if lv <= 6:
        ct = "green" if (tier == "whale" and rng.random() < 0.35) else "white"
    elif lv <= 18:
        ct = rng.choice(["green", "blue"]) if tier == "whale" else ("green" if rng.random() < 0.55 else "white")
    elif lv <= 32:
        if tier == "whale":
            ct = rng.choice(["blue", "red", "purple"])
        elif tier == "regular":
            ct = rng.choice(["green", "blue", "blue", "red"])
        else:
            ct = rng.choice(["white", "green", "blue"])
    else:
        if tier == "whale":
            ct = rng.choice(["red", "purple", "gold"])
        elif tier == "regular":
            ct = rng.choice(["blue", "red", "red", "purple"])
        else:
            ct = rng.choice(["green", "blue", "red"])
    return {"tier": ct, "zh": CARD_TIERS[ct]["zh"], "name": rng.choice(CARD_TIERS[ct]["names"])}


def maybe_upgrade_npc_card(npc: dict[str, Any], rng: random.Random, boost: float = 1.0) -> dict[str, str]:
    """隨冒險場數、打王與開箱慢慢進階變身圖鑑卡（白→綠→藍→紅→紫→金）"""
    card = npc.get("card")
    if not isinstance(card, dict) or card.get("tier") not in CARD_TIERS:
        card = init_npc_card(npc["tier"], npc["lv"], rng)
        npc["card"] = card
    cur = card["tier"]
    idx = CARD_ORDER.index(cur)
    if idx >= len(CARD_ORDER) - 1:
        return card
    tier = npc["tier"]
    lv = npc["lv"]
    # 每個等級區間的卡階突破門檻與單次機率
    tier_bonus = 1.8 if tier == "whale" else 1.15 if tier == "regular" else 0.9 if tier == "scalper" else 0.72
    min_lv = [1, 8, 16, 25, 36][idx]
    if lv < min_lv and boost <= 1.2:
        return card
    base_p = [0.055, 0.032, 0.016, 0.0085, 0.004][idx]
    p = min(0.40, base_p * tier_bonus * boost)
    if rng.random() < p:
        nxt = CARD_ORDER[idx + 1]
        npc["card"] = {"tier": nxt, "zh": CARD_TIERS[nxt]["zh"], "name": rng.choice(CARD_TIERS[nxt]["names"])}
    return npc["card"]


def _mcard_unsock_gold(star: int, db: GameDatabase) -> int:
    g, coin = db.mcard_unsock.get(star, (100_000, 5))
    coin_price = db.shop_anchor.get(49100, 1_000_000)
    return g + coin * coin_price


def _mcard_score(cls: str, el: str, star: int, lv: int) -> float:
    base = float(star) * 100.0
    if el == "fire":
        w = 34.0 if cls in ("mage", "ill", "darkelf") else 30.0
    elif el == "wind":
        w = 24.0 if cls in ("elf", "darkelf") else 20.0
    elif el == "earth":
        w = 24.0 if cls in ("knight", "dk", "royal") else 17.0
    elif el == "water":
        w = 21.0 if cls in ("mage", "ill", "elf") else 16.0
    else:  # none: exp%
        w = 22.0 if lv < 42 else 11.0
    return base + w


def npc_mcard_bonuses(npc: dict[str, Any], db: GameDatabase) -> dict[str, float]:
    out = {"dmgpct": 0.0, "shield": 0.0, "hit": 0.0, "hp": 0.0, "exppct": 0.0}
    mc = npc.get("mcards")
    if not isinstance(mc, dict):
        return out
    sock = mc.get("sock") or {}
    eq = npc.get("eq") or {}
    for slot, cards in sock.items():
        if slot not in eq or slot not in db.msock_slots or not isinstance(cards, list):
            continue
        lim = db.msock_slots[slot]
        for c in cards[:lim]:
            if not isinstance(c, dict):
                continue
            mid = int(c.get("m", 0))
            star = max(1, min(3, int(c.get("s", 1))))
            info = db.mcard_by_id.get(mid)
            if not info:
                continue
            fx = db.mcard_fx.get(info["el"])
            if not fx:
                continue
            stat_k, vals = fx
            out[stat_k] = out.get(stat_k, 0.0) + float(vals[star - 1])
    return out


def npc_mcard_summary(npc: dict[str, Any]) -> dict[str, int]:
    mc = npc.get("mcards") or {}
    own = mc.get("own") or {}
    sock = mc.get("sock") or {}
    eq = npc.get("eq") or {}
    types: set[str] = set()
    c1 = c2 = c3 = 0
    for mid_s, arr in own.items():
        if not isinstance(arr, list) or len(arr) < 3:
            continue
        n1, n2, n3 = int(arr[0]), int(arr[1]), int(arr[2])
        if n1 + n2 + n3 > 0:
            types.add(str(mid_s))
            c1 += n1
            c2 += n2
            c3 += n3
    for slot, cards in sock.items():
        if slot not in eq or not isinstance(cards, list):
            continue
        for c in cards:
            if not isinstance(c, dict):
                continue
            types.add(str(c.get("m", 0)))
            s = int(c.get("s", 1))
            if s == 3:
                c3 += 1
            elif s == 2:
                c2 += 1
            else:
                c1 += 1
    return {"t": len(types), "n": c1, "s": c2, "g": c3}


def roll_npc_mcard_drops(
    npc: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    pool: list[int] | None,
    kills_kept: int,
    boss_id: int | None = None,
    rec_lv: int = 10,
    boss_only: bool = False,
) -> list[tuple[int, str]]:
    if not db.mcards_cat:
        return []
    mc = npc.setdefault("mcards", {"own": {}, "sock": {}})
    own: dict[str, list[int]] = mc.setdefault("own", {})
    gained: list[tuple[int, str]] = []

    if pool and kills_kept > 0:
        pool_mc = [db.mcard_by_id[m_id] for m_id in pool if m_id in db.mcard_by_id]
        if pool_mc:
            rolls = max(1, min(14, int(round(kills_kept / 55.0))))
            for _ in range(rolls):
                if rng.random() < db.mcard_drop_mob:
                    c = rng.choice(pool_mc)
                    mk = str(c["id"])
                    arr = own.setdefault(mk, [0, 0, 0])
                    arr[0] = int(arr[0]) + 1
                    gained.append((c["id"], c["n"]))

    if boss_only or boss_id:
        if rng.random() < db.mcard_drop_boss:
            c = db.mcard_by_id.get(boss_id) if boss_id else None
            if c is None:
                near = [x for x in db.mcards_cat if abs(x["lv"] - rec_lv) <= 14] or db.mcards_cat
                c = rng.choice(near)
            mk = str(c["id"])
            arr = own.setdefault(mk, [0, 0, 0])
            arr[0] = int(arr[0]) + 1
            gained.append((c["id"], c["n"]))

    return gained


def process_npc_mcards(
    npc: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    allow_ticker: bool = True,
) -> None:
    if not db.mcards_cat:
        return
    mc = npc.setdefault("mcards", {"own": {}, "sock": {}})
    own: dict[str, list[int]] = mc.setdefault("own", {})
    sock: dict[str, list[dict[str, int]]] = mc.setdefault("sock", {})
    eq = npc.get("eq") or {}
    cls = npc["cls"]
    lv = npc["lv"]
    tier = npc["tier"]

    # 清理已不在身上的部位插槽
    for sl in list(sock.keys()):
        if sl not in eq or sl not in db.msock_slots or not sock[sl]:
            sock.pop(sl, None)

    # 1) 合成升星（2 普→1 銀 55%；2 銀→1 金 30%，失敗材料破裂）
    max_fuses = 6 if tier == "whale" else 4 if tier == "regular" else 3 if tier == "scalper" else 2
    fuse_count = 0
    cand_mids = list(own.keys())
    rng.shuffle(cand_mids)
    r12 = db.mcard_fuse_rate.get(1, 0.55)
    r23 = db.mcard_fuse_rate.get(2, 0.30)

    for mk in cand_mids:
        if fuse_count >= max_fuses:
            break
        arr = own.get(mk)
        if not isinstance(arr, list) or len(arr) < 3:
            continue
        # 2★ -> 3★
        while arr[1] >= 2 and fuse_count < max_fuses:
            if tier == "casual" and rng.random() > 0.55:
                break
            arr[1] -= 2
            fuse_count += 1
            if rng.random() < r23:
                arr[2] += 1
                info = db.mcard_by_id.get(int(mk))
                if info:
                    new_events.append(f"合成出 3★ 怪物金卡【{info['n']}】！")
                    if allow_ticker and rng.random() < 0.45:
                        ticker.append(f"🃏【怪物金卡】「{npc['name']}」合成出 3★ 金卡【{info['n']}】！")
        # 1★ -> 2★
        while arr[0] >= 2 and fuse_count < max_fuses:
            if tier == "casual" and rng.random() > 0.65:
                break
            arr[0] -= 2
            fuse_count += 1
            if rng.random() < r12:
                arr[1] += 1

    # 2) 建立背包可用卡片清單 [(score, star, mid)]
    avail: list[tuple[float, int, int]] = []
    for mk, arr in own.items():
        if not isinstance(arr, list) or len(arr) < 3:
            continue
        mid = int(mk)
        info = db.mcard_by_id.get(mid)
        if not info:
            continue
        for star in (3, 2, 1):
            cnt = int(arr[star - 1])
            sc = _mcard_score(cls, info["el"], star, lv)
            for _ in range(cnt):
                avail.append((sc, star, mid))
    avail.sort(key=lambda x: (x[0], x[1]), reverse=True)

    # 3) 優先填滿身上裝備空插槽（插卡免費）
    for slot, lim in db.msock_slots.items():
        if slot not in eq:
            continue
        cur_sk = sock.setdefault(slot, [])
        while len(cur_sk) < lim and avail:
            _, star, mid = avail.pop(0)
            arr = own.get(str(mid))
            if arr and arr[star - 1] > 0:
                arr[star - 1] -= 1
                cur_sk.append({"m": mid, "s": star})

    # 4) 有更強高星卡時，若資金充裕支付拔卡費把舊卡拔回圖鑑再換上新卡（所有階層皆可升級替換）
    if avail:
        swaps = 0
        max_swaps = 4 if tier == "whale" else 2 if tier in ("regular", "scalper") else 1
        while swaps < max_swaps and avail:
            best_sc, best_s, best_mid = avail[0]
            worst_pos: tuple[float, str, int, int, int] | None = None
            for slot, lim in db.msock_slots.items():
                if slot not in eq:
                    continue
                for idx_c, card in enumerate(sock.get(slot, [])[:lim]):
                    c_mid = int(card.get("m", 0))
                    c_star = int(card.get("s", 1))
                    c_info = db.mcard_by_id.get(c_mid)
                    c_sc = _mcard_score(cls, c_info["el"] if c_info else "none", c_star, lv)
                    if best_s > c_star and best_sc >= c_sc + 60.0:
                        if worst_pos is None or c_sc < worst_pos[0]:
                            worst_pos = (c_sc, slot, idx_c, c_mid, c_star)
            if worst_pos is None:
                break
            _, slot, idx_c, old_mid, old_star = worst_pos
            g_fee, c_fee = db.mcard_unsock.get(old_star, (100_000, 5))
            tot_est = g_fee + c_fee * db.shop_anchor.get(49100, 1_000_000)
            if npc["gold"] < tot_est or not spend_gold_and_coins(npc, g_fee, c_fee, db):
                break
            avail.pop(0)
            arr_new = own.get(str(best_mid))
            if not arr_new or arr_new[best_s - 1] <= 0:
                break
            arr_new[best_s - 1] -= 1
            arr_old = own.setdefault(str(old_mid), [0, 0, 0])
            arr_old[old_star - 1] += 1
            sock[slot][idx_c] = {"m": best_mid, "s": best_s}
            swaps += 1

    # 清理數量皆為 0 的圖鑑空項，縮減存檔大小
    for mk in list(own.keys()):
        if sum(own[mk]) <= 0:
            del own[mk]
    for sl in list(sock.keys()):
        if not sock[sl]:
            del sock[sl]


def mcard_expected_price(
    db: GameDatabase, mid: int, star: int, state: dict[str, Any] | None = None
) -> int:
    """估算怪物卡片市價基準（依怪物等級、屬性熱門度與星級合成成本，含流拍阻尼）"""
    info = db.mcard_by_id.get(mid) or {}
    mob_lv = int(info.get("lv", 10))
    el = str(info.get("el", "earth"))
    el_mult = 1.25 if el in ("fire", "none") else 1.10 if el == "wind" else 1.0
    base1 = int((12_000 + mob_lv * 650) * el_mult)
    star_mult = 1.0 if star <= 1 else 4.2 if star == 2 else 28.0
    all_mult = float((((state or {}).get("dailyEvent") or {}).get("mults") or {}).get("all", 1.0))
    press = min(10, int(((state or {}).get("unsoldPress") or {}).get(f"mc_{mid}_{star}", 0)))
    p_mul = max(0.75, 1.0 - press * 0.025)
    return max(500, int(round(base1 * star_mult * all_mult * p_mul / 5.0) * 5))


def _listing_display(db: GameDatabase, lst: dict[str, Any]) -> tuple[str, str]:
    if "mcard" in lst:
        mid = int(lst["mcard"])
        star = int(lst.get("star", 1))
        star_zh = {1: "普卡", 2: "銀卡", 3: "金卡"}.get(star, f"{star}★")
        mc_n = (db.mcard_by_id.get(mid) or {}).get("n", f"#{mid}")
        return f"{star}★{star_zh}·{mc_n}", mc_n
    iid = int(lst["item"])
    ench = int(lst.get("ench", 0))
    nm = db.items.get(iid, {}).get("name", f"#{iid}")
    return (f"+{ench} {nm}" if ench > 0 else nm), nm


def _npc_mcard_wants_upgrade(npc: dict[str, Any], db: GameDatabase, mid: int, star: int) -> bool:
    """判斷 NPC 買下這張怪物卡是否能直接填補空插槽或升級現有插槽"""
    info = db.mcard_by_id.get(mid)
    if not info:
        return False
    eq = npc.get("eq") or {}
    sock = (npc.get("mcards") or {}).get("sock") or {}
    cls = npc["cls"]
    lv = npc["lv"]
    cand_sc = _mcard_score(cls, info["el"], star, lv)

    for slot, lim in db.msock_slots.items():
        if slot not in eq:
            continue
        cur_sk = sock.get(slot) or []
        if len(cur_sk) < lim:
            return True
        for card in cur_sk[:lim]:
            c_star = int(card.get("s", 1))
            c_mid = int(card.get("m", 0))
            c_info = db.mcard_by_id.get(c_mid)
            c_sc = _mcard_score(cls, c_info["el"] if c_info else "none", c_star, lv)
            if star > c_star and cand_sc >= c_sc + 60.0:
                return True
    return False


def ensure_npc_mcards(npc: dict[str, Any], db: GameDatabase, rng: random.Random) -> dict[str, Any]:
    """初始化或為既有高階存檔 NPC 補齊合理的 V082 怪物卡片收集與插卡進度"""
    mc = npc.get("mcards")
    if isinstance(mc, dict) and isinstance(mc.get("own"), dict) and isinstance(mc.get("sock"), dict):
        return mc
    mc = {"own": {}, "sock": {}}
    npc["mcards"] = mc
    if not db.mcards_cat:
        return mc
    lv = int(npc.get("lv", 1))
    tier = npc.get("tier", "regular")
    runs = int(npc.get("runs", 0))
    if lv <= 1 and runs <= 0:
        return mc

    t_mult = 1.55 if tier == "whale" else 1.0 if tier == "regular" else 0.90 if tier == "scalper" else 0.65
    approx_drops = min(90, max(2, int((lv * 0.95 + min(120, runs) * 0.14) * t_mult)))
    elig = [c for c in db.mcards_cat if c["lv"] <= max(12, lv + 8)] or db.mcards_cat
    own = mc["own"]
    for _ in range(approx_drops):
        c = rng.choice(elig)
        mk = str(c["id"])
        arr = own.setdefault(mk, [0, 0, 0])
        arr[0] += 1
    process_npc_mcards(npc, db, rng, [], [], allow_ticker=False)
    return mc


def ensure_npc_coll(npc: dict[str, Any], db: GameDatabase, rng: random.Random) -> list[int]:
    """記錄 NPC 曾經擁有過的武器/防具 ID 作為道具圖鑑（賣掉不消失）。"""
    raw = npc.get("collSeen")
    had_coll = isinstance(raw, list)
    seen: set[int] = set()
    if had_coll:
        for x in raw:
            try:
                ix = int(x)
            except Exception:
                continue
            if (db.items.get(ix) or {}).get("kind") in ("weapon", "armor"):
                seen.add(ix)

    # 舊存檔首次啟用道具圖鑑時，依等級與階層補齊已累積過的低階裝備收藏
    if not had_coll:
        lv = int(npc.get("lv", 1))
        runs = int(npc.get("runs", 0))
        tier = npc.get("tier", "regular")
        if lv > 1 or runs > 0:
            price_cap = (350_000 if tier == "whale" else 180_000 if tier in ("regular", "scalper") else 90_000) * min(3.0, 0.4 + lv / 25.0)
            collect_p = 0.72 if tier == "whale" else 0.55 if tier == "regular" else 0.48 if tier == "scalper" else 0.35
            for iid, it in db.items.items():
                if it.get("kind") not in ("weapon", "armor") or it.get("lg"):
                    continue
                if db.market_base.get(iid, 0) <= price_cap and rng.random() < collect_p:
                    seen.add(int(iid))

    for obj in (npc.get("eq") or {}).values():
        if isinstance(obj, dict) and obj.get("id") is not None:
            ix = int(obj["id"])
            if (db.items.get(ix) or {}).get("kind") in ("weapon", "armor"):
                seen.add(ix)
    for k in (npc.get("bag") or {}):
        ix = bag_key_parse(k)[0]
        if (db.items.get(ix) or {}).get("kind") in ("weapon", "armor"):
            seen.add(ix)
    for lst in (npc.get("shop") or []):
        if "item" in lst:
            ix = int(lst["item"])
            if (db.items.get(ix) or {}).get("kind") in ("weapon", "armor"):
                seen.add(ix)

    out = sorted(seen)
    npc["collSeen"] = out
    return out


def npc_coll_bonuses(npc: dict[str, Any], db: GameDatabase) -> dict[str, int]:
    seen_raw = npc.get("collSeen")
    if not isinstance(seen_raw, list) or not seen_raw or not db.coll_groups:
        return {}
    seen = {int(x) for x in seen_raw if isinstance(x, (int, float)) or str(x).isdigit()}
    bonus: dict[str, int] = {}
    for g in db.coll_groups:
        if g["grant"] and g["ids"].issubset(seen):
            st_k = g["stat"]
            bonus[st_k] = bonus.get(st_k, 0) + int(g["val"])
    return bonus


def npc_coll_summary(npc: dict[str, Any], db: GameDatabase) -> dict[str, Any]:
    seen_raw = npc.get("collSeen") or []
    seen = {int(x) for x in seen_raw if isinstance(x, (int, float)) or str(x).isdigit()}
    done = sum(1 for g in db.coll_groups if g["grant"] and g["ids"].issubset(seen))
    total = len(db.coll_groups)
    return {"d": done, "t": total, "s": len(seen), "b": npc_coll_bonuses(npc, db)}


def ensure_npc_card_codex(npc: dict[str, Any]) -> dict[str, Any]:
    """同步 NPC 變身圖鑑卡階與全卡蒐集進度，換算進入實戰的 cardCodex 加成。"""
    card = npc.get("card") or {}
    c_tier = card.get("tier") if card.get("tier") in CARD_TIERS else "white"
    rank = int(CARD_TIERS[c_tier]["rank"])
    lv = int(npc.get("lv", 1))
    tier = npc.get("tier", "regular")
    # 依持有最高卡階與冒險資歷換算平衡後的全能力圖鑑加成（1~16）
    tier_base = (1, 2, 4, 7, 10, 14)[rank]
    exp_part = 2 if (lv >= 38 and tier in ("whale", "regular")) else 1 if lv >= 20 else 0
    bonus = min(16, tier_base + exp_part)
    own_est = min(24, max(rank + 1, rank * 3 + (1 if tier == "whale" else 0) + min(4, lv // 12)))
    sets_done = [t for t in CARD_ORDER[:rank]]
    codex = {"own": own_est, "sets": sets_done, "bonus": bonus}
    npc["cardCodex"] = codex
    return codex


def make_npc_roster(db: GameDatabase, rng: random.Random) -> list[dict[str, Any]]:
    # 7 職業各 10 位，總計 70 位；重課肝帝 (7 位) 保障每職業固定 1 位，其餘 63 席由一般/新手/商人均勻打散
    other_tiers: list[str] = []
    for t, c in TIER_COUNTS.items():
        if t != "whale":
            other_tiers.extend([t] * c)
    rng.shuffle(other_tiers)

    used_names: set[str] = set()
    npcs: list[dict[str, Any]] = []
    idx = 1
    elite_left = dict(WHALE_RETIRE_QUOTAS)
    for ci, cls in enumerate(CLASSES):
        cls_tiers = ["whale", *other_tiers[ci * 9 : (ci + 1) * 9]]
        rng.shuffle(cls_tiers)
        for tier in cls_tiers:
            wr = False
            if elite_left.get(tier, 0) > 0:
                wr = True
                elite_left[tier] -= 1
            npcs.append(create_new_npc(idx, cls, tier, used_names, db, rng, whale_retire=wr))
            idx += 1
    return npcs


def generate_offline_bark(npc: dict[str, Any], db: GameDatabase, rng: random.Random) -> tuple[str, str | None]:
    """
    產生離線範本台詞：
    - 若個人商店有擺攤商品，優先依據最值錢或最新的販售物品產生叫賣台詞 (shout / talk)。
    - 若無擺攤商品，依據近期事件（升級、爆裝、打王、刷寶）產生一般日常台詞。
    """
    cls_zh = CLS_ZH[npc["cls"]]
    tier = npc["tier"]
    shop = npc.get("shop") or []

    if shop and rng.random() < 0.78:
        # 優先挑單價最高或剛上架的前幾名來叫賣
        featured = max(shop, key=lambda x: x["price"])
        disp, _ = _listing_display(db, featured)
        pr = f"{featured['price']:,}"

        if tier == "scalper":
            templates = [
                f"奇岩大盤商！現貨【{disp}】只要 {pr} 金幣，手慢就沒囉～",
                f"精選好貨上架！【{disp}】特價 {pr} 金幣，點我逛逛商店！",
                f"大量收購各類武防捲與藍裝，店裡【{disp}】只賣 {pr}！",
            ]
        elif tier == "casual":
            templates = [
                f"剛打到【{disp}】急換水錢，低於市價 {pr} 金幣求好心人帶走！",
                f"新手便宜賣～【{disp}】{pr} 金幣就賣，幫幫忙買一下吧！",
                f"背包快滿了，【{disp}】隨便賣 {pr} 金幣，歡迎參觀！",
            ]
        elif tier == "whale":
            templates = [
                f"換下來的【{disp}】便宜釋出 {pr} 金幣，要衝等組隊也可以點我！",
                f"清倉大拍賣，【{disp}】只要 {pr} 金幣，拿去幫分身配裝剛好。",
                f"打王順手出的【{disp}】掛在商店 {pr} 金幣，有緣人直接帶走。",
            ]
        else:
            templates = [
                f"擺攤中！今天有【{disp}】售價 {pr} 金幣，點我名字看商店喔！",
                f"佛系出售【{disp}】{pr} 金幣，另外也有多餘的卷軸材料在賣～",
                f"有需要【{disp}】嗎？我這只賣 {pr} 金幣，價格很公道！",
            ]
        shout = rng.choice(templates)
        return shout, shout

    # 沒擺攤或日常談話
    lv = npc["lv"]
    ev = npc.get("lastEvent", "")
    general = [
        f"目前 Lv.{lv} {cls_zh}，有人要一起出團挑戰高階地圖嗎？",
        "奇岩廣場人真多啊，逛一逛看看有沒有便宜的強化卷軸可以撿！",
        "剛剛差點被龍之谷的怪圍死，還好瞬移按得夠快……",
        "存好金幣準備幫武器衝過安定值了，希望不要白忙一場。",
    ]
    if ev and len(ev) > 4:
        general.append(ev)
    return rng.choice(general), None


def npc_combat_profile(npc: dict[str, Any], db: GameDatabase) -> dict[str, float]:
    """拆解 NPC 三維實戰能力：單體輸出(single_dps)、對群覆蓋清怪(aoe_power)、血防坦度(tank_power)"""
    cls = npc["cls"]
    lv = npc["lv"]
    tier = npc["tier"]
    eq = npc.get("eq") or {}
    card_info = npc.get("card") or {}
    c_tier = card_info.get("tier") if card_info.get("tier") in CARD_TIERS else "white"
    c_def = CARD_TIERS[c_tier]

    w_pts = 0.0
    a_pts = 0.0
    aff_off = 0
    aff_def = 0
    w_aoe = 1.15
    for slot, item in eq.items():
        sc = db.item_power_score(cls, item["id"], item.get("ench", 0))
        it = db.items.get(item["id"], {})
        if it.get("kind") == "weapon":
            if sc > 0:
                w_pts += sc
            w_aoe = max(w_aoe, WEAPON_AOE.get(it.get("type", ""), 1.12))
        else:
            if sc > 0:
                a_pts += sc
        ak = item.get("aff")
        if ak in ("atk", "hit", "spd", "crit"):
            aff_off += 1
        elif ak in ("hp", "dr"):
            aff_def += 1
        wx_o = item.get("wx")
        if isinstance(wx_o, dict) and not wx_o.get("q"):
            for wk, _ in (wx_o.get("a") or []):
                if wk in WX_OFF_KEYS:
                    aff_off += 1
                elif wk in WX_DEF_KEYS:
                    aff_def += 1

    if cls in ("mage", "ill"):
        w_aoe += 0.65
    elif cls == "elf":
        w_aoe += 0.35

    mc_b = npc_mcard_bonuses(npc, db)
    coll_b = npc_coll_bonuses(npc, db)
    cb_bonus = int((npc.get("cardCodex") or {}).get("bonus") or 0)
    skill_mult = 1.16 if tier == "whale" else 1.00 if tier == "regular" else 0.96 if tier == "scalper" else 0.88
    # 對群目標數：武器/職業對群 × 變身卡擴散倍率 × 局內升級技能成長
    aoe_cap = w_aoe * c_def["aoe"] * (0.92 + lv * 0.015)

    # 1) 單體輸出（吃等級、武器、攻撃詞綴、變身卡增傷與攻速、V082火屬性傷害%/風屬性命中、道具圖鑑、變身圖鑑）
    mc_off_mul = (1.0 + mc_b["dmgpct"] / 100.0) * (1.0 + min(0.18, (mc_b["hit"] + cb_bonus) * 0.008))
    single_dps = (lv * 1.45 + w_pts * 0.65 + a_pts * 0.06 + aff_off * 3.0 + coll_b.get("dmg", 0) * 0.8 + cb_bonus * 0.75 + 6.5) * c_def["dmg"] * c_def["aspd"] * skill_mult * mc_off_mul

    # 2) 對群清場產能（單體 × 對群擴散的 0.72 次方平滑，反映從 1 隻到 8 隻的清怪差距）
    aoe_power = single_dps * (min(9.5, max(1.0, aoe_cap)) ** 0.72) * 0.90

    # 3) 血防坦度（防具積分＋基礎HP成長＋變身卡 HP/AC＋V082地HP/水護盾＋道具圖鑑＋吸血/減傷詞綴）
    hp_g, _ = npc_base_hp_mp(cls, lv, npc.get("stats") or CLASS_BASE_STATS[cls])
    tank_power = (lv * 1.15 + a_pts * 0.28 + (hp_g + mc_b["hp"] + coll_b.get("hp", 0)) * 0.022 + (mc_b["shield"] + coll_b.get("mp", 0)) * 0.028 + c_def["hp"] * 0.08 + (abs(c_def["ac"]) + coll_b.get("ac", 0) + cb_bonus) * 0.70 + (coll_b.get("dr", 0) + cb_bonus) * 0.65 + aff_def * 3.5 + 7.0) * skill_mult

    return {
        "single_dps": single_dps,
        "aoe_power": aoe_power,
        "tank_power": tank_power,
        "aoe_cap": aoe_cap,
        "card_rank": float(c_def["rank"]),
    }


def npc_combat_power(npc: dict[str, Any], db: GameDatabase) -> float:
    """綜合推圖戰力（供路線/難度挑選與看板摘要用）"""
    p = npc_combat_profile(npc, db)
    return 0.55 * p["aoe_power"] + 0.45 * p["tank_power"]


def stage_power_req(st: dict[str, Any]) -> float:
    """該層地圖的基準通關需求"""
    mid = st["mapId"]
    if st.get("nopool"):
        return 76.0 if mid == 37 else 84.0
    if mid == 4203:
        return 60.0
    return float(st["recLv"]) * 1.25


def eval_floor_combat(
    prof: dict[str, float], st: dict[str, Any], diff: dict[str, Any], run_luck: float
) -> dict[str, float]:
    """
    方案 2 怪潮對決：
    1) NPC 對群輸出 vs 怪物數量×血量倍率 -> 清怪比 clear_ratio（不代表打不動，而是決定漏掉多少怪）
    2) 漏網圍毆怪數量 × 怪物傷害倍率 vs NPC 血防坦度 -> 承傷比 tank_ratio
    """
    rec_lv = float(st["recLv"])
    d_idx = int(diff["idx"])
    mon_k = float(diff["mon"])
    dvhp = max(1.0, float(st.get("dvhp", 1.0)))
    dvdmg = max(1.0, float(st.get("dvdmg", 1.0)))
    base_mobs = float(st.get("baseMobs", 22.0 + rec_lv * 1.1))
    diff_mob_mult = 0.55 if d_idx == 0 else 1.0 if d_idx == 1 else 1.32 if d_idx == 2 else 1.68
    horde_count = min(80.0, base_mobs * diff_mob_mult)

    # 這層怪物群的清場負荷（結合推薦等級、怪物實際血量與 DVHP 樓層硬度、難度倍率，並修正全地圖真實通關率及傲慢／高危法彈區壓力）
    # 對齊 combined=1.0 -> 真實無頭實戰約 55%~65% 通關率
    tw_fl = int(st.get("tw", 0) or 0)
    is_hi = bool(st.get("isHighZone"))
    zone_hp_mul = (1.32 + 0.03 * tw_fl) if tw_fl > 0 else (1.16 if is_hi else 1.0)
    zone_dmg_mul = (1.58 + 0.04 * tw_fl) if tw_fl > 0 else (1.26 if is_hi else 1.0)

    avg_hp = max(40.0, float(st.get("avgMobHp", rec_lv * 8.0)))
    hp_scale = (avg_hp / max(50.0, rec_lv * 7.5)) ** 0.20
    horde_hp_load = (rec_lv * 7.80 + 38.0) * ((horde_count / 28.0) ** 0.44) * (dvhp ** 0.24) * (mon_k ** 0.36) * hp_scale * 1.12 * zone_hp_mul
    clear_ratio = (prof["aoe_power"] * run_luck) / max(15.0, horde_hp_load)

    # 清不完而溢出的怪比例：clear_ratio 越低，越多怪衝到臉上圍毆
    overflow = max(0.22, min(2.05, 0.42 + max(0.0, 1.08 - clear_ratio) * 1.15))
    mob_dmg_load = (rec_lv * 4.25 + 24.0) * dvdmg * (mon_k ** 0.34) * overflow * 1.18 * zone_dmg_mul
    tank_ratio = (prof["tank_power"] * (0.85 + 0.30 * run_luck)) / max(15.0, mob_dmg_load)

    combined = 0.48 * clear_ratio + 0.52 * tank_ratio
    surv_p = survival_prob(combined * 10.0, 10.0)
    return {
        "mobs": horde_count,
        "clr": clear_ratio,
        "tank": tank_ratio,
        "overflow": overflow,
        "surv_p": surv_p,
    }


def eval_boss_combat(
    prof: dict[str, float], st: dict[str, Any], diff: dict[str, Any], run_luck: float, is_dragon: bool = False
) -> float:
    """首領／龍王單挑檢定：依賴單體輸出與續戰坦度（擴散不幫打單隻王）"""
    boss_k = float(diff["boss"])
    if is_dragon:
        base_req = stage_power_req(st) * (0.62 if diff["idx"] == 0 else 1.0 if diff["idx"] == 1 else 1.38 if diff["idx"] == 2 else 1.85) * 1.05
    else:
        b_lv = float(st.get("bossLv", st["recLv"] + 5))
        b_hp = float(st.get("bossHp", 12000))
        hp_fac = (b_hp / 12000.0) ** 0.14
        base_req = (b_lv * 1.25 + 6.5) * hp_fac * (boss_k ** 0.36)
    boss_eff = (0.58 * prof["single_dps"] + 0.42 * prof["tank_power"]) * run_luck
    return survival_prob(boss_eff, base_req)


_DIFF_UNLOCK_RANK = {"lock": -1, "none": 0, "hard": 1, "nightmare": 2}


def _normalize_diff_unlock(val: Any) -> str:
    if val is True:
        return "nightmare"
    if val is False or val is None:
        return "none"
    s = str(val).strip().lower()
    if s in ("nightmare", "nm", "3", "惡夢", "all"):
        return "nightmare"
    if s in ("hard", "2", "困難"):
        return "hard"
    if s in ("lock", "locked", "鎖定"):
        return "lock"
    return "none"


_SCALPER_GOLD_FARM_LABELS = frozenset({
    "奇岩地監 1-4F",
    "象牙塔 1-4F",
    "騎士洞窟 1-4F",
    "螞蟻洞窟 1-3F",
})
_ELF_MAT_FARM_LABELS = frozenset({
    "妖精森林",
    "眠龍洞穴 1-3F",
})
LEATHER_ID = 40405
LEATHER_SHORT_MIN = 1200
LEATHER_RESUME_MAX = 1800
LEATHER_SAT_MAX = 3000
ELF_MAT_LIMITS: tuple[tuple[int, str, int, int, int], ...] = (
    (40515, "元素石", 25, 50, 200),
    (40520, "精靈粉末", 80, 140, 300),
    (40521, "精靈羽翼", 8, 18, 60),
)
_LEATHER_FARM_LABELS = frozenset({
    "說話之島",
    "古魯丁地監 1-3F",
    "奇岩地監 1-4F",
    "妖精森林",
})


def _update_hysteresis_flag(
    state: dict[str, Any] | None,
    key: str,
    should_open: bool,
    should_close: bool,
) -> bool:
    """通用雙門檻遲滯開關：開啟條件成立時啟動，達回補關閉線才關閉，避免單一門檻反覆震盪。"""
    if state is None:
        return bool(should_open)
    active = bool(state.get(key, False))
    if active:
        if should_close:
            active = False
    elif should_open:
        active = True
    state[key] = active
    return active


def _update_leather_farm_active(state: dict[str, Any] | None, leather_total: int) -> bool:
    """皮革雙門檻遲滯開關：< 1,200 啟動農革，回補至 >= 1,800 才關閉。"""
    return _update_hysteresis_flag(
        state,
        "leatherFarmActive",
        leather_total < LEATHER_SHORT_MIN,
        leather_total >= LEATHER_RESUME_MAX,
    )


def _update_elf_farm_active(state: dict[str, Any] | None, totals: dict[int, int]) -> bool:
    """精靈素材雙門檻遲滯開關：元素石/粉末/羽翼任一低於 (25/80/8) 開啟，三項同時回補至 (50/140/18) 才關閉。"""
    should_open = any(int(totals.get(iid, 0) or 0) < mn for iid, _, mn, _, _ in ELF_MAT_LIMITS)
    should_close = all(int(totals.get(iid, 0) or 0) >= rsm for iid, _, _, rsm, _ in ELF_MAT_LIMITS)
    return _update_hysteresis_flag(state, "elfFarmActive", should_open, should_close)
_FARM_MODES = frozenset({"normal", "push", "safe", "gold", "elf_mat", "leather"})
_FARM_MODE_ZH: dict[str, str] = {
    "normal": "正常挑圖",
    "push": "衝等越級",
    "safe": "穩刷降難",
    "gold": "農金幣(自動高金幣前4圖)",
    "elf_mat": "農精靈材(妖精森林/眠龍)",
    "leather": "農皮革(說島/古監1-3F/奇監1-4F/妖森)",
}


def _rank_gold_farm_segs(npcs: list[dict[str, Any]], min_samples: int = 8) -> list[str]:
    """依全服最近 combatLog 真實淨金幣均值（扣除商人 2× 加成還原圖面收益）排序農金幣熱門圖。"""
    acc: dict[str, list[float]] = {}
    for n in npcs:
        for c in n.get("combatLog") or []:
            seg = c.get("seg")
            if not seg:
                continue
            sc_mul = max(1.0, float(c.get("scMul") or 1.0))
            base_g = float(c.get("g", 0) or 0) / sc_mul
            rec = acc.get(seg)
            if rec is None:
                acc[seg] = [base_g, 1.0]
            else:
                rec[0] += base_g
                rec[1] += 1.0
    ranked = [
        (tot_g / cnt, cnt, seg)
        for seg, (tot_g, cnt) in acc.items()
        if cnt >= min_samples and tot_g > 0
    ]
    ranked.sort(reverse=True)
    return [seg for _, _, seg in ranked]


def _recent_loss_streaks(
    npc: dict[str, Any],
    seg_label: str,
    diff_names: list[str],
) -> tuple[list[int], int]:
    """統計該 NPC 最近在同一地圖各難度與整體的連敗次數，供連敗自動退階與地圖冷卻。"""
    clog = npc.get("combatLog") or []
    diff_streaks = [0] * len(diff_names)
    done_diff = [False] * len(diff_names)
    name_to_idx = {nm: idx for idx, nm in enumerate(diff_names)}
    seg_streak = 0
    seg_done = False
    for rec in reversed(clog[-24:]):
        if rec.get("seg") != seg_label:
            continue
        won = bool(rec.get("win"))
        if not seg_done:
            if won:
                seg_done = True
            else:
                seg_streak += 1
        di = name_to_idx.get(str(rec.get("diff", "")))
        if di is not None and not done_diff[di]:
            if won:
                done_diff[di] = True
            else:
                diff_streaks[di] += 1
    return diff_streaks, seg_streak


def choose_segment_and_diff(
    npc: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    force_hard: bool = False,
    ai_macro: dict[str, Any] | None = None,
    tick_id: int = 0,
    leather_short: bool = False,
    gold_rank_labels: list[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    lv = npc["lv"]
    tier = npc["tier"]
    ai_dir = npc.get("aiDir") or {}
    farm_mode = str(ai_dir.get("farmMode") or "normal").strip().lower()
    if farm_mode not in _FARM_MODES:
        farm_mode = "normal"
    # 商人 (scalper) 排除 LLM 強制農素材 (elf_mat / leather)，保留 safe / push / gold 正常調度
    if tier == "scalper" and farm_mode in ("elf_mat", "leather"):
        farm_mode = "normal"
        if isinstance(ai_dir, dict):
            ai_dir.pop("farmMode", None)
    avoid_seg = ""
    if ai_dir.get("avoidSeg"):
        until_t = int(ai_dir.get("avoidUntil", 0) or 0)
        if tick_id <= 0 or until_t > tick_id:
            avoid_seg = str(ai_dir["avoidSeg"])
        else:
            ai_dir.pop("avoidSeg", None)
            ai_dir.pop("avoidUntil", None)

    def _drop_avoid(segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not avoid_seg or len(segs) <= 1:
            return segs
        kept = [g for g in segs if g.get("label") != avoid_seg]
        return kept if kept else segs

    npc_ul = _normalize_diff_unlock(ai_dir.get("diffUnlock"))
    tier_ul_raw = _normalize_diff_unlock(((ai_macro or {}).get("tierDiffUnlock") or {}).get(tier))
    tier_ul = tier_ul_raw if lv >= 14 else "none"
    if npc_ul == "lock":
        eff_unlock = "none"
    elif _DIFF_UNLOCK_RANK.get(npc_ul, 0) >= _DIFF_UNLOCK_RANK.get(tier_ul, 0):
        eff_unlock = npc_ul if npc_ul != "none" else tier_ul
    else:
        eff_unlock = tier_ul

    tier_offset = 3 if tier == "whale" else 1 if tier == "regular" else -1 if tier == "casual" else 0
    target_entry = max(9, lv + tier_offset)
    max_entry = max(9, lv + (3 if tier == "whale" else 2 if tier == "regular" else 1))
    prof = npc_combat_profile(npc, db)
    easy_diff = db.diffs[0]
    norm_diff = db.diffs[1] if len(db.diffs) > 1 else db.diffs[0]
    hard_diff = db.diffs[2] if len(db.diffs) > 2 else norm_diff
    nm_diff = db.diffs[3] if len(db.diffs) > 3 else hard_diff

    def _seg_combat_rel(seg_obj: dict[str, Any], d_obj: dict[str, Any]) -> tuple[float, float, float]:
        end_st = seg_obj["stages"][-1]
        ev = eval_floor_combat(prof, end_st, d_obj, 1.0)
        return 0.48 * ev["clr"] + 0.52 * ev["tank"], ev["clr"], ev["tank"]

    def _can_enter_seg(seg_obj: dict[str, Any]) -> tuple[bool, float]:
        peak_allowance = 8 if tier == "whale" else 5 if tier == "regular" else 4
        lvl_ok = seg_obj["entryRec"] <= max_entry and seg_obj["peakRec"] <= max_entry + peak_allowance
        rel_n, _, tank_n = _seg_combat_rel(seg_obj, norm_diff)
        if lvl_ok:
            return True, rel_n
        rel_e, clr_e, tank_e = _seg_combat_rel(seg_obj, easy_diff)
        combat_ok = (rel_n >= 0.78 and tank_n >= 0.65) or (tank_e >= 0.95 and clr_e >= 0.85)
        sanity_ok = (lv >= 22) or (seg_obj["entryRec"] <= max_entry + 6)
        return bool(combat_ok and sanity_ok), rel_n

    # 1) AI farmMode 策略傾向："elf_mat" 優先刷元素石/妖精森材料圖、"leather" 優先刷皮革圖、"gold" 優先高金幣圖（仍受 _can_enter_seg 與避險限制）
    elf_mat_segs = (
        _drop_avoid([g for g in db.segments if g.get("label") in _ELF_MAT_FARM_LABELS and _can_enter_seg(g)[0]])
        if farm_mode == "elf_mat"
        else []
    )
    want_leather_farm = (farm_mode == "leather") or (
        leather_short and farm_mode in ("normal", "safe") and tier in ("casual", "regular")
    )
    leather_segs = (
        _drop_avoid([g for g in db.segments if g.get("label") in _LEATHER_FARM_LABELS and _can_enter_seg(g)[0]])
        if want_leather_farm
        else []
    )
    want_gold_farm = (farm_mode == "gold") or (tier == "scalper" and int(npc.get("gold", 0)) < 30_000_000 and lv >= 16 and farm_mode == "normal")
    gold_farm_segs: list[dict[str, Any]] = []
    if want_gold_farm:
        seg_by_lbl = {g.get("label"): g for g in db.segments if g.get("label")}
        picked_gold: list[dict[str, Any]] = []
        seen_lbls: set[str] = set()
        if gold_rank_labels:
            for lbl_g in gold_rank_labels:
                sg_g = seg_by_lbl.get(lbl_g)
                if sg_g and _can_enter_seg(sg_g)[0] and lbl_g not in seen_lbls:
                    picked_gold.append(sg_g)
                    seen_lbls.add(lbl_g)
        if len(picked_gold) < 4:
            for sg_f in db.segments:
                lbl_f = sg_f.get("label")
                if lbl_f in _SCALPER_GOLD_FARM_LABELS and lbl_f not in seen_lbls and _can_enter_seg(sg_f)[0]:
                    picked_gold.append(sg_f)
                    seen_lbls.add(lbl_f)
        gold_farm_segs = _drop_avoid(picked_gold[:4])
    if elf_mat_segs and rng.random() < 0.75:
        seg = rng.choice(elf_mat_segs)
    elif leather_segs and rng.random() < (0.85 if farm_mode == "leather" else 0.28):
        # 說話之島為單層全池掉革，農革效率最高，給 2 倍權重
        w_pool = [g for g in leather_segs for _ in range(2 if g.get("label") == "說話之島" else 1)]
        seg = rng.choice(w_pool or leather_segs)
    elif gold_farm_segs and rng.random() < (0.70 if farm_mode == "gold" else 0.55):
        seg = rng.choice(gold_farm_segs)
    else:
        # 新手／一般／商人偶爾會往下挑選低於自己能力的關卡，改刷困難或惡夢拚經驗與掉寶；push/safe 模式調整低圖比例
        farm_low_prob = 0.38 if tier == "casual" else 0.35 if tier == "scalper" else 0.32 if tier == "regular" else 0.0
        if eff_unlock == "nightmare":
            farm_low_prob = max(farm_low_prob, 0.50 if tier != "whale" else 0.25)
        elif eff_unlock == "hard":
            farm_low_prob = max(farm_low_prob, 0.44 if tier != "whale" else 0.18)
        if farm_mode == "push":
            farm_low_prob = 0.0
        elif farm_mode == "safe":
            farm_low_prob = max(farm_low_prob, 0.55)
        low_cands = _drop_avoid([g for g in db.segments if g["peakRec"] <= max(10, lv - 2) and g["entryRec"] <= max(9, lv - 4)])
        if lv >= 14 and low_cands and rng.random() < farm_low_prob:
            low_target = max(9, lv - rng.randint(4, 9))
            low_cands.sort(key=lambda g: (abs(g["entryRec"] - low_target), g["peakRec"]))
            seg = rng.choice(low_cands[: min(4, len(low_cands))])
        else:
            entered = [(g, rel_g) for g in db.segments for ok_g, rel_g in [_can_enter_seg(g)] if ok_g]
            if not entered:
                entered = [(db.segments[0], 1.0)]
            if avoid_seg and len(entered) > 1:
                kept_ent = [pair for pair in entered if pair[0].get("label") != avoid_seg]
                if kept_ent:
                    entered = kept_ent
            target_rel = 0.86 if farm_mode == "push" else (1.30 if farm_mode == "safe" else (1.05 if tier == "whale" else 0.96 if tier == "regular" else 1.10))
            diff_names_cur = [d["name"] for d in db.diffs]

            def _seg_rank(pair: tuple[dict[str, Any], float]) -> tuple[int, float, float]:
                sg, rel_g = pair
                _, sg_losses = _recent_loss_streaks(npc, sg["label"], diff_names_cur)
                loss_pen = 2 if sg_losses >= 2 else 0
                if farm_mode == "safe":
                    band = (0 if rel_g >= 1.05 else 1) + loss_pen
                elif farm_mode == "push":
                    band = (0 if (rel_g >= 0.72 and sg["entryRec"] >= target_entry) else 1) + loss_pen
                    return (band, -float(sg["entryRec"]), abs(rel_g - target_rel))
                elif 0.72 <= rel_g <= 1.40 and sg["entryRec"] >= target_entry - 4:
                    band = 0 + loss_pen
                elif sg["entryRec"] >= target_entry - 4:
                    band = 1 + loss_pen
                else:
                    band = 2 + loss_pen
                return (
                    band,
                    round(abs(rel_g - target_rel), 3) + abs(sg["entryRec"] - target_entry) * 0.02,
                    abs(sg["peakRec"] - target_entry),
                )

            entered.sort(key=_seg_rank)
            top_k = [pair[0] for pair in entered[: min(5, len(entered))]]
            seg = rng.choice(top_k)

    # 以實際路線中段層在 普通 / 困難 / 惡夢 的清怪與坦度比決定難度，確保刷高難度是挑實力能過關的低等區
    ref_stage = seg["stages"][len(seg["stages"]) // 2]

    def _rel(d_obj: dict[str, Any]) -> float:
        ev = eval_floor_combat(prof, ref_stage, d_obj, 1.0)
        return 0.48 * ev["clr"] + 0.52 * ev["tank"]

    rel = _rel(norm_diff)
    rel_hard = _rel(hard_diff)
    rel_nm = _rel(nm_diff)

    if tier == "whale":
        if rel < 0.72:
            weights = [0.78, 0.22, 0.0, 0.0]
        elif rel < 1.05:
            weights = [0.25, 0.58, 0.17, 0.0]
        elif rel < 1.40:
            weights = [0.05, 0.35, 0.48, 0.12]
        else:
            weights = [0.0, 0.18, 0.48, 0.34]
    elif tier == "casual":
        if rel_nm >= 0.92:
            weights = [0.06, 0.18, 0.38, 0.38]
        elif rel_hard >= 0.88:
            weights = [0.16, 0.36, 0.38, 0.10 if rel_nm >= 0.75 else 0.0]
        elif rel < 0.72:
            weights = [0.78, 0.22, 0.0, 0.0]
        else:
            weights = [0.60, 0.34, 0.06, 0.0] if rel < 1.25 else [0.32, 0.52, 0.16, 0.0]
    elif tier == "scalper":
        if rel_nm >= 0.92:
            weights = [0.0, 0.16, 0.40, 0.44]
        elif rel_hard >= 0.88:
            weights = [0.05, 0.38, 0.45, 0.12 if rel_nm >= 0.75 else 0.0]
        elif rel < 0.72:
            weights = [0.75, 0.25, 0.0, 0.0]
        else:
            weights = [0.35, 0.60, 0.05, 0.0]
    else:  # regular
        if rel_nm >= 0.92:
            weights = [0.0, 0.14, 0.40, 0.46]
        elif rel_hard >= 0.88:
            weights = [0.05, 0.35, 0.46, 0.14 if rel_nm >= 0.75 else 0.0]
        elif rel < 0.72:
            weights = [0.72, 0.28, 0.0, 0.0]
        elif rel < 1.05:
            weights = [0.42, 0.53, 0.05, 0.0]
        else:
            weights = [0.12, 0.58, 0.28, 0.02]

    # eff_unlock 直接卡對應難度的實戰戰力（rel_hard >= 0.80 才開困難保底；rel_nm >= 0.82 才開惡夢保底）
    if eff_unlock == "hard" and len(weights) == 4:
        if rel_hard >= 0.80:
            nm_w = max(weights[3], 0.09 if rel_nm >= 0.78 else 0.0)
            hi_sum = weights[2] + weights[3]
            if hi_sum < 0.42:
                weights = [min(weights[0], 0.16), min(weights[1], 0.38), max(weights[2], 0.38), nm_w]
    elif eff_unlock == "nightmare" and len(weights) == 4:
        if rel_nm >= 0.82:
            ul_floor = [0.03, 0.15, 0.42, 0.40] if rel_hard >= 0.90 else [0.06, 0.22, 0.40, 0.32]
            if weights[2] + weights[3] < 0.60:
                weights = [min(weights[0], ul_floor[0]), min(weights[1], ul_floor[1]), max(weights[2], ul_floor[2]), max(weights[3], ul_floor[3])]
        elif rel_hard >= 0.80:
            # 惡夢戰力未達標但困難夠穩：只開困難保底、不硬拉進惡夢
            if weights[2] < 0.38:
                weights = [min(weights[0], 0.16), min(weights[1], 0.42), max(weights[2], 0.38), min(weights[3], 0.05)]

    if force_hard and (tier in ("whale", "regular") or eff_unlock != "none") and rel_hard >= 0.68:
        if rel_nm >= 0.75:
            weights = [0.0, 0.25 * weights[0], weights[1] * 0.6 + weights[2], weights[3] + weights[1] * 0.4 + weights[0] * 0.75]
        else:
            weights = [0.0, 0.35 * weights[0] + weights[1] * 0.5, weights[0] * 0.65 + weights[1] * 0.5 + weights[2], weights[3]]

    ai_bias = int(ai_dir.get("diffBias", 0))
    if ai_bias != 0 and len(db.diffs) == 4:
        if ai_bias < 0:
            weights = [weights[0] + weights[1] * 0.5, weights[1] * 0.5 + weights[2] * 0.4, weights[2] * 0.6 + weights[3] * 0.3, weights[3] * 0.7]
        elif ai_bias >= 2:
            if rel_nm >= 0.72:
                weights = [
                    weights[0] * 0.15,
                    weights[1] * 0.35 + weights[0] * 0.10,
                    weights[0] * 0.40 + weights[1] * 0.40 + weights[2] * 0.75,
                    weights[0] * 0.35 + weights[1] * 0.25 + weights[2] * 0.25 + weights[3],
                ]
            elif rel_hard >= 0.65:
                weights = [weights[0] * 0.25, weights[0] * 0.35 + weights[1] * 0.55, weights[0] * 0.40 + weights[1] * 0.45 + weights[2], weights[3] * 0.5]
        else:
            if rel_nm >= 0.68:
                weights = [weights[0] * 0.5, weights[0] * 0.5 + weights[1] * 0.6, weights[1] * 0.4 + weights[2] * 0.7 + weights[3] * 0.2, weights[2] * 0.3 + weights[3] * 0.8]
            elif rel_hard >= 0.65:
                weights = [weights[0] * 0.5, weights[0] * 0.5 + weights[1] * 0.65, weights[1] * 0.35 + weights[2] + weights[3] * 0.3, weights[3] * 0.5]

    # combatLog 連敗退階機制：同一張圖同一難度連敗 >= 2 次時大幅壓低該難度及更高難度權重，把機率退回低一階安全難度
    min_diff = min(max(0, int(seg.get("minDiff", 0))), max(0, len(db.diffs) - 1))
    diff_streaks, _ = _recent_loss_streaks(npc, seg["label"], [d["name"] for d in db.diffs])
    if len(weights) == len(diff_streaks) and len(weights) >= 2:
        max_bad = 0
        for d_i in range(max(1, min_diff + 1), len(weights)):
            max_bad = max(max_bad, diff_streaks[d_i])
            if max_bad >= 2:
                pen = 0.02 if max_bad >= 3 else 0.12
                cut = weights[d_i] * (1.0 - pen)
                weights[d_i] *= pen
                weights[d_i - 1] += cut
    for z_i in range(min_diff):
        if z_i < len(weights):
            if min_diff < len(weights):
                weights[min_diff] += weights[z_i]
            weights[z_i] = 0.0
    if sum(weights) <= 0 and min_diff < len(weights):
        weights[min_diff] = 1.0
    diff = rng.choices(db.diffs, weights=weights, k=1)[0]
    return seg, diff


# ---- 1. 天賦樹（對應 game.js TALN / TAL_GATE=3） ----
TALN_META: dict[str, tuple[str, int, int, int]] = {
    "s1": ("S", 1, 5, 1), "s2": ("S", 1, 5, 1), "s3": ("S", 2, 5, 1), "s4": ("S", 3, 5, 2), "s5": ("S", 5, 1, 3),
    "a1": ("A", 1, 5, 1), "a2": ("A", 2, 5, 1), "a3": ("A", 3, 5, 2), "a4": ("A", 4, 5, 2), "a5": ("A", 5, 1, 3),
    "g1": ("G", 1, 5, 1), "g2": ("G", 2, 5, 1), "g3": ("G", 3, 5, 2), "g4": ("G", 4, 3, 2), "g5": ("G", 5, 1, 3),
    "t1": ("T", 1, 6, 1), "t2": ("T", 1, 6, 1), "t3": ("T", 1, 6, 1), "t4": ("T", 1, 6, 1),
    "t5": ("T", 1, 6, 1), "t6": ("T", 1, 6, 1), "t7": ("T", 5, 1, 3), "t8": ("T", 7, 1, 4),
    "c1": ("C", 1, 3, 1), "c2": ("C", 2, 1, 2),
}
TAL_GATE = 3


def ensure_npc_tal(npc: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    tal = npc.get("tal")
    if not isinstance(tal, dict):
        tal = {}
    n = tal.get("n") if isinstance(tal.get("n"), dict) else {}
    fk = [int(x) for x in (tal.get("fk") or []) if str(x).lstrip("-").isdigit()]
    route = tal.get("route")
    if not isinstance(route, list) or not route:
        tier = npc.get("tier", "regular")
        if tier == "scalper":
            route = ["G", "S", "C", "A", "T"]
        elif tier == "whale":
            route = ["C", "A", "S", "G", "T"]
        elif tier == "casual":
            route = rng.choice([["S", "G", "C", "A", "T"], ["A", "G", "S", "C", "T"]])
        else:
            route = ["C", "S", "A", "G", "T"]
    clean_route = [b for b in dict.fromkeys(str(x).upper() for x in route) if b in ("S", "A", "G", "T", "C")]
    for b in ("C", "S", "A", "G", "T"):
        if b not in clean_route:
            clean_route.append(b)
    tal_obj = {"n": {str(k): int(v) for k, v in n.items() if str(k) in TALN_META and int(v) > 0}, "fk": list(dict.fromkeys(fk)), "route": clean_route}
    npc["tal"] = tal_obj
    return tal_obj


def tal_branch_nodes(br: str, cls: str, tier: str) -> list[str]:
    if br == "C":
        return ["c1", "c2"]
    if br == "S":
        return ["s1", "s2", "s3", "s4", "s5"]
    if br == "A":
        return ["a1", "a2", "a3", "a4", "a5"]
    if br == "G":
        return ["g1", "g2", "g3", "g4", "g5"]
    if cls == "elf":
        base = ["t2", "t3", "t1", "t5", "t6", "t4"]
    elif cls in ("mage", "ill"):
        base = ["t4", "t5", "t3", "t6", "t2", "t1"]
    else:
        base = ["t1", "t3", "t2", "t5", "t6", "t4"]
    if tier == "scalper":
        base = ["t6", "t3", base[0], "t5", "t2", "t4"]
    return [*dict.fromkeys(base), "t7", "t8"]


def allocate_npc_talents(npc: dict[str, Any], rng: random.Random) -> dict[str, int]:
    tal = ensure_npc_tal(npc, rng)
    n: dict[str, int] = tal["n"]
    lv = max(1, int(npc.get("lv", 1)))
    total = max(0, lv - 1) + len(tal["fk"])

    # Clean overflow just like game.js talCalcObj
    used = sum(int(n[k]) * TALN_META[k][3] for k in list(n.keys()) if k in TALN_META)
    if used > total:
        n.clear()
        used = 0
    avail = total - used

    br_spent = {"S": 0, "A": 0, "G": 0, "T": 0, "C": 0}
    for k, q in n.items():
        if k in TALN_META:
            br_spent[TALN_META[k][0]] += q * TALN_META[k][3]

    # Allocate round-robin across top preferred branches first (capped gently so high-tier ultimates unlock cleanly)
    tier = npc.get("tier", "regular")
    cls = npc.get("cls", "knight")
    route = tal["route"]
    # Target point milestones per branch order
    branch_caps = [15, 12, 12, 18, 5]
    for b_idx, br in enumerate(route):
        if avail <= 0:
            break
        cap = branch_caps[b_idx] if b_idx < len(branch_caps) else 18
        if br == "C":
            cap = 5
        nodes = tal_branch_nodes(br, cls, tier)
        progressed = True
        while avail > 0 and br_spent[br] < cap and progressed:
            progressed = False
            for nid in nodes:
                _, n_tier, n_max, n_cost = TALN_META[nid]
                cur = n.get(nid, 0)
                if cur >= n_max:
                    continue
                if br_spent[br] < (n_tier - 1) * TAL_GATE:
                    continue
                if avail < n_cost or br_spent[br] + n_cost > cap + 2:
                    continue
                n[nid] = cur + 1
                br_spent[br] += n_cost
                avail -= n_cost
                progressed = True
                break

    # Spend any leftover points greedily down the route
    while avail > 0:
        picked = False
        for br in route:
            for nid in tal_branch_nodes(br, cls, tier):
                _, n_tier, n_max, n_cost = TALN_META[nid]
                cur = n.get(nid, 0)
                if cur < n_max and br_spent[br] >= (n_tier - 1) * TAL_GATE and avail >= n_cost:
                    n[nid] = cur + 1
                    br_spent[br] += n_cost
                    avail -= n_cost
                    picked = True
                    break
            if picked:
                break
        if not picked:
            break
    return br_spent


def tal_summary(npc: dict[str, Any]) -> dict[str, Any]:
    tal = npc.get("tal") or {}
    n = tal.get("n") or {}
    lv = max(1, int(npc.get("lv", 1)))
    total = max(0, lv - 1) + len(tal.get("fk") or [])
    br = {"S": 0, "A": 0, "G": 0, "T": 0, "C": 0}
    used = 0
    for k, q in n.items():
        if k in TALN_META:
            pts = int(q) * TALN_META[k][3]
            br[TALN_META[k][0]] += pts
            used += pts
    return {"used": used, "total": total, "br": br}


# ---- 3. 魔法娃娃（打王掉落、每次出戰消耗 1 張召喚符） ----
def ensure_npc_dolls(npc: dict[str, Any]) -> dict[str, Any]:
    d = npc.get("dolls")
    if not isinstance(d, dict):
        d = {}
    own = [str(x) for x in dict.fromkeys(d.get("own") or [])]
    tok = max(0, int(d.get("tok", 0)))
    sel = str(d.get("sel") or "")
    if sel and sel not in own:
        sel = ""
    obj = {"own": own, "tok": tok, "sel": sel}
    npc["dolls"] = obj
    return obj


def score_doll_for_cls(doll: dict[str, Any], cls: str) -> float:
    sc = 0.0
    for entry in doll.get("pw") or []:
        if not isinstance(entry, list) or len(entry) < 3:
            continue
        code = str(entry[0])
        v = float(entry[1] or 0)
        p = float(entry[2] or 0)
        if code == "Doll_Dmg":
            sc += v * (6.0 if cls in ("royal", "knight", "darkelf", "dk") else 1.5)
        elif code == "Doll_DmgBow":
            sc += v * (6.5 if cls == "elf" else 0.5)
        elif code == "Doll_Hit":
            sc += v * (2.5 if cls in ("royal", "knight", "darkelf", "dk") else 0.5)
        elif code == "Doll_HitBow":
            sc += v * (2.8 if cls == "elf" else 0.2)
        elif code == "Doll_Sp":
            sc += v * (7.0 if cls in ("mage", "ill") else 1.0)
        elif code == "Doll_DmgDown":
            sc += v * 3.5
        elif code == "Doll_DmgDown_Npc" or code == "Doll_DmgDownR":
            sc += v * max(0.05, p / 100.0) * 6.0
        elif code == "Doll_Hp":
            sc += v * 0.22
        elif code == "Doll_Mp":
            sc += v * (0.35 if cls in ("mage", "ill") else 0.12)
        elif code == "Doll_Ac":
            sc += abs(v) * 2.5
        elif code == "Doll_Mr":
            sc += v * 1.2  # 【特別版限定】3.80 MR 實裝後由 0.7 調升至 1.2
        elif code in ("Doll_Regist_Freeze", "Doll_Regist_Stun"):
            sc += v * 0.9  # 【特別版限定】已實作於 eFreeze 定身抗性
        elif code == "Doll_Exp":
            sc += v * 0.35
        elif code == "Doll_Speed":
            sc += 10.0
        elif code == "Doll_Skill":
            sc += max(1.0, p) * 2.2
        elif code == "Doll_HpTR":
            sc += (v / max(1.0, p)) * 6.0
        elif code == "Doll_MpTR":
            sc += (v / max(1.0, p)) * (9.0 if cls in ("mage", "ill") else 3.0)
        elif code.startswith("Doll_Stat_"):
            sc += v * 3.2
        elif code == "Doll_DmgR":
            sc += v * (p / 100.0) * 4.0
    return sc


def choose_npc_doll(npc: dict[str, Any], db: GameDatabase, diff: dict[str, Any]) -> str:
    dolls = ensure_npc_dolls(npc)
    own = [did for did in dolls["own"] if did in db.dolls]
    if not own or dolls["tok"] <= 0:
        return ""
    cls = npc.get("cls", "knight")
    best_id = max(own, key=lambda did: score_doll_for_cls(db.dolls[did], cls))
    dolls["sel"] = best_id

    use_pref = str((npc.get("aiDir") or {}).get("useDoll", "")).lower()
    d_idx = int(diff.get("idx", 1))
    tok = dolls["tok"]
    if use_pref == "always":
        return best_id
    if use_pref == "save":
        return best_id if tok >= 6 or d_idx >= 3 else ""
    if use_pref == "push":
        return best_id if d_idx >= 2 or tok >= 3 else ""

    tier = npc.get("tier", "regular")
    if tok >= 5 or (tier in ("whale", "regular") and d_idx >= 1) or d_idx >= 2:
        return best_id
    return ""


# ---- 4. 復活卷軸（40089：真實打怪掉落 + 雜貨商補強） ----
def npc_prepare_revive_scroll(npc: dict[str, Any], db: GameDatabase, rng: random.Random) -> bool:
    bag = npc.setdefault("bag", {})
    key = "40089:0:"
    cnt = int(bag.get(key, 0))
    tier = npc.get("tier", "regular")
    rev_price = db.shop_anchor.get(40089, 30_000)

    if cnt <= 0:
        want_buy = (
            (tier == "whale" and npc["gold"] >= rev_price + 15_000)
            or (tier == "regular" and npc["gold"] >= rev_price * 3 and rng.random() < 0.85)
            or (tier == "scalper" and npc["gold"] >= rev_price * 4 and rng.random() < 0.55)
            or (tier == "casual" and npc["gold"] >= rev_price * 5 and rng.random() < 0.20)
        )
        if want_buy:
            npc["gold"] -= rev_price
            bag[key] = bag.get(key, 0) + 1
            cnt += 1

    if cnt <= 0:
        return False
    if tier == "casual" and rng.random() < 0.35:
        return False
    return True


# ---- 4b. 倖存者金幣 (49100) 真實產銷消耗 ＋ 每日任務系統 (對應 game.js DQ_POOL) ----
def spend_gold_and_coins(npc: dict[str, Any], gold_need: int, coin_need: int, db: GameDatabase) -> bool:
    """優先消耗背包內的倖存者金幣 (49100)，不足才向雜貨商以 1,000,000 金幣/枚補購。"""
    gold_need = max(0, int(gold_need))
    coin_need = max(0, int(coin_need))
    bag = npc.setdefault("bag", {})
    ckey = f"{SCROLL_GOLD_COIN}:0:"
    have_c = max(0, int(bag.get(ckey, 0)))
    short_c = max(0, coin_need - have_c)
    coin_price = db.shop_anchor.get(SCROLL_GOLD_COIN, 1_000_000)
    total_g = gold_need + short_c * coin_price
    if int(npc.get("gold", 0)) < total_g:
        return False
    npc["gold"] -= total_g
    used_from_bag = min(have_c, coin_need)
    if used_from_bag > 0:
        bag[ckey] -= used_from_bag
        if bag[ckey] <= 0:
            del bag[ckey]
    return True


def _append_npc_act_log(npc: dict[str, Any], tick_id: int, msg: str) -> None:
    alog = npc.setdefault("actLog", [])
    alog.append({"t": tick_id, "msg": str(msg)[:120]})
    cutoff = tick_id - 66
    npc["actLog"] = [x for x in alog if int(x.get("t", 0)) >= cutoff][-66:]


def _redistribute_excess_coins(
    npcs: list[dict[str, Any]], rng: random.Random, tick_id: int, ticker: list[str]
) -> dict[str, int]:
    """背包倖存幣 (49100) 超過 20 枚的 NPC，把超出的數量隨機分給持有量倒數 25% 以下的 NPC。"""
    ckey = f"{SCROLL_GOLD_COIN}:0:"
    counts: list[tuple[int, dict[str, Any]]] = [
        (max(0, int((n.get("bag") or {}).get(ckey, 0))), n) for n in npcs
    ]
    donors = [(c, n) for c, n in counts if c > 20]
    if not donors or len(counts) < 2:
        return {"shared": 0, "donors": 0, "receivers": 0}
    counts_sorted = sorted(counts, key=lambda x: x[0])
    bottom_k = max(1, len(counts_sorted) // 4)
    cutoff = counts_sorted[bottom_k - 1][0]
    receivers = [n for c, n in counts_sorted if c <= cutoff and c <= 20]
    if not receivers:
        return {"shared": 0, "donors": 0, "receivers": 0}

    total_shared = 0
    recv_got: dict[str, int] = {}
    recv_by_id = {str(n["id"]): n for n in receivers}
    for c_have, donor in donors:
        excess = c_have - 20
        if excess <= 0:
            continue
        donor["bag"][ckey] = 20
        total_shared += excess
        for _ in range(excess):
            pick = rng.choice(receivers)
            pick_bag = pick.setdefault("bag", {})
            pick_bag[ckey] = int(pick_bag.get(ckey, 0)) + 1
            pid = str(pick["id"])
            recv_got[pid] = recv_got.get(pid, 0) + 1
        _append_npc_act_log(donor, tick_id, f"🤝【倖存幣共享】將超過上限的多餘 {excess} 枚倖存幣分給缺幣冒險者")
    for pid, q_got in recv_got.items():
        r_npc = recv_by_id.get(pid)
        if r_npc is not None:
            _append_npc_act_log(r_npc, tick_id, f"🎁【倖存幣受贈】收到冒險者分享的 {q_got} 枚倖存幣")
    if total_shared > 0:
        ticker.append(f"🪙【倖存幣共濟】持有超過 20 枚的大戶分享共 {total_shared} 枚倖存幣給倒數 25% 缺幣冒險者！")
    return {"shared": total_shared, "donors": len(donors), "receivers": len(recv_got)}


DQ_POOL_SIM: tuple[dict[str, Any], ...] = (
    {"cat": "A", "type": "k", "t": 100, "g": 5_000, "c": 1},
    {"cat": "A", "type": "k", "t": 300, "g": 20_000, "c": 2},
    {"cat": "A", "type": "k", "t": 800, "g": 50_000, "c": 3, "box": 40737},
    {"cat": "F", "type": "el", "t": 10, "g": 8_000, "c": 1},
    {"cat": "F", "type": "el", "t": 30, "g": 25_000, "c": 2, "box": 40737},
    {"cat": "B", "type": "b", "t": 1, "g": 10_000, "c": 1},
    {"cat": "B", "type": "b", "t": 3, "g": 30_000, "c": 2, "box": 40737},
    {"cat": "B", "type": "b", "t": 5, "g": 80_000, "c": 4, "box": 49099},
    {"cat": "C", "type": "g", "t": 10_000, "g": 5_000, "c": 1},
    {"cat": "C", "type": "g", "t": 50_000, "g": 20_000, "c": 2},
    {"cat": "C", "type": "g", "t": 200_000, "g": 60_000, "c": 3, "box": 49099},
    {"cat": "D", "type": "ch", "t": 3, "g": 8_000, "c": 1},
    {"cat": "D", "type": "ch", "t": 10, "g": 25_000, "c": 2},
    {"cat": "D", "type": "en", "t": 3, "g": 10_000, "c": 1},
    {"cat": "D", "type": "cr", "t": 2, "g": 20_000, "c": 2},
)


def ensure_npc_dq(npc: dict[str, Any], tick_id: int, rng: random.Random) -> dict[str, Any]:
    day = max(0, int(tick_id) // 24)
    dq = npc.get("dq")
    if isinstance(dq, dict) and dq.get("day") == day and isinstance(dq.get("list"), list) and dq["list"]:
        return dq
    # 每天抽 4 項不重複分類的每日任務（對齊 game.js：4 項解完額外給 15 萬＋10 倖存幣＋2 首領箱）
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for q in DQ_POOL_SIM:
        by_cat.setdefault(q["cat"], []).append(q)
    cats = list(by_cat.keys())
    rng.shuffle(cats)
    picked = []
    for cat in cats[:4]:
        q = rng.choice(by_cat[cat])
        picked.append({"type": q["type"], "t": q["t"], "p": 0, "g": q["g"], "c": q["c"], "box": q.get("box", 0), "got": False})
    dq = {"day": day, "list": picked, "bGot": False}
    npc["dq"] = dq
    return dq


def dq_progress(
    npc: dict[str, Any],
    q_type: str,
    amt: int,
    tick_id: int,
    db: GameDatabase,
    rng: random.Random,
    new_events: list[str],
) -> None:
    if amt <= 0:
        return
    dq = ensure_npc_dq(npc, tick_id, rng)
    tier = npc.get("tier", "regular")
    for q in dq["list"]:
        if q.get("got") or q.get("type") != q_type:
            continue
        q["p"] = min(q["t"], int(q.get("p", 0)) + int(amt))
        if q["p"] >= q["t"]:
            q["got"] = True
            npc["gold"] = min(TIER_GOLD_CAP[tier], npc["gold"] + int(q.get("g", 0)))
            c_rw = int(q.get("c", 0))
            if c_rw > 0:
                self_bag_add(npc, SCROLL_GOLD_COIN, 0, c_rw, None)
            box_id = int(q.get("box", 0))
            if box_id and box_id in db.items:
                self_bag_add(npc, box_id, 0, 1, None)
    if not dq.get("bGot") and dq["list"] and all(q.get("got") for q in dq["list"]):
        dq["bGot"] = True
        npc["gold"] = min(TIER_GOLD_CAP[tier], npc["gold"] + 150_000)
        self_bag_add(npc, SCROLL_GOLD_COIN, 0, 10, None)
        if 49099 in db.items:
            self_bag_add(npc, 49099, 0, 2, None)
        new_events.append("完成今日全套每日任務，抱走 10 枚倖存幣與首領箱！")


def npc_open_chests(
    npc: dict[str, Any],
    tick_id: int,
    db: GameDatabase,
    rng: random.Random,
    new_events: list[str],
    drop_pause_ids: set[int] | None = None,
) -> None:
    """讓 NPC 開啟背包內的普通/稀有/首領寶箱並推進每日開箱任務"""
    bag = npc.get("bag") or {}
    opened = 0
    avail_chest_mats = [m for m in db.chest_mats if not drop_pause_ids or m not in drop_pause_ids] or list(db.chest_mats)
    for cid in (40737, 41244, 49099):
        k = f"{cid}:0:"
        cnt = int(bag.get(k, 0))
        if cnt <= 0:
            continue
        take = min(cnt, 5)
        bag[k] -= take
        if bag[k] <= 0:
            del bag[k]
        opened += take
        for _ in range(take):
            if cid == 40737 and avail_chest_mats:
                mid = rng.choice(avail_chest_mats)
                if mid in db.items:
                    self_bag_add(npc, mid, 0, rng.randint(1, 2), None)
            elif cid == 41244:
                iid = rng.choice([SCROLL_ARMOR_NORMAL, SCROLL_WEAPON_NORMAL, *(avail_chest_mats or [40507])])
                if iid in db.items:
                    self_bag_add(npc, iid, 0, 1, None)
            elif cid == 49099:
                iid = rng.choice([SCROLL_ARMOR_NORMAL, SCROLL_WEAPON_NORMAL, SCROLL_ARMOR_BLESSED, SCROLL_WEAPON_BLESSED])
                if iid in db.items:
                    self_bag_add(npc, iid, 0, 1, None)
    if opened > 0:
        dq_progress(npc, "ch", opened, tick_id, db, rng, new_events)


# ---- 5. 基礎能力（upg：與 game.js 同步為 300,000 × 1.45^lv 遞增公式） ----
UPG_KEYS = ("hp", "mp", "atk", "spd", "int", "mag", "mv")
UPG_ZH = {"hp": "體力", "mp": "精神", "atk": "近戰傷害", "spd": "遠距離傷害", "int": "魔法傷害", "mag": "幸運", "mv": "移動速度"}
UPG_MAX = 20
UPG_BASE_COST = 300_000


def _upg_class_spec(cls: str) -> dict[str, Any]:
    """依職業回傳本職基礎能力規格：important=核心必滿、core=預設可點清單、off_dmg=完全無效跨界傷害、locked=預設禁止（核心點滿後 LLM 可解除）"""
    if cls == "elf":
        return {
            "main": "spd",
            "important": ("spd", "hp", "mv"),
            "core": ("spd", "hp", "mv", "mag"),
            "off_dmg": ("atk", "int"),
            "locked": ("mp", "atk", "int"),
        }
    if cls in ("mage", "ill"):
        return {
            "main": "int",
            "important": ("int", "mp", "hp", "mv"),
            "core": ("int", "mp", "hp", "mv", "mag"),
            "off_dmg": ("atk", "spd"),
            "locked": ("atk", "spd"),
        }
    return {
        "main": "atk",
        "important": ("atk", "hp", "mv"),
        "core": ("atk", "hp", "mv", "mag"),
        "off_dmg": ("spd", "int"),
        "locked": ("mp", "spd", "int"),
    }


def npc_upg_core_ready(npc: dict[str, Any]) -> bool:
    upg = npc.get("upg") if isinstance(npc.get("upg"), dict) else {}
    spec = _upg_class_spec(npc.get("cls", "knight"))
    return all(int(upg.get(k, 0) or 0) >= UPG_MAX for k in spec["important"])


def sanitize_npc_upg_focus(npc: dict[str, Any]) -> None:
    """檢查既有 upg 與 aiDir.upgFocus：把過往誤點的無效跨職傷害移回本職主傷，並清理誤掛的非核心 upgFocus。"""
    cls = npc.get("cls", "knight")
    spec = _upg_class_spec(cls)
    upg = ensure_npc_upg(npc)
    ai_dir = npc.get("aiDir")
    core_ready = all(upg[k] >= UPG_MAX for k in spec["important"])
    unlocked = bool(isinstance(ai_dir, dict) and ai_dir.get("upgUnlockOff") and core_ready)
    if isinstance(ai_dir, dict) and not core_ready and ai_dir.get("upgUnlockOff"):
        ai_dir["upgUnlockOff"] = False

    if not unlocked:
        # 遷移過往因 Prompt 未說明而誤點到完全無效跨職傷害的等級（如龍騎點遠距/魔攻、妖精點近戰）
        wasted = 0
        for ok in spec["off_dmg"]:
            if upg[ok] > 0:
                wasted += upg[ok]
                upg[ok] = 0
        if wasted > 0:
            main_k = spec["main"]
            room = max(0, UPG_MAX - upg[main_k])
            give_m = min(wasted, room)
            upg[main_k] += give_m
            wasted -= give_m
            if wasted > 0:
                hp_room = max(0, UPG_MAX - upg["hp"])
                upg["hp"] += min(wasted, hp_room)

    if isinstance(ai_dir, dict):
        uf = str(ai_dir.get("upgFocus") or "")
        if uf and uf in UPG_KEYS:
            if not unlocked and uf in spec["locked"]:
                ai_dir["upgFocus"] = spec["main"]
            elif cls in ("mage", "ill") and uf == "mag" and upg.get("int", 0) < UPG_MAX:
                ai_dir["upgFocus"] = "int"


def npc_upg_cost(lv: int) -> int:
    return int(round(UPG_BASE_COST * (1.45 ** max(0, int(lv)))))


def ensure_npc_upg(npc: dict[str, Any]) -> dict[str, int]:
    raw = npc.get("upg")
    clean = {
        k: max(0, min(UPG_MAX, int((raw.get(k, 0) if isinstance(raw, dict) else 0) or 0)))
        for k in UPG_KEYS
    }
    if isinstance(raw, dict):
        raw.clear()
        raw.update(clean)
        return raw
    npc["upg"] = clean
    return clean


def npc_upgrade_base_abilities(
    npc: dict[str, Any],
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    upg_mood: float = 1.0,
    tick_id: int = 0,
) -> None:
    ai_dir = npc.get("aiDir") or {}
    if ai_dir.get("upgAllow") is False or upg_mood <= 0.02:
        return
    if tick_id > 0 and int(npc.get("upgNextTick", 0) or 0) > tick_id:
        return
    sanitize_npc_upg_focus(npc)
    upg = ensure_npc_upg(npc)
    cls = npc.get("cls", "knight")
    spec = _upg_class_spec(cls)
    reserve = 5_000_000

    prio = list(spec["core"])
    if ai_dir.get("upgUnlockOff") and all(upg[k] >= UPG_MAX for k in spec["important"]):
        prio.extend(spec["locked"])

    focus = str(ai_dir.get("upgFocus") or "")
    if focus in prio:
        prio = [focus] + [k for k in prio if k != focus]

    cands = [k for k in prio if upg[k] < UPG_MAX and npc["gold"] >= reserve + npc_upg_cost(upg[k])]
    if not cands:
        # 金幣不足（或已全滿）時不重算冷卻，等存夠金幣的下一個 tick 立刻檢定
        return

    wait_ticks = (sum(upg.values()) // 2) + 1
    if rng.random() >= min(0.95, 0.75 * max(0.01, min(3.0, upg_mood))):
        if tick_id > 0:
            npc["upgNextTick"] = tick_id + wait_ticks
        return

    # 優先級越前權重越高，但不會完全死板只點單一項目；改為全階層統一每次點 1 下
    weights = [max(0.2, 3.0 - idx * 0.45) for idx in range(len(cands))]
    pick = rng.choices(cands, weights=weights, k=1)[0]
    cost_now = npc_upg_cost(upg[pick])
    npc["gold"] -= cost_now
    upg[pick] += 1
    lv_now = upg[pick]
    if tick_id > 0:
        npc["upgNextTick"] = tick_id + (sum(upg.values()) // 2) + 1
    new_events.append(f"花 {cost_now:,} 強化基礎能力【{UPG_ZH[pick]} Lv.{lv_now}】")
    if lv_now in (5, 10, 15, 20):
        ticker.append(f"💪【基礎鍛鍊】「{npc['name']}」斥資 {cost_now:,} 金幣將基礎【{UPG_ZH[pick]}】練至 Lv.{lv_now}！")


# ---- 6. 奇岩賭坊：骰子莊家 ＋ 賽西賽狗場（完全比照 game.js 規則） ----
DICE_BETS_NPC = (10_000, 100_000, 1_000_000, 10_000_000)
DOG_FIELD = (
    ("疾風", 1.10, "乾燥", "潮濕"),
    ("雷霆", 1.06, "炎熱", "雪地"),
    ("白牙", 1.02, "雪地", "炎熱"),
    ("銀月", 1.07, "潮濕", "乾燥"),
    ("赤焰", 0.98, "炎熱", "潮濕"),
    ("鐵蹄", 1.04, "乾燥", "雪地"),
    ("黑影", 0.99, "雪地", "乾燥"),
    ("小不點", 0.92, "潮濕", "炎熱"),
    ("老黃", 0.95, "乾燥", None),
    ("幸運星", 0.90, None, None),
)
DOG_WEATHER = (
    ("晴天", "乾燥", 1.0, 3.0),
    ("陰天", None, 0.0, 2.0),
    ("小雨", "潮濕", 1.0, 2.0),
    ("大雨", "潮濕", 1.6, 1.0),
    ("下雪", "雪地", 1.2, 1.5),
    ("酷熱", "炎熱", 1.2, 1.5),
)


def npc_gamble_dice_and_dog(
    npc: dict[str, Any],
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    gamble_mood: float = 1.0,
) -> None:
    ai_dir = npc.get("aiDir") or {}
    pref = str(ai_dir.get("gamble", "")).lower()
    if pref == "skip" or gamble_mood <= 0.02 or npc["gold"] < 250_000:
        return
    tier = npc.get("tier", "regular")
    base_ch = {"casual": 0.14, "regular": 0.10, "whale": 0.12, "scalper": 0.07}.get(tier, 0.10)
    if pref == "high":
        base_ch = 0.45
    elif pref == "play":
        base_ch = 0.25
    if rng.random() >= min(0.75, base_ch * max(0.01, min(3.0, gamble_mood))):
        return

    # 依身家挑合理賭注，絕不賭光水錢
    max_bet = int(npc["gold"] * (0.12 if pref == "high" else 0.05))
    cands = [b for b in DICE_BETS_NPC if b <= max_bet]
    if not cands:
        return
    bet = cands[-1] if (pref == "high" and rng.random() < 0.65) else rng.choice(cands)
    if npc["gold"] < bet + 100_000:
        return

    npc["gold"] -= bet
    if rng.random() < 0.52:
        # 骰子莊家（game.js：3顆骰子；大/小賠1倍、豹子通吃；單點出現幾顆賠幾倍）
        dice = [rng.randint(1, 6) for _ in range(3)]
        d_sum = sum(dice)
        triple = dice[0] == dice[1] == dice[2]
        if rng.random() < 0.80:
            pick = rng.choice(["big", "small"])
            win_back = (bet * 2) if (not triple and ((pick == "big") == (d_sum >= 11))) else 0
            label = "大" if pick == "big" else "小"
        else:
            pick_n = rng.randint(1, 6)
            cnt_n = sum(1 for x in dice if x == pick_n)
            win_back = bet * (1 + cnt_n) if cnt_n > 0 else 0
            label = f"單點{pick_n}"
        npc["gold"] = min(TIER_GOLD_CAP[tier], npc["gold"] + win_back)
        net = win_back - bet
        npc["gambleNet"] = int(npc.get("gambleNet", 0)) + net
        if abs(net) >= 2_000_000:
            if net > 0:
                ticker.append(f"🎲【奇岩賭坊】「{npc['name']}」擲骰押{label}（{dice[0]}+{dice[1]}+{dice[2]}）淨賺 {net:,} 金幣！")
            else:
                ticker.append(f"🎲【賭場風雲】「{npc['name']}」骰子押{label}失手，慘輸 {-net:,} 金幣！")
        if net > 0:
            new_events.append(f"去骰子莊家押{label}贏了 {net:,} 金幣！")
        else:
            new_events.append(f"去骰子莊家押{label}輸了 {-net:,} 金幣！")
    else:
        # 賽西賽狗場（game.js：10選5＋天氣＋狀態＋臨場狀況＋90% RTP 賠率）
        runners = rng.sample(DOG_FIELD, 5)
        w_names = [w for w in DOG_WEATHER]
        wea = rng.choices(w_names, weights=[w[3] for w in w_names], k=1)[0]
        forms = [rng.choices([1, 0, -1], weights=[0.30, 0.45, 0.25], k=1)[0] for _ in range(5)]
        # 依基本實力估算賠率（與 game.js 同一尺度）
        sum_b = sum(d[1] for d in runners)
        odds = [min(20.0, max(1.3, round(0.9 / max(0.05, (d[1] / sum_b) ** 2.2 * 2.5) * 10) / 10)) for d in runners]
        # 聰明賭客讀天氣＋狀態
        if tier in ("whale", "regular") and rng.random() < 0.70:
            scores = [
                d[1] * (1.0 + (0.05 * wea[2] if wea[1] and d[2] == wea[1] else (-0.05 * wea[2] if wea[1] and d[3] == wea[1] else 0.0)) + forms[i] * 0.02)
                for i, d in enumerate(runners)
            ]
            pick_idx = max(range(5), key=lambda i: scores[i] + rng.uniform(-0.04, 0.04))
        else:
            pick_idx = rng.randrange(5)

        effs = []
        for i, d in enumerate(runners):
            wf = (0.05 * wea[2] if wea[1] and d[2] == wea[1] else (-0.05 * wea[2] if wea[1] and d[3] == wea[1] else 0.0))
            ev_mul = (0.93 if rng.random() < 0.12 else 1.0) * (0.92 if rng.random() < 0.10 else 1.0) * (1.07 if rng.random() < 0.12 else 1.0)
            effs.append(d[1] * (1.0 + wf + forms[i] * 0.02) * math.exp(0.22 * rng.gauss(0.0, 1.0)) * ev_mul)
        win_idx = max(range(5), key=lambda i: effs[i])
        win_back = int(bet * odds[pick_idx]) if win_idx == pick_idx else 0
        npc["gold"] = min(TIER_GOLD_CAP[tier], npc["gold"] + win_back)
        net = win_back - bet
        npc["gambleNet"] = int(npc.get("gambleNet", 0)) + net
        dog_nm = runners[pick_idx][0]
        if abs(net) >= 2_000_000:
            if net > 0:
                ticker.append(f"🐕【賽西賽狗場】「{npc['name']}」看準{wea[0]}相中【{dog_nm}】({odds[pick_idx]:.1f}倍) 爆贏 {net:,} 金幣！")
            else:
                ticker.append(f"🐕【賽狗翻車】「{npc['name']}」重注押【{dog_nm}】落馬，賠掉 {-net:,} 金幣！")
        if net > 0:
            new_events.append(f"賽狗押中「{dog_nm}」({odds[pick_idx]:.1f}倍) 贏得 {net:,} 金幣！")
        else:
            new_events.append(f"賽狗押「{dog_nm}」({odds[pick_idx]:.1f}倍) 落敗，輸了 {-net:,} 金幣！")


def survival_prob(eff_power: float, req: float) -> float:
    """硬核真實通關機率曲線：實力相當約 58%，嚴重越級或戰力不足低至 0.5%"""
    ratio = eff_power / max(6.0, req)
    z = 4.6 * (ratio - 1.0) + 0.32
    return max(0.005, min(0.97, 1.0 / (1.0 + math.exp(-z))))


def _npc_build_sig(npc: dict[str, Any], diff_idx: int, doll_id: str, carry_revive: bool, db: GameDatabase | None = None) -> str:
    eq = npc.get("eq") or {}
    wpn = eq.get("weapon") or {}
    eq_sum = sum(int(v.get("ench") or 0) for v in eq.values()) // 3
    upg_sum = sum(ensure_npc_upg(npc).values()) // 4
    tal_used = tal_summary(npc)["used"] // 5
    card_t = (npc.get("card") or {}).get("tier", "white")
    coll_b = npc_coll_summary(npc, db)["d"] if db is not None else (len(npc.get("collSeen") or []) // 10)
    cb_n = int((npc.get("cardCodex") or {}).get("bonus") or 0) // 3
    return (
        f"{int(npc.get('lv', 1)) // 5}|{wpn.get('id', 0)}+{int(wpn.get('ench', 0)) // 2}"
        f"|{len(eq)}:{eq_sum}|{card_t}:{cb_n}|{upg_sum}|{tal_used}|{coll_b}|{1 if doll_id else 0}|{diff_idx}|{1 if carry_revive else 0}"
    )


def _can_reuse_headless_cache(
    npc: dict[str, Any],
    seg: dict[str, Any],
    diff: dict[str, Any],
    doll_id: str,
    carry_revive: bool,
    db: GameDatabase,
    rng: random.Random,
    tac_sig: str = "",
) -> tuple[str, str, float, dict[str, Any] | None]:
    c_key = f"{seg['label']}|{int(diff['idx'])}"
    sig = _npc_build_sig(npc, int(diff["idx"]), doll_id, carry_revive, db)
    cur_pwr = round(npc_combat_power(npc, db), 2)
    ent = (npc.get("simCache") or {}).get(c_key)
    if not isinstance(ent, dict):
        return c_key, sig, cur_pwr, None
    tpl = ent.get("tpl")
    if not isinstance(tpl, dict) or tpl.get("why") != "win":
        return c_key, sig, cur_pwr, None
    # 若上次通關有帶娃娃、這次沒帶娃娃，必須重跑實戰確認
    if int(ent.get("doll", 0)) > (1 if doll_id else 0):
        return c_key, sig, cur_pwr, None
    if tac_sig and ent.get("tacSig") != tac_sig:
        return c_key, sig, cur_pwr, None
    ent_pwr = float(ent.get("pwr") or 0.0)
    if ent_pwr > 0:
        # 戰力未暴跌 (>88%，例如沒爆主武) 且未大幅跨階 (<138%) 時可複用該角色本圖實戰模板
        if cur_pwr < ent_pwr * 0.88 or cur_pwr > ent_pwr * 1.38:
            return c_key, sig, cur_pwr, None
    else:
        # 相容舊版尚未記錄 pwr 的快取：需仍有主武且等級不低於當時紀錄
        if not (npc.get("eq") or {}).get("weapon"):
            return c_key, sig, cur_pwr, None
        try:
            old_lv_b = int(str(ent.get("sig", "0")).split("|")[0] or 0)
        except Exception:
            old_lv_b = 0
        if (int(npc.get("lv", 1)) // 5) < old_lv_b:
            return c_key, sig, cur_pwr, None
    recheck_p = 0.28 if npc.get("tier") == "whale" else 0.18
    if rng.random() < recheck_p:
        return c_key, sig, cur_pwr, None
    return c_key, sig, cur_pwr, tpl


STAGE_EXTRA_DROPS_MAPS = frozenset({4301, 19, 20})  # 妖精森林、眠龍洞穴 1F／2F：該圖不會掉元素石／皮革的怪各補 1%（不影響其他地圖同怪）
STAGE_EXTRA_DROPS: tuple[dict[str, Any], ...] = (
    {"item": 40515, "min": 1, "max": 1, "chance": 10000, "noMatk": True},
    {"item": 40405, "min": 1, "max": 1, "chance": 10000},
)


def _monster_drops_for_stage(mon: dict[str, Any], map_id: int) -> list[dict[str, Any]]:
    base = mon.get("drops") or []
    if map_id not in STAGE_EXTRA_DROPS_MAPS:
        return base
    existing = {int(dr["item"]) for dr in base if dr.get("item") is not None}
    extra = [dict(ex) for ex in STAGE_EXTRA_DROPS if int(ex["item"]) not in existing]
    return (list(base) + extra) if extra else base


def _roll_scaled_mob_drops(
    db: GameDatabase,
    rng: random.Random,
    pool: list[int],
    actual_kills: int,
    diff: dict[str, Any],
    st_rec_lv: int,
    *,
    st_map_id: int = 0,
    drop_pause_ids: set[int] | None = None,
    allow_affix: bool = False,
) -> list[tuple[int, int, int, dict[str, str] | None, dict[str, Any] | None]]:
    """依真實擊殺數 × SIM_PLAYER_DR(0.04) 進行等價抽樣（0隻不抽、1隻抽1次、高擊殺封頂16次並以整數必掉+餘數擲骰保留期望值）。"""
    if actual_kills <= 0 or not pool:
        return []
    rolls = min(16, actual_kills)
    kill_scale = SIM_PLAYER_DR * (float(actual_kills) / float(rolls))
    out: list[tuple[int, int, int, dict[str, str] | None, dict[str, Any] | None]] = []
    for _ in range(rolls):
        mon = db.monsters_by_id.get(rng.choice(pool))
        if not mon:
            continue
        for dr in _monster_drops_for_stage(mon, st_map_id):
            iid = int(dr["item"])
            if iid == GOLD_ID or iid in db.no_drop or iid not in db.items or (drop_pause_ids and iid in drop_pause_ids):
                continue
            it = db.items[iid]
            if it.get("lg"):
                continue
            drop_mult = diff["drop"]
            matk_mul = 1.0 if dr.get("noMatk") else db.matk.get(iid, 1.0)
            ch = (int(dr.get("chance", 10000)) * matk_mul * drop_mult) / 1_000_000.0
            eff = ch * kill_scale
            hits = int(eff) + (1 if rng.random() < (eff - int(eff)) else 0)
            if hits <= 0:
                continue
            kind = it.get("kind")
            if kind in ("weapon", "armor"):
                for _h in range(min(hits, 64)):
                    ench = 1 if rng.random() < 0.08 else 0
                    wx_o = None
                    aff = None
                    if kind == "weapon":
                        xr = rng.random()
                        if xr < 0.14:
                            wx_o = wx_roll_py(rng, unid=True)
                        elif st_rec_lv >= 15 and xr < 0.30:
                            wx_o = wx_roll_py(rng)
                    elif allow_affix and st_rec_lv >= 20 and rng.random() < 0.08:
                        aff = rng.choice(AFFIX_POOL)
                    out.append((iid, ench, 1, aff, wx_o))
            else:
                d_min = int(dr.get("min", 1))
                d_max = max(d_min, int(dr.get("max", d_min)))
                if hits <= 64:
                    qty = sum(rng.randint(d_min, d_max) for _h in range(hits))
                else:
                    avg_q = (d_min + d_max) * 0.5
                    qty = max(hits, int(round(hits * avg_q * rng.uniform(0.92, 1.08))))
                out.append((iid, 0, max(1, qty), None, None))
    return out


def _roll_boss_scaled_drops(
    bmon: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    diff: dict[str, Any],
    *,
    st_map_id: int = 0,
    st_tw: int = 0,
    drop_pause_ids: set[int] | None = None,
    allow_affix: bool = False,
    unid_p: float = 0.22,
    rolled_p: float = 0.45,
    affix_p: float = 0.18,
    lg_unid_p: float = 0.45,
) -> tuple[list[tuple[int, int, int, dict[str, str] | None, dict[str, Any] | None]], int | None]:
    """依首領倍率 × SIM_PLAYER_DR(0.04) 骰首領一般掉落與惡夢傲慢傳奇武器（傳奇武器與玩家端同為 1×）。"""
    out: list[tuple[int, int, int, dict[str, str] | None, dict[str, Any] | None]] = []
    for dr in _monster_drops_for_stage(bmon, st_map_id):
        iid = int(dr["item"])
        if iid == GOLD_ID or iid in db.no_drop or iid not in db.items or (drop_pause_ids and iid in drop_pause_ids):
            continue
        it = db.items[iid]
        if it.get("lg"):
            continue
        matk_mul = 1.0 if dr.get("noMatk") else db.matk.get(iid, 1.0)
        ch = (int(dr.get("chance", 10000)) * matk_mul * diff["drop"] * SIM_PLAYER_DR) / 1_000_000.0
        hits = int(ch) + (1 if rng.random() < min(1.0, ch - int(ch)) else 0)
        if hits <= 0:
            continue
        kind = it.get("kind")
        if kind in ("weapon", "armor"):
            for _h in range(min(hits, 16)):
                wx_o = None
                aff = None
                if kind == "weapon":
                    xr = rng.random()
                    wx_o = wx_roll_py(rng, unid=True) if xr < unid_p else (wx_roll_py(rng) if xr < rolled_p else None)
                elif allow_affix and rng.random() < affix_p:
                    aff = rng.choice(AFFIX_POOL)
                out.append((iid, 0, 1, aff, wx_o))
        else:
            d_min = int(dr.get("min", 1))
            d_max = max(d_min, int(dr.get("max", d_min)))
            qty = sum(rng.randint(d_min, d_max) for _h in range(min(hits, 64)))
            out.append((iid, 0, max(1, qty), None, None))
    lg_pick: int | None = None
    if int(diff.get("idx", 1)) == 3 and st_tw >= 1:
        lg_ch = max(0.01, min(0.65, 0.025 + st_tw * 0.015))
        if rng.random() < lg_ch:
            lg_pool = [iid for iid in range(601, 622) if iid in db.items and db.items[iid].get("lg") and iid not in db.no_drop]
            if lg_pool:
                lid = rng.choice(lg_pool)
                wx_lg = wx_roll_py(rng, unid=True) if rng.random() < lg_unid_p else None
                out.append((lid, 0, 1, None, wx_lg))
                lg_pick = lid
    return out, lg_pick


def _replay_headless_from_cache(
    npc: dict[str, Any],
    tpl: dict[str, Any],
    seg: dict[str, Any],
    diff: dict[str, Any],
    doll_id: str,
    db: GameDatabase,
    rng: random.Random,
    retire_lv: int,
    drop_pause_ids: set[int] | None = None,
) -> dict[str, Any]:
    """依據該 NPC 自己最近在同圖同難度實戰通關的紀錄複用數值，省略重複的瀏覽器演算，並以真實 kills/bk × 0.04 等比例生成掉落。"""
    luck = rng.uniform(0.90, 1.10)
    kills = max(0, int(tpl.get("kills", 120) * luck))
    ek = max(0, int(tpl.get("ek", 0) * luck))
    bk = max(0, int(tpl.get("bk", 1)))
    pxp = max(0, int(tpl.get("pxp", 0) * luck))
    gold_g = max(0, int(tpl.get("goldGained", 0) * luck))
    pots_u = max(0, int(round(tpl.get("potsUsed", 0) * rng.uniform(0.85, 1.15))))

    lv_n = int(npc.get("lv", 1))
    exp_n = int(npc.get("exp", 0)) + pxp
    while lv_n < retire_lv and lv_n < len(db.expt):
        need = db.expt[lv_n] - db.expt[lv_n - 1]
        if need <= 0 or exp_n < need:
            break
        exp_n -= need
        lv_n += 1
    if lv_n >= retire_lv:
        exp_n = 0

    drops: list[dict[str, Any]] = []
    floors = seg.get("stages") or []
    active_floors = [st for st in floors if not st.get("nopool") and st.get("pool")]
    if kills > 0 and active_floors:
        n_act = len(active_floors)
        base_fk = kills // n_act
        rem_fk = kills % n_act
        for idx_f, st in enumerate(active_floors):
            fk = base_fk + (1 if idx_f < rem_fk else 0)
            for iid_m, e_m, q_m, _aff_m, wx_m in _roll_scaled_mob_drops(
                db, rng, st["pool"], fk, diff, int(st.get("recLv", 1)),
                st_map_id=int(st.get("mapId", 0)),
                drop_pause_ids=drop_pause_ids, allow_affix=False,
            ):
                drops.append({"id": iid_m, "ench": e_m, "n": q_m, "wx": wx_m})

    boss_stages = [st for st in floors if st.get("bossId") and st["bossId"] in db.monsters_by_id]
    if bk > 0 and boss_stages:
        for bi in range(bk):
            st_b = boss_stages[bi % len(boss_stages)]
            bmon = db.monsters_by_id[st_b["bossId"]]
            b_items, _ = _roll_boss_scaled_drops(
                bmon, db, rng, diff, st_map_id=int(st_b.get("mapId", 0)), st_tw=int(st_b.get("tw", 0)),
                drop_pause_ids=drop_pause_ids, allow_affix=False,
            )
            for iid_b, e_b, q_b, _aff_b, wx_b in b_items:
                drops.append({"id": iid_b, "ench": e_b, "n": q_b, "wx": wx_b})

    return {
        "ok": True,
        "cached": True,
        "why": "win",
        "map": str(tpl.get("map") or ""),
        "floorSplits": tpl.get("floorSplits") or [],
        "sec": max(1, int(tpl.get("sec", 300) * rng.uniform(0.95, 1.05))),
        "dps": max(1, int(tpl.get("dps", 50) * luck)),
        "dodge": max(0, int(tpl.get("dodge", 0) * luck)),
        "kills": kills,
        "ek": ek,
        "bk": bk,
        "pxp": pxp,
        "permLv": lv_n,
        "permExp": exp_n,
        "goldGained": gold_g,
        "potsUsed": pots_u,
        **({"secId": int(tpl["secId"])} if "secId" in tpl else {}),
        **({"hasteUsed": int(tpl["hasteUsed"])} if "hasteUsed" in tpl else {}),
        **({"advHasteUsed": int(tpl["advHasteUsed"])} if "advHasteUsed" in tpl else {}),
        **({"secUsed": int(tpl["secUsed"])} if "secUsed" in tpl else {}),
        **({"blueUsed": int(tpl["blueUsed"])} if "blueUsed" in tpl else {}),
        "reviveUsed": 0,
        "dollUsed": doll_id if (doll_id and int((npc.get("dolls") or {}).get("tok", 0)) > 0) else "",
        "dollTokGained": 0,
        "newDolls": [],
        "talFk": [],
        "drops": drops,
        "topSk": tpl.get("topSk") or [],
        "hurtBy": tpl.get("hurtBy") or [],
    }


# ---- AI 玩家對齊設定：走位等級(2~5)、職業推薦走位(AI_CLASS_REC)、選卡流派(AI_BUILD_PRESETS) 與藥水門檻 ----
AI_BUILD_PRESETS: dict[str, tuple[str, ...]] = {
    "bal": (),
    "swd": ("劍氣", "吸血", "攻速", "劍術"),
    "crt": ("暴擊", "攻速", "傷害", "疾風"),
    "tnk": ("防禦", "減傷", "生命", "回血"),
    "mag": ("範圍", "冷卻", "冰", "火", "電"),
}
AI_PRESET_ZH: dict[str, str] = {
    "bal": "均衡",
    "swd": "劍氣吸血",
    "crt": "暴擊攻速",
    "tnk": "坦度減傷",
    "mag": "法術範圍",
}
AI_PRESET_ALIASES: dict[str, str] = {
    **{k: k for k in AI_BUILD_PRESETS},
    **{v: k for k, v in AI_PRESET_ZH.items()},
}
AI_CLASS_REC: dict[str, dict[str, Any]] = {
    "elf": {
        "moves": ("herd_kite", "orbit_kite"),
        "allowed": ("herd_kite", "orbit_kite"),
        "builds": ("crt", "bal"),
        "kd": (200, 240),
    },
    "mage": {
        "moves": ("herd_kite", "orbit_kite"),
        "allowed": ("herd_kite", "orbit_kite"),
        "builds": ("mag", "tnk"),
        "kd": (195, 235),
    },
    "ill": {
        "moves": ("herd_kite", "orbit_kite"),
        "allowed": ("herd_kite", "orbit_kite"),
        "builds": ("mag", "bal"),
        "kd": (185, 225),
    },
    "knight": {
        "moves": ("orbit_kite", "snipe_ranged"),
        "allowed": ("orbit_kite", "snipe_ranged", "chase"),
        "builds": ("swd", "tnk"),
        "kd": (130, 175),
    },
    "dk": {
        "moves": ("chase", "snipe_ranged"),
        "allowed": ("chase", "snipe_ranged"),
        "builds": ("swd", "crt"),
        "kd": (110, 145),
    },
    "darkelf": {
        "moves": ("snipe_ranged", "chase"),
        "allowed": ("snipe_ranged", "chase"),
        "builds": ("crt", "swd"),
        "kd": (110, 145),
    },
    "royal": {
        "moves": ("herd_kite", "chase"),
        "allowed": ("herd_kite", "chase", "snipe_ranged", "orbit_kite"),
        "builds": ("tnk", "bal"),
        "kd": (145, 190),
    },
}
TIER_AI_LEVEL = {"casual": 2, "scalper": 3, "regular": 4, "whale": 5}
TIER_POT_PCT = {"casual": 70, "scalper": 75, "regular": 80, "whale": 85}
TIER_POT_RANGE = {"casual": (25, 45), "scalper": (45, 70), "regular": (60, 85), "whale": (75, 100)}
POT_TIER_IDS = {"red": 40010, "orange": 40011, "white": 40012}
POT_ID_TO_TIER = {40010: "red", 40011: "orange", 40012: "white"}


def _ai_lv_to_dodge_prio(ai_lv: int) -> int:
    if ai_lv <= 1:
        return 0
    if ai_lv <= 3:
        return 1
    if ai_lv == 4:
        return 2
    return 3


def _normalize_preset_id(raw: Any) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    return AI_PRESET_ALIASES.get(s) or AI_PRESET_ALIASES.get(s.lower())


def _normalize_pot_tier(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    mapping = {
        "auto": "auto", "自動": "auto",
        "red": "red", "40010": "red", "紅": "red", "紅水": "red",
        "orange": "orange", "40011": "orange", "橙": "orange", "橙水": "orange",
        "white": "white", "40012": "white", "白": "white", "白水": "white",
    }
    return mapping.get(s)


def _clamp_npc_mode_for_cls(cls: str, mode: Any) -> str | None:
    spec = AI_CLASS_REC.get(cls) or AI_CLASS_REC["knight"]
    m = str(mode or "").strip()
    if m in spec["allowed"]:
        return m
    if m in ("herd_kite", "orbit_kite", "chase", "snipe_ranged"):
        return spec["moves"][0]
    return None


def sanitize_npc_ai_tactics(npc: dict[str, Any]) -> None:
    """清理不符職業配對的走位模式與越界 AI 戰術欄位（含歷史存檔遷移）。"""
    ai_dir = npc.get("aiDir")
    if not isinstance(ai_dir, dict):
        return
    cls = npc.get("cls", "knight")
    if ai_dir.get("mode"):
        fixed_mode = _clamp_npc_mode_for_cls(cls, ai_dir.get("mode"))
        if fixed_mode:
            ai_dir["mode"] = fixed_mode
        else:
            ai_dir.pop("mode", None)
    if "aiLevel" in ai_dir:
        try:
            ai_dir["aiLevel"] = max(2, min(5, int(round(float(ai_dir["aiLevel"])))))
        except Exception:
            ai_dir.pop("aiLevel", None)
    if "buildPreset" in ai_dir:
        pid = _normalize_preset_id(ai_dir.get("buildPreset"))
        if pid:
            ai_dir["buildPreset"] = pid
        else:
            ai_dir.pop("buildPreset", None)
    if "pots" in ai_dir:
        try:
            ai_dir["pots"] = max(25, min(100, int(round(float(ai_dir["pots"])))))
        except Exception:
            ai_dir.pop("pots", None)
    if "potTier" in ai_dir:
        pt = _normalize_pot_tier(ai_dir.get("potTier"))
        if pt:
            ai_dir["potTier"] = pt
        else:
            ai_dir.pop("potTier", None)
    if "autoPotPct" in ai_dir:
        try:
            ai_dir["autoPotPct"] = max(70, min(90, int(round(float(ai_dir["autoPotPct"])))))
        except Exception:
            ai_dir.pop("autoPotPct", None)


def choose_npc_heal_potion(
    npc: dict[str, Any],
    db: GameDatabase,
    pots: int,
) -> tuple[int, str]:
    """依 NPC 金幣餘額與 aiDir.potTier 決定攜帶紅水(40010)/橙水(40011)/白水(40012)。"""
    gold = max(0, int(npc.get("gold", 0)))
    p_red = db.shop_anchor.get(40010, 555)
    p_ora = db.shop_anchor.get(40011, 3000)
    p_wht = db.shop_anchor.get(40012, 9000)
    pref = _normalize_pot_tier((npc.get("aiDir") or {}).get("potTier")) or "auto"

    if pref == "white":
        if gold >= pots * p_wht:
            return 40012, "white"
        if gold >= pots * p_ora:
            return 40011, "orange"
        return 40010, "red"
    if pref == "orange":
        if gold >= pots * p_ora:
            return 40011, "orange"
        return 40010, "red"
    if pref == "red":
        return 40010, "red"

    if gold >= max(800_000, pots * p_wht * 2):
        return 40012, "white"
    if gold >= max(150_000, pots * p_ora * 2):
        return 40011, "orange"
    return 40010, "red"


def _npc_sec_pot_id(cls: str) -> int:
    return 40068 if cls == "elf" else (40016 if cls in ("mage", "ill") else 40014)


def _vendor_pot_price(db: GameDatabase, iid: int) -> int:
    if iid in BUFF_VENDOR_FALLBACK:
        return int(db.vnpc_shop.get(iid) or db.shop_anchor.get(iid) or BUFF_VENDOR_FALLBACK[iid])
    return int(db.shop_anchor.get(iid) or BUFF_VENDOR_FALLBACK.get(iid, 2000))


def _npc_target_buff_stocks(npc: dict[str, Any], diff_idx: int = 1) -> dict[int, int]:
    """回傳此 NPC 理想自備輔助藥水數量（綠水/強化綠水/專職二段/護盾藍水，各項上限 10 瓶）。"""
    tier = npc.get("tier", "regular")
    cls = npc.get("cls", "knight")
    lv = int(npc.get("lv", 1))
    gold = int(npc.get("gold", 0))
    sec_id = _npc_sec_pot_id(cls)
    targets: dict[int, int] = {40013: 0, 40018: 0, sec_id: 0, 40015: 0}

    # 1) 一段加速綠水 (40013) 與 強化綠水 (40018)
    if tier == "whale":
        targets[40013] = 8 if diff_idx >= 2 else 5
        if lv >= 12 and gold >= 4_000_000:
            targets[40018] = 5 if diff_idx >= 2 else 3
    elif tier == "regular":
        if lv >= 6:
            targets[40013] = 6 if diff_idx >= 2 else 4
        if lv >= 20 and gold >= 8_000_000:
            targets[40018] = 3
    elif tier == "scalper":
        if lv >= 8:
            targets[40013] = 4
        if lv >= 24 and gold >= 12_000_000:
            targets[40018] = 2
    else:
        if lv >= 10:
            targets[40013] = 3

    # 2) 二段加速 (40014 勇水 / 40016 慎水 / 40068 精靈餅乾)
    if tier == "whale" and lv >= 5:
        targets[sec_id] = 8 if diff_idx >= 2 else 5
    elif tier == "regular" and lv >= 12:
        targets[sec_id] = 5 if diff_idx >= 2 else 3
    elif tier == "scalper" and lv >= 14:
        targets[sec_id] = 3
    elif tier == "casual" and lv >= 18:
        targets[sec_id] = 2

    # 3) 護盾藥水 (40015 藍水：法/幻/妖/騎等依護盾技能或高等級補給)
    shield_cls = cls in ("mage", "ill", "elf", "dk", "knight")
    if tier == "whale" and lv >= 8:
        targets[40015] = 6 if shield_cls else 3
    elif tier == "regular" and lv >= 14 and shield_cls:
        targets[40015] = 4 if diff_idx >= 2 else 2
    elif tier in ("scalper", "casual") and lv >= 20 and shield_cls:
        targets[40015] = 2

    bag = npc.get("bag") or {}
    for pid in list(targets.keys()):
        targets[pid] = max(min(BUFF_POTION_MAX_CARRY, int(bag.get(f"{pid}:0:", 0) or 0)), min(BUFF_POTION_MAX_CARRY, targets[pid]))
    return targets


def _consume_bag_or_gold_detail(
    npc: dict[str, Any], iid: int, used: int, unit_gold: int
) -> tuple[int, int, int]:
    """優先扣除背包內的藥水庫存，回傳 (扣背包瓶數, 現金補足瓶數, 現金扣款)。"""
    if used <= 0:
        return 0, 0, 0
    bag = npc.setdefault("bag", {})
    key = f"{iid}:0:"
    have = int(bag.get(key, 0) or 0)
    from_bag = min(have, used)
    if from_bag > 0:
        bag[key] = have - from_bag
        if bag[key] <= 0:
            del bag[key]
    shortfall = used - from_bag
    return from_bag, shortfall, shortfall * max(0, int(unit_gold))


def _consume_bag_or_gold(
    npc: dict[str, Any], iid: int, used: int, unit_gold: int
) -> int:
    """優先扣除背包內的藥水庫存，不足的部分才以 NPC 商店單價扣金幣。"""
    return _consume_bag_or_gold_detail(npc, iid, used, unit_gold)[2]


def build_headless_match_cfg(
    npc: dict[str, Any],
    seg: dict[str, Any],
    diff: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    doll_id: str = "",
    carry_revive: bool = False,
) -> dict[str, Any]:
    tier = npc["tier"]
    cls = npc["cls"]
    lv = int(npc.get("lv", 1))
    d_idx = int(diff.get("idx", 1))
    ai_dir = npc.get("aiDir") or {}
    cls_rec = AI_CLASS_REC.get(cls) or AI_CLASS_REC["knight"]

    # 1) 走位等級：引用 AI 玩家等級 2~5（可由 LLM aiDir.aiLevel 覆蓋）
    ai_level = TIER_AI_LEVEL.get(tier, 3)
    if isinstance(ai_dir.get("aiLevel"), (int, float)):
        ai_level = max(2, min(5, int(round(float(ai_dir["aiLevel"])))))
    dodge_prio = _ai_lv_to_dodge_prio(ai_level)

    # 2) 職業走位配對：引用 AI_CLASS_REC（嚴禁遠程職走切後排／貼臉）
    mode_cand = _clamp_npc_mode_for_cls(cls, ai_dir.get("mode"))
    if mode_cand:
        mode = mode_cand
    elif cls == "royal" and lv < 12:
        mode = "chase"
    else:
        mode = rng.choice(cls_rec["moves"])

    kd_lo, kd_hi = cls_rec["kd"]
    if isinstance(ai_dir.get("kiteDist"), (int, float)):
        kite_dist = max(80, min(260, int(ai_dir["kiteDist"])))
    else:
        kite_dist = rng.randint(kd_lo, kd_hi)

    # 3) 選卡流派：完全比照 AI 玩家 (pickNoise=0 + AI_BUILD_PRESETS + aiScoreCard/reroll)
    preset_id = _normalize_preset_id(ai_dir.get("buildPreset"))
    if not preset_id:
        builds = cls_rec["builds"]
        preset_id = builds[0] if (tier in ("whale", "regular") or rng.random() < 0.78) else builds[-1]
    focus_tags = list(AI_BUILD_PRESETS.get(preset_id, ()))
    pick_noise = 0

    # 4) 補血藥水：25~100 瓶、依金錢選紅/橙/白水、喝水線 70~90%
    p_lo, p_hi = TIER_POT_RANGE.get(tier, (45, 75))
    if isinstance(ai_dir.get("pots"), (int, float)):
        pots = max(25, min(100, int(round(float(ai_dir["pots"])))))
    else:
        pots = max(25, min(100, rng.randint(p_lo, p_hi) + (15 if d_idx >= 2 else 0)))

    pot_id, _pot_tier = choose_npc_heal_potion(npc, db, pots)

    if isinstance(ai_dir.get("autoPotPct"), (int, float)):
        pot_pct = max(70, min(90, int(round(float(ai_dir["autoPotPct"])))))
    else:
        pot_pct = max(70, min(90, TIER_POT_PCT.get(tier, 75) + (5 if d_idx >= 2 else 0)))

    # 5) 輔助藥水：根據背包優先多帶，各品項最多 10 瓶（含強化綠水 40018 與藍水 40015），金幣足夠才向村莊 NPC 補齊
    sec_id = _npc_sec_pot_id(cls)
    targets = _npc_target_buff_stocks(npc, d_idx)
    bag = npc.get("bag") or {}
    gold_avail = max(0, int(npc.get("gold", 0)))

    def _plan_buff(pid: int) -> int:
        in_bag = min(BUFF_POTION_MAX_CARRY, int(bag.get(f"{pid}:0:", 0) or 0))
        want_t = min(BUFF_POTION_MAX_CARRY, int(targets.get(pid, 0)))
        if want_t <= in_bag:
            return in_bag
        need_buy = want_t - in_bag
        vp = _vendor_pot_price(db, pid)
        afford = min(need_buy, gold_avail // max(1, vp)) if vp > 0 else need_buy
        return min(BUFF_POTION_MAX_CARRY, in_bag + max(0, afford))

    haste_cnt = _plan_buff(40013)
    adv_haste_cnt = _plan_buff(40018)
    sec_cnt = _plan_buff(sec_id)
    blue_cnt = _plan_buff(40015)

    tal = npc.get("tal") or {"n": {}, "fk": []}
    dolls = npc.get("dolls") or {"own": [], "tok": 0}
    coll_seen = npc.get("collSeen") if isinstance(npc.get("collSeen"), list) else []
    card_codex = npc.get("cardCodex") if isinstance(npc.get("cardCodex"), dict) else {"bonus": 0}
    stages = seg.get("stages") or []
    s_map = stages[0]["mapId"] if stages else 0
    e_map = stages[-1]["mapId"] if stages else 0
    return {
        "cls": cls,
        "name": npc["name"],
        "lv": lv,
        "exp": int(npc.get("exp", 0)),
        "stats": npc.get("stats") or {},
        "upg": ensure_npc_upg(npc),
        "collOn": True,
        "collSeen": coll_seen,
        "cardCodex": card_codex,
        "eq": npc.get("eq") or {},
        "mcards": npc.get("mcards") or {},
        "tal": {"n": tal.get("n") or {}, "fk": tal.get("fk") or []},
        "ownDolls": dolls.get("own") or [],
        "dollTok": int(dolls.get("tok", 0)),
        "doll": doll_id,
        "reviveScrolls": 1 if carry_revive else 0,
        "label": seg["label"],
        "sMapId": s_map,
        "eMapId": e_map,
        "diff": d_idx,
        "potId": pot_id,
        "pots": pots,
        "haste": haste_cnt,
        "advHaste": adv_haste_cnt,
        "sec": sec_cnt,
        "blue": blue_cnt,
        "useHaste": haste_cnt > 0 or adv_haste_cnt > 0,
        "useSecond": sec_cnt > 0,
        "_tacSig": f"{mode}|{ai_level}|{preset_id}|{pot_id}|{pot_pct}|b{1 if haste_cnt else 0}{1 if adv_haste_cnt else 0}{1 if sec_cnt else 0}{1 if blue_cnt else 0}",
        "tactic": {
            "mode": mode,
            "kiteDist": kite_dist,
            "aiLevel": ai_level,
            "dodgePriority": dodge_prio,
            "autoUlt": "smart",
            "autoPotPct": pot_pct,
            "pickNoise": pick_noise,
            "focusTags": focus_tags,
            "allowForm": True,
        },
    }


def _apply_headless_run_result(
    npc: dict[str, Any],
    hres: dict[str, Any],
    mcfg: dict[str, Any],
    seg: dict[str, Any],
    diff: dict[str, Any],
    doll_id: str,
    prof: dict[str, float],
    db: GameDatabase,
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    clog: list[dict[str, Any]],
    tick_id: int,
    retire_lv: int,
    drop_pause_ids: set[int] | None = None,
) -> dict[str, float]:
    """套用單場 headless 實戰結算至 NPC 狀態並回傳更新後的戰鬥體質。"""
    tier = npc["tier"]
    cls = npc["cls"]
    if not hres.get("ok"):
        print(f"[WARN] headless 戰局失敗({npc['name']} / {seg['label']}): {hres.get('error')}", file=sys.stderr)
        return prof
    if hres.get("diff") is not None:
        try:
            _hd_i = int(hres["diff"])
            if 0 <= _hd_i < len(db.diffs):
                diff = db.diffs[_hd_i]
        except Exception:
            pass

    wiped = hres.get("why") != "win"
    if wiped:
        stop_reason = "超時(未擊殺首領)" if hres.get("why") == "timeout" else (hres.get("lastHit") or "戰敗")
    else:
        stop_reason = None
    run_kills_acc = int(hres.get("kills", 0))
    npc["kills"] = npc.get("kills", 0) + run_kills_acc
    run_exp_acc = int(hres.get("pxp", 0))

    prev_lv = int(npc["lv"])
    new_lv = max(prev_lv, min(retire_lv, int(hres.get("permLv", prev_lv))))
    npc["lv"] = new_lv
    npc["exp"] = 0 if new_lv >= retire_lv else int(hres.get("permExp", npc.get("exp", 0)))
    if new_lv > prev_lv:
        new_events.append(f"實戰升上 Lv.{new_lv}！")
    if prev_lv < retire_lv <= new_lv:
        ticker.append(f"🎉【滿級賀電】{CLS_ZH[cls]}「{npc['name']}」在{seg['label']}達成 Lv.{retire_lv}！")

    # 同步天賦首領首殺與升級天賦點數
    tal_obj = ensure_npc_tal(npc, rng)
    for _mid in hres.get("talFk") or []:
        _mi = int(_mid)
        if _mi not in tal_obj["fk"]:
            tal_obj["fk"].append(_mi)
    allocate_npc_talents(npc, rng)

    # 同步魔法娃娃掉落與召喚符消耗/取得
    doll_obj = ensure_npc_dolls(npc)
    if hres.get("dollUsed"):
        doll_obj["tok"] = max(0, doll_obj["tok"] - 1)
    tok_gain = max(0, int(hres.get("dollTokGained", 0)))
    if tok_gain > 0:
        doll_obj["tok"] += tok_gain
    for _did in hres.get("newDolls") or []:
        _ds = str(_did)
        if _ds not in doll_obj["own"]:
            doll_obj["own"].append(_ds)
            _dnm = (db.dolls.get(_ds) or {}).get("name") or f"魔法娃娃#{_ds}"
            new_events.append(f"打王掉落【{_dnm}】！")
            ticker.append(f"🧸【實戰娃娃】「{npc['name']}」擊敗首領獲得【{_dnm}】！")

    # 消耗已觸發的復活卷軸 (40089)
    rev_used = int(hres.get("reviveUsed", 0))
    if rev_used > 0:
        rev_k = "40089:0:"
        if npc.get("bag", {}).get(rev_k, 0) > 0:
            npc["bag"][rev_k] -= 1
            if npc["bag"][rev_k] <= 0:
                del npc["bag"][rev_k]

    cur_lf, lf_gold_mul, sc_gold_mul, tot_gold_mul, pot_free = _npc_combat_gold_factors(npc)
    pot_id = int(mcfg.get("potId") or 40010)
    pot_p = db.shop_anchor.get(pot_id, 555 if pot_id == 40010 else 3000 if pot_id == 40011 else 9000)
    pots_used = max(0, int(hres.get("potsUsed", 0)))
    sec_id = int(hres.get("secId") or _npc_sec_pot_id(cls))
    haste_used = max(0, int(hres["hasteUsed"]) if "hasteUsed" in hres else (1 if mcfg.get("haste", 0) > 0 or mcfg.get("useHaste") else 0))
    adv_haste_used = max(0, int(hres.get("advHasteUsed", 0)))
    sec_used = max(0, int(hres["secUsed"]) if "secUsed" in hres else (1 if mcfg.get("sec", 0) > 0 or mcfg.get("useSecond") else 0))
    blue_used = max(0, int(hres.get("blueUsed", 0)))
    if hres.get("cached"):
        haste_used = min(haste_used, max(0, int(mcfg.get("haste", 0) or 0)))
        adv_haste_used = min(adv_haste_used, max(0, int(mcfg.get("advHaste", 0) or 0)))
        sec_used = min(sec_used, max(0, int(mcfg.get("sec", 0) or 0)))
        blue_used = min(blue_used, max(0, int(mcfg.get("blue", 0) or 0)))

    buff_det: list[dict[str, int]] = []
    if pot_free:
        pot_cost = 0
        heal_bag, heal_cash, heal_cost = 0, 0, 0
        for _pid, _cnt in ((40013, haste_used), (40018, adv_haste_used), (sec_id, sec_used), (40015, blue_used)):
            if _cnt > 0:
                buff_det.append({"id": _pid, "u": _cnt, "b": 0, "c": 0, "g": 0})
    else:
        heal_bag, heal_cash, heal_cost = _consume_bag_or_gold_detail(npc, pot_id, pots_used, pot_p)
        pot_cost = heal_cost
        for _pid, _cnt in ((40013, haste_used), (40018, adv_haste_used), (sec_id, sec_used), (40015, blue_used)):
            if _cnt > 0:
                _b_b, _b_c, _b_g = _consume_bag_or_gold_detail(npc, _pid, _cnt, _vendor_pot_price(db, _pid))
                pot_cost += _b_g
                buff_det.append({"id": _pid, "u": _cnt, "b": _b_b, "c": _b_c, "g": _b_g})
    pot_det: dict[str, Any] = {"pid": pot_id, "b": heal_bag, "c": heal_cash, "g": heal_cost}
    if buff_det:
        pot_det["bf"] = buff_det
    adj_gold_gained = int(round(max(0, int(hres.get("goldGained", 0))) * tot_gold_mul))
    run_gold_acc = adj_gold_gained - pot_cost
    npc["gold"] = max(0, min(TIER_GOLD_CAP[tier], npc["gold"] + run_gold_acc))
    npc["lawful"] = _update_npc_lawful(cur_lf, wiped, run_kills_acc)

    run_drops: dict[tuple[int, int], int] = {}
    for dr_it in hres.get("drops") or []:
        iid_l = int(dr_it.get("id", 0))
        e_l = int(dr_it.get("ench", 0))
        q_l = max(1, int(dr_it.get("n", 1)))
        wx_l = dr_it.get("wx") if isinstance(dr_it.get("wx"), dict) else None
        if iid_l not in db.items or (drop_pause_ids and iid_l in drop_pause_ids):
            continue
        self_bag_add(npc, iid_l, e_l, q_l, None, wx_l)
        run_drops[(iid_l, e_l)] = run_drops.get((iid_l, e_l), 0) + q_l
        it_d = db.items[iid_l]
        if it_d.get("lg"):
            new_events.append(f"實戰獲得傳奇武器【{it_d['name']}】！")
            ticker.append(f"🔥【實戰傳奇】「{npc['name']}」在{diff['name']}{seg['label']}喜獲【{it_d['name']}】！")
        elif db.market_base.get(iid_l, 0) >= 250_000:
            ticker.append(f"💎【實戰掉寶】「{npc['name']}」在{diff['name']}{seg['label']}打到【{it_d['name']}】！")

    first_pool = seg["stages"][0]["pool"] if seg.get("stages") else []
    first_rec = seg["stages"][0]["recLv"] if seg.get("stages") else 9
    roll_npc_mcard_drops(npc, db, rng, first_pool, run_kills_acc, rec_lv=first_rec)

    dq_progress(npc, "k", run_kills_acc, tick_id, db, rng, new_events)
    dq_progress(npc, "el", int(hres.get("ek", 0)), tick_id, db, rng, new_events)
    dq_progress(npc, "b", int(hres.get("bk", 0)), tick_id, db, rng, new_events)
    dq_progress(npc, "g", max(0, adj_gold_gained), tick_id, db, rng, new_events)

    sorted_drops = sorted(
        run_drops.items(),
        key=lambda kv: db.market_base.get(kv[0][0], 0) * kv[1],
        reverse=True,
    )[:12]
    clog.append({
        "t": tick_id,
        "lv": npc["lv"],
        "mode": "cached" if hres.get("cached") else "headless",
        "seg": seg["label"],
        "map": str(hres.get("map") or ""),
        "flSplits": hres.get("floorSplits") or [],
        "diff": diff["name"],
        "card": npc["card"]["zh"],
        "aoe": round(prof["aoe_cap"], 2),
        "sec": int(hres.get("sec", 0)),
        "dps": int(hres.get("dps", 0)),
        "dodge": int(hres.get("dodge", 0)),
        "pots": pots_used,
        "potsCap": int(mcfg.get("pots", 0)),
        "potDet": pot_det,
        "topSk": hres.get("topSk") or [],
        "hurtBy": hres.get("hurtBy") or [],
        "doll": (db.dolls.get(doll_id) or {}).get("name", "") if hres.get("dollUsed") else "",
        "rev": bool(rev_used),
        "win": not wiped,
        "stop": stop_reason,
        "k": run_kills_acc,
        "exp": run_exp_acc,
        "g": run_gold_acc,
        "lfMul": round(lf_gold_mul, 2),
        **({"scMul": 2} if sc_gold_mul > 1.0 else {}),
        **({"potFree": True} if pot_free else ({"potCost": pot_cost} if pot_cost > 0 else {})),
        "dr": [
            {"id": iid_r, "nm": db.items.get(iid_r, {}).get("name", f"#{iid_r}"), "e": e_r, "n": q_r}
            for (iid_r, e_r), q_r in sorted_drops
        ],
    })
    fail_fl_txt = f"({hres['map']})" if hres.get("map") and str(hres.get("map")) != str(seg["label"]) else ""
    if wiped and (diff["idx"] >= 2 or first_rec >= 25):
        new_events.append(f"挑戰{diff['name']}【{seg['label']}】{fail_fl_txt}遭{stop_reason}擊倒")
    elif not wiped and (hres.get("bk", 0) > 0):
        new_events.append(f"實戰通關{diff['name']}「{seg['label']}」（秒傷 {hres.get('dps', 0):,}）")
    if not hres.get("cached") and mcfg.get("_cacheKey"):
        c_key = str(mcfg["_cacheKey"])
        c_sig = str(mcfg.get("_cacheSig") or "")
        c_pwr = float(mcfg.get("_cachePwr") or round(npc_combat_power(npc, db), 2))
        sim_cache = npc.setdefault("simCache", {})
        if not wiped and rev_used == 0 and c_sig:
            prev_ent = sim_cache.get(c_key) if isinstance(sim_cache.get(c_key), dict) else {}
            prev_streak = int(prev_ent.get("streak", 0)) + 1
            sim_cache[c_key] = {
                "sig": c_sig,
                "tacSig": str(mcfg.get("_tacSig") or ""),
                "pwr": c_pwr,
                "doll": 1 if doll_id else 0,
                "streak": prev_streak,
                "t": tick_id,
                "tpl": {
                    "why": "win",
                    "map": str(hres.get("map") or ""),
                    "floorSplits": hres.get("floorSplits") or [],
                    "sec": int(hres.get("sec", 0)),
                    "dps": int(hres.get("dps", 0)),
                    "dodge": int(hres.get("dodge", 0)),
                    "kills": run_kills_acc,
                    "ek": int(hres.get("ek", 0)),
                    "bk": int(hres.get("bk", 0)),
                    "pxp": run_exp_acc,
                    "goldGained": max(0, int(hres.get("goldGained", 0))),
                    "potsUsed": pots_used,
                    "secId": sec_id,
                    "hasteUsed": haste_used,
                    "advHasteUsed": adv_haste_used,
                    "secUsed": sec_used,
                    "blueUsed": blue_used,
                    "topSk": hres.get("topSk") or [],
                    "hurtBy": hres.get("hurtBy") or [],
                },
            }
            if len(sim_cache) > 12:
                oldest_k = min(sim_cache.keys(), key=lambda k: int((sim_cache[k] or {}).get("t", 0)))
                sim_cache.pop(oldest_k, None)
        else:
            sim_cache.pop(c_key, None)

    old_ct = npc["card"]["tier"]
    maybe_upgrade_npc_card(npc, rng, boost=(1.45 if not wiped else 0.65))
    ensure_npc_card_codex(npc)
    if npc["card"]["tier"] != old_ct:
        prof = npc_combat_profile(npc, db)
        new_events.append(f"抽到新變身卡【{npc['card']['zh']}·{npc['card']['name']}】！")
    return prof


_TICKER_RE_TRADE = re.compile(r"【市集成交】|【怪卡成交】|【雲端市集】|【雲端收購】|【總監復刻】|【經典復刻】|【總監下架】")
_TICKER_RE_COMBAT = re.compile(r"【實戰傳奇】|【惡夢傳奇】|【實戰掉寶】|【打王掉寶】|【實戰娃娃】|【屠龍捷報】|【滿級賀電】|【挑戰失利】|【怪物金卡】|【傳承交棒】")
_TICKER_RE_CRAFT = re.compile(r"【巧手鍛造】|【防具神話】|【化為光影】|【商人加工】|【加工成灰】|【武器強化】|【神兵現世】|【基礎鍛鍊】|強化成功|武器神話")
_TICKER_RE_GAMBLE = re.compile(r"【奇岩賭坊】|【賭場風雲】|【賽西賽狗場】|【賽狗翻車】|【商會豪賭】|【豪賭成灰】|【商會鉅虧】")


def _classify_ticker_cat(txt: str) -> str:
    s = str(txt or "")
    if _TICKER_RE_TRADE.search(s):
        return "trade"
    if _TICKER_RE_COMBAT.search(s):
        return "combat"
    if _TICKER_RE_CRAFT.search(s):
        return "craft"
    if _TICKER_RE_GAMBLE.search(s):
        return "gamble"
    return "news"


_TICKER_HAS_TICK_RE = re.compile(r"^#\d+\s+")


def _prefix_ticker_tick(ticker: list[str], start_idx: int, tick_id: int) -> None:
    """為本次新產生的世界快報自動加上 `#<tick> ` 前綴。"""
    if tick_id <= 0:
        return
    for idx in range(max(0, start_idx), len(ticker)):
        s = str(ticker[idx] or "").strip()
        if s and not _TICKER_HAS_TICK_RE.match(s):
            ticker[idx] = f"#{tick_id} {s}"


def _trim_ticker_per_cat(ticker: list[str], per_cat: int = 20) -> list[str]:
    """每個分類各自保留最新 per_cat (預設 20) 則（雲端 AI 快報另保底最多 per_cat 則），維持舊→新順序。"""
    cat_cnt: dict[str, int] = {"trade": 0, "combat": 0, "craft": 0, "gamble": 0, "news": 0}
    cloud_cnt = 0
    kept_rev: list[str] = []
    for line in reversed(ticker):
        s = str(line or "").strip()
        if not s:
            continue
        cat = _classify_ticker_cat(s)
        is_cloud = ("【雲端市集】" in s) or ("【雲端收購】" in s)
        if is_cloud:
            if cloud_cnt < per_cat:
                cloud_cnt += 1
                kept_rev.append(s)
        elif cat_cnt[cat] < per_cat:
            cat_cnt[cat] += 1
            kept_rev.append(s)
    kept_rev.reverse()
    return kept_rev


def simulate_tick(
    state: dict[str, Any],
    db: GameDatabase,
    rng: random.Random,
    args: argparse.Namespace,
    allow_live_event: bool = False,
    combat_engine: Any = None,
    allow_retire: bool = True,
) -> dict[str, Any]:
    state["tick"] = state.get("tick", 0) + 1
    tick_id = state["tick"]
    npcs: list[dict[str, Any]] = state["npcs"]
    market: dict[str, int] = state.setdefault("market", {})
    ticker: list[str] = state.setdefault("ticker", [])
    tk_start = len(ticker)
    retired_total = state.get("retiredCount", 0)
    retired_by_tier = state.setdefault("retiredByTier", {t: 0 for t in TIER_COUNTS})

    # --- 00. 清理不合法停產項目、檢查 12-tick 停產到期，以及底層素材 36t 停掉／寶石清倉／武防卷 12t 加強衝 ---
    _sanitize_purged_shop_ids(state, db)
    _expire_purged_shop_ids(state, db, tick_id, ticker)
    active_drop_pause_ids = _manage_drop_pauses(state, db, npcs, market, tick_id, ticker)
    weapon_surge_on, armor_surge_on = _manage_scroll_surges(state, db, market, tick_id, ticker)

    # --- 0. 每日市場事件卡（每 24 ticks 換 1 張：20 張主軸卡）；台美股與台北天氣於即時模式每次皆重抓 ---
    cur_ev = state.get("dailyEvent")
    if not cur_ev or tick_id > int(cur_ev.get("untilTick", 0)):
        ev_new = roll_daily_event(state, rng, tick_id, allow_live=allow_live_event)
        ticker.append(f"{ev_new['title']} {ev_new['desc']}（{ev_new['source']}）")
    elif allow_live_event:
        refresh_daily_event_signals(state)

    # --- 0b. 奇岩商人每 3~5 天鉅額虧損事件（不破產）---
    apply_merchant_loss_event(npcs, state, rng, tick_id, ticker, db=db)

    # 確保所有 70 人都有合理市場基準
    used_names = {n["name"] for n in npcs}

    # --- 1. 推進每名 NPC 1 小時打怪／升級／掉寶／消耗 ---
    next_listing_seq = state.setdefault("nextSeq", 1000)

    retire_lv = max(10, min(50, int(getattr(args, "retire_lv", 50))))
    force_hard_ev = bool((state.get("dailyEvent") or {}).get("forceHard", False))

    npc_ctxs: list[dict[str, Any]] = []
    for idx_npc, npc in enumerate(npcs):
        # 清理若從舊資料集升級時已移除的道具編號，確保改版不相容不崩潰
        for sl in list(npc.get("eq", {}).keys()):
            if npc["eq"][sl].get("id") not in db.items:
                del npc["eq"][sl]
        npc["ageTicks"] = npc.get("ageTicks", 0) + 1
        tier = npc["tier"]
        cls = npc["cls"]
        r_min, r_max = (TIER_HEADLESS_RUNS_PER_DAY if combat_engine is not None else TIER_RUNS_PER_DAY)[tier]
        expected_runs = rng.uniform(r_min, r_max) / 24.0
        n_runs = int(expected_runs) + (1 if rng.random() < (expected_runs % 1.0) else 0)
        if n_runs == 0 and ((npc["ageTicks"] + idx_npc) % 8 == 0 or (combat_engine is not None and npc.get("runs", 0) == 0)):
            n_runs = 1

        new_events: list[str] = []
        if not isinstance(npc.get("card"), dict) or npc["card"].get("tier") not in CARD_TIERS:
            npc["card"] = init_npc_card(tier, npc["lv"], rng)
        npc.pop("pana", None)
        ensure_npc_card_codex(npc)
        ensure_npc_coll(npc, db, rng)
        ensure_npc_mcards(npc, db, rng)
        ensure_npc_tal(npc, rng)
        allocate_npc_talents(npc, rng)
        ensure_npc_dolls(npc)
        mc_exp_mul = 1.0 + npc_mcard_bonuses(npc, db).get("exppct", 0.0) / 100.0
        clog: list[dict[str, Any]] = npc.setdefault("combatLog", [])
        prof = npc_combat_profile(npc, db)
        npc_ctxs.append({
            "npc": npc,
            "tier": tier,
            "cls": cls,
            "n_runs": n_runs,
            "new_events": new_events,
            "mc_exp_mul": mc_exp_mul,
            "clog": clog,
            "prof": prof,
        })

    leather_ckey = f"{LEATHER_ID}:0:"
    leather_total = sum(int((n.get("bag") or {}).get(leather_ckey, 0)) for n in npcs) + sum(
        int(sl.get("n", 1))
        for n in npcs
        for sl in (n.get("shop") or [])
        if "mcard" not in sl and int(sl.get("item", 0)) == LEATHER_ID
    )
    leather_short = _update_leather_farm_active(state, leather_total)
    gold_rank_labels = _rank_gold_farm_segs(npcs, min_samples=8)
    state["goldFarmTop"] = (
        gold_rank_labels[:4]
        if len(gold_rank_labels) >= 4
        else [s["label"] for s in db.segments if s.get("label") in _SCALPER_GOLD_FARM_LABELS][:4]
    )

    if combat_engine is not None:
        max_waves = max((ctx["n_runs"] for ctx in npc_ctxs), default=0)
        for wave_i in range(max_waves):
            real_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, dict[str, Any]]] = []
            cached_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, dict[str, Any], dict[str, Any]]] = []
            for ctx in npc_ctxs:
                if wave_i >= ctx["n_runs"]:
                    continue
                npc = ctx["npc"]
                npc["runs"] = npc.get("runs", 0) + 1
                seg, diff = choose_segment_and_diff(npc, db, rng, force_hard=force_hard_ev, ai_macro=state.get("aiMacro"), tick_id=tick_id, leather_short=leather_short, gold_rank_labels=gold_rank_labels)
                carry_rev = npc_prepare_revive_scroll(npc, db, rng)
                doll_id = choose_npc_doll(npc, db, diff)
                mcfg = build_headless_match_cfg(npc, seg, diff, db, rng, doll_id=doll_id, carry_revive=carry_rev)
                c_key, c_sig, c_pwr, cached_tpl = _can_reuse_headless_cache(
                    npc, seg, diff, doll_id, carry_rev, db, rng, tac_sig=str(mcfg.get("_tacSig") or "")
                )
                mcfg["_cacheKey"] = c_key
                mcfg["_cacheSig"] = c_sig
                mcfg["_cachePwr"] = c_pwr
                if cached_tpl is not None:
                    hres_c = _replay_headless_from_cache(npc, cached_tpl, seg, diff, doll_id, db, rng, retire_lv, drop_pause_ids=active_drop_pause_ids)
                    cached_jobs.append((ctx, seg, diff, doll_id, mcfg, hres_c))
                else:
                    real_jobs.append((ctx, seg, diff, doll_id, mcfg))
            # 長圖/高難優先排入並行佇列，避免最後才拖著單條長局空等
            real_jobs.sort(
                key=lambda j: (
                    len(j[1].get("stages") or []),
                    int(j[2].get("idx", 0)),
                    max((int(s.get("recLv", 0)) for s in (j[1].get("stages") or [])), default=0),
                ),
                reverse=True,
            )
            if real_jobs:
                mcfgs = [j[4] for j in real_jobs]
                _t_cb0 = time.perf_counter()
                if hasattr(combat_engine, "run_batch"):
                    hres_list = combat_engine.run_batch(mcfgs)
                else:
                    hres_list = [combat_engine.run_match(c) for c in mcfgs]
                _perf = getattr(args, "_perf", None)
                if isinstance(_perf, dict):
                    _perf["combat_sec"] = _perf.get("combat_sec", 0.0) + (time.perf_counter() - _t_cb0)
                    _perf["real_runs"] = _perf.get("real_runs", 0) + len(real_jobs)
                for (ctx, seg, diff, doll_id, mcfg), hres in zip(real_jobs, hres_list):
                    ctx["prof"] = _apply_headless_run_result(
                        ctx["npc"], hres, mcfg, seg, diff, doll_id, ctx["prof"],
                        db, rng, ticker, ctx["new_events"], ctx["clog"], tick_id, retire_lv,
                        drop_pause_ids=active_drop_pause_ids,
                    )
            if cached_jobs:
                _perf = getattr(args, "_perf", None)
                if isinstance(_perf, dict):
                    _perf["cache_hits"] = _perf.get("cache_hits", 0) + len(cached_jobs)
            for ctx, seg, diff, doll_id, mcfg, hres_c in cached_jobs:
                ctx["prof"] = _apply_headless_run_result(
                    ctx["npc"], hres_c, mcfg, seg, diff, doll_id, ctx["prof"],
                    db, rng, ticker, ctx["new_events"], ctx["clog"], tick_id, retire_lv,
                    drop_pause_ids=active_drop_pause_ids,
                )

    shop_supply_map: dict[int, int] = {}
    for _sn in npcs:
        for _sl in _sn.get("shop") or []:
            if "mcard" not in _sl:
                _si = int(_sl.get("item", 0))
                shop_supply_map[_si] = shop_supply_map.get(_si, 0) + int(_sl.get("n", 1))

    for ctx in npc_ctxs:
        npc = ctx["npc"]
        tier = ctx["tier"]
        cls = ctx["cls"]
        n_runs = ctx["n_runs"]
        new_events = ctx["new_events"]
        mc_exp_mul = ctx["mc_exp_mul"]
        clog = ctx["clog"]
        prof = ctx["prof"]
        if combat_engine is None:
            for _ in range(n_runs):
                npc["runs"] = npc.get("runs", 0) + 1
                seg, diff = choose_segment_and_diff(npc, db, rng, force_hard=force_hard_ev, ai_macro=state.get("aiMacro"), tick_id=tick_id, leather_short=leather_short, gold_rank_labels=gold_rank_labels)
                run_luck = rng.uniform(0.76, 1.32)
                floors = seg["stages"]
                if tier == "whale":
                    power_factor = min(2.35, 0.72 + npc["lv"] * 0.038)
                elif tier == "regular":
                    power_factor = min(1.65, 0.52 + npc["lv"] * 0.025)
                elif tier == "scalper":
                    power_factor = min(1.35, 0.45 + npc["lv"] * 0.019)
                else:
                    power_factor = min(1.05, 0.32 + npc["lv"] * 0.014)

                # 單場多關卡時，每層的清怪密度縮放，避免多層圖經驗與道具過度暴衝
                floor_scale = 0.62 if len(floors) >= 3 else 0.78 if len(floors) == 2 else 1.0
                diff_gold_mult = (2.1 if tier == "whale" else 1.9 if tier == "scalper" else 1.5 if tier == "regular" else 1.1) * (
                    0.75 if diff["idx"] == 0 else 1.0 if diff["idx"] == 1 else 1.35 if diff["idx"] == 2 else 1.85
                )

                run_gold_acc = 0
                run_exp_acc = 0
                run_kills_acc = 0
                run_floors: list[dict[str, Any]] = []
                run_drops: dict[tuple[int, int], int] = {}
                stop_reason: str | None = None
                wiped = False

                def _rec_drop(iid_d: int, ench_d: int, qty_d: int) -> None:
                    dk_d = (iid_d, ench_d)
                    run_drops[dk_d] = run_drops.get(dk_d, 0) + qty_d

                cur_lf_run, lf_gold_mul_fl, sc_gold_mul_fl, tot_gold_mul_fl, pot_free_fl = _npc_combat_gold_factors(npc)
                upkeep_paid_fl = 0
                for st in floors:
                    pool = st["pool"]
                    upkeep_fl = 0 if pot_free_fl else (850 + st["recLv"] * (210 if tier == "whale" else 135 if tier == "regular" else 70))

                    if not st.get("nopool") and pool:
                        # 1) 小怪推進與掉落（打不動 clr < 0.08 記 0 隻；先判定生存得出實殺數後再依 kills × SIM_PLAYER_DR 骰掉落）
                        fl_res = eval_floor_combat(prof, st, diff, run_luck)
                        surv_p = fl_res["surv_p"]
                        if fl_res["clr"] < 0.08:
                            kill_eff = 0.0
                            kills = 0
                        else:
                            kill_eff = min(1.05, fl_res["clr"] * 0.90)
                            kills = int(rng.randint(850, 1550) * power_factor * floor_scale * kill_eff)
                        sample_mons = [db.monsters_by_id[rng.choice(pool)] for _ in range(10)]
                        avg_mexp = sum(db.mexp.get(int(m["id"]), 2) for m in sample_mons) / max(1, len(sample_mons))
                        exp_gain = int(kills * avg_mexp * 0.78 * diff["exp"] * mc_exp_mul) if kills > 0 else 0

                        fl_gold = int((rng.randint(3200, 7800) + st["recLv"] * rng.randint(360, 720)) * diff_gold_mult * floor_scale * max(0.0, kill_eff)) if kills > 0 else 0
                        if kills > 0:
                            gold_draws = min(16, kills)
                            gold_scale = SIM_PLAYER_DR * (float(kills) / float(gold_draws))
                            for _rg in range(gold_draws):
                                mon = db.monsters_by_id[rng.choice(pool)]
                                for dr in mon.get("drops", []):
                                    if int(dr["item"]) == GOLD_ID:
                                        ch_g = (int(dr.get("chance", 10000)) * diff["drop"] * gold_scale) / 1_000_000.0
                                        g_hits = int(ch_g) + (1 if rng.random() < (ch_g - int(ch_g)) else 0)
                                        if g_hits > 0:
                                            fl_gold += int(g_hits * rng.randint(int(dr.get("min", 25)), int(dr.get("max", 90))) * 3.5 * diff_gold_mult * floor_scale)
                        if fl_gold > 0:
                            fl_gold = int(round(fl_gold * tot_gold_mul_fl))

                        # 小怪層撐不撐得過檢定（沒撐過就半途翻車：只算翻車前 25% 實殺數，不抽假保底也不重複打折）
                        if kills <= 0 or rng.random() > surv_p:
                            kills_kept = int(kills * 0.25)
                            npc["kills"] = npc.get("kills", 0) + kills_kept
                            run_kills_acc += kills_kept
                            if kills_kept > 0:
                                roll_npc_mcard_drops(npc, db, rng, pool, kills_kept, rec_lv=st["recLv"])
                                for iid_l, e_l, q_l, aff_l, wx_l in _roll_scaled_mob_drops(
                                    db, rng, pool, kills_kept, diff, int(st["recLv"]),
                                    st_map_id=int(st["mapId"]),
                                    drop_pause_ids=active_drop_pause_ids, allow_affix=True,
                                ):
                                    self_bag_add(npc, iid_l, e_l, q_l, aff_l, wx_l)
                                    _rec_drop(iid_l, e_l, q_l)
                            exp_gain = int(exp_gain * 0.30)
                            run_exp_acc += exp_gain
                            fl_gold_net = max(0, int(fl_gold * 0.20) - upkeep_fl)
                            upkeep_paid_fl += min(int(fl_gold * 0.20), upkeep_fl)
                            run_gold_acc += fl_gold_net
                            wiped = True
                            stop_reason = f"{st['name']}·怪潮"
                            run_floors.append({
                                "m": st["name"], "n": round(fl_res["mobs"]), "clr": round(fl_res["clr"], 2),
                                "tk": round(fl_res["tank"], 2), "p": round(surv_p, 2), "ok": False, "bp": None, "bok": None,
                            })
                            if diff["idx"] >= 2 or st["recLv"] >= 30:
                                new_events.append(f"在{diff['name']}【{st['name']}】不敵怪潮飲恨撤退")
                            if npc["lv"] < retire_lv and exp_gain > 0:
                                npc["exp"] += exp_gain
                                while npc["lv"] < retire_lv and npc["exp"] >= (db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]):
                                    npc["exp"] -= db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]
                                    npc["lv"] += 1
                            break

                        # 小怪層過關：全額領取當層小怪掉落
                        npc["kills"] = npc.get("kills", 0) + kills
                        run_kills_acc += kills
                        roll_npc_mcard_drops(npc, db, rng, pool, kills, rec_lv=st["recLv"])
                        for iid_l, e_l, q_l, aff_l, wx_l in _roll_scaled_mob_drops(
                            db, rng, pool, kills, diff, int(st["recLv"]),
                            st_map_id=int(st["mapId"]),
                            drop_pause_ids=active_drop_pause_ids, allow_affix=True,
                        ):
                            self_bag_add(npc, iid_l, e_l, q_l, aff_l, wx_l)
                            _rec_drop(iid_l, e_l, q_l)

                        # 2) 本層首領判定（若有）
                        boss_ok: bool | None = None
                        boss_p_val: float | None = None
                        if st["bossId"]:
                            boss_p = eval_boss_combat(prof, st, diff, run_luck, is_dragon=False)
                            boss_p_val = round(boss_p, 2)
                            if rng.random() < boss_p:
                                boss_ok = True
                                bmon = db.monsters_by_id[st["bossId"]]
                                exp_gain += int(db.bxp.get(st["mapId"], 110) * diff["exp"] * mc_exp_mul)
                                mc_boss_got = roll_npc_mcard_drops(npc, db, rng, None, 0, boss_id=st["bossId"], rec_lv=st["recLv"])
                                for _, mc_nm in mc_boss_got:
                                    new_events.append(f"推倒{bmon['name']}掉落怪物卡【{mc_nm}】！")
                                fl_gold += int(rng.randint(12000, 36000) * diff_gold_mult)
                                _f_chest_mats = [m for m in db.chest_mats if m not in active_drop_pause_ids]
                                if rng.random() < min(0.85, 0.38 * diff["bossrw"] * SIM_PLAYER_DR) and _f_chest_mats:
                                    mat_id = rng.choice(_f_chest_mats)
                                    if mat_id in db.items:
                                        self_bag_add(npc, mat_id, 0, 1, None)
                                        _rec_drop(mat_id, 0, 1)
                                if 84072 not in db.no_drop and rng.random() < 0.014 * diff["bossrw"] * SIM_PLAYER_DR:
                                    self_bag_add(npc, 84072, 0, 1, None)
                                    _rec_drop(84072, 0, 1)
                                b_items, lg_lid = _roll_boss_scaled_drops(
                                    bmon, db, rng, diff, st_map_id=int(st["mapId"]), st_tw=int(st.get("tw", 0)),
                                    drop_pause_ids=active_drop_pause_ids, allow_affix=True,
                                )
                                for iid_b, e_b, q_b, aff_b, wx_b in b_items:
                                    self_bag_add(npc, iid_b, e_b, q_b, aff_b, wx_b)
                                    _rec_drop(iid_b, e_b, q_b)
                                    it_b = db.items[iid_b]
                                    if lg_lid is not None and iid_b == lg_lid:
                                        new_events.append(f"推倒惡夢{bmon['name']}獲得傳奇武器【{it_b['name']}】！")
                                        ticker.append(f"🔥【惡夢傳奇】「{npc['name']}」推倒惡夢{bmon['name']}喜獲傳奇武器【{it_b['name']}】！")
                                    elif db.market_base.get(iid_b, 0) >= 250_000:
                                        ticker.append(f"💎【打王掉寶】「{npc['name']}」推倒{diff['name']}{bmon['name']}喜獲【{it_b['name']}】！")
                            else:
                                # 在該層尾王倒下：小怪成果保留，但該層金幣打折、結束這趟流程
                                boss_ok = False
                                fl_gold_net = max(0, int(fl_gold * 0.75) - upkeep_fl)
                                upkeep_paid_fl += min(int(fl_gold * 0.75), upkeep_fl)
                                run_gold_acc += fl_gold_net
                                run_exp_acc += exp_gain
                                wiped = True
                                stop_reason = f"{st['name']}·首領"
                                run_floors.append({
                                    "m": st["name"], "n": round(fl_res["mobs"]), "clr": round(fl_res["clr"], 2),
                                    "tk": round(fl_res["tank"], 2), "p": round(surv_p, 2), "ok": True, "bp": boss_p_val, "bok": False,
                                })
                                if diff["idx"] >= 2 or st["recLv"] >= 28:
                                    new_events.append(f"挑戰{diff['name']}【{st['name']}】首領失敗")
                                if npc["lv"] < retire_lv:
                                    npc["exp"] += exp_gain
                                    while npc["lv"] < retire_lv and npc["exp"] >= (db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]):
                                        npc["exp"] -= db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]
                                        npc["lv"] += 1
                                break

                        run_floors.append({
                            "m": st["name"], "n": round(fl_res["mobs"]), "clr": round(fl_res["clr"], 2),
                            "tk": round(fl_res["tank"], 2), "p": round(surv_p, 2), "ok": True, "bp": boss_p_val, "bok": boss_ok,
                        })
                        run_gold_acc += fl_gold - upkeep_fl
                        upkeep_paid_fl += upkeep_fl
                        run_exp_acc += exp_gain
                        if npc["lv"] < retire_lv:
                            npc["exp"] += exp_gain
                            while npc["lv"] < retire_lv and npc["exp"] >= (db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]):
                                npc["exp"] -= db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]
                                npc["lv"] += 1
                                new_events.append(f"剛升上 Lv.{npc['lv']}！離頂點又近了一步")
                                if npc["lv"] >= retire_lv:
                                    npc["exp"] = 0
                                    ticker.append(f"🎉【滿級賀電】{CLS_ZH[cls]}「{npc['name']}」在{st['name']}達成 Lv.{retire_lv}！")
                    else:
                        # 3) 純單王終局房（安塔瑞斯 37 / 法利昂 65）
                        bmon = db.monsters_by_id.get(st["bossId"]) if st["bossId"] else None
                        if not bmon:
                            continue
                        dragon_p = eval_boss_combat(prof, st, diff, run_luck, is_dragon=True)
                        if rng.random() < dragon_p:
                            npc["kills"] = npc.get("kills", 0) + 1
                            run_kills_acc += 1
                            exp_gain = int(db.bxp.get(st["mapId"], 500) * diff["exp"] * mc_exp_mul)
                            mc_drg_got = roll_npc_mcard_drops(npc, db, rng, None, 0, boss_id=st["bossId"], rec_lv=st["recLv"], boss_only=True)
                            for _, mc_nm in mc_drg_got:
                                new_events.append(f"斬殺{bmon['name']}取得怪物卡【{mc_nm}】！")
                            run_exp_acc += exp_gain
                            fl_gold = int(round(rng.randint(60000, 140000) * diff_gold_mult * tot_gold_mul_fl))
                            run_gold_acc += fl_gold - upkeep_fl
                            upkeep_paid_fl += upkeep_fl
                            _d_chest_mats = [m for m in db.chest_mats if m not in active_drop_pause_ids]
                            if rng.random() < min(0.95, 0.65 * diff["bossrw"] * SIM_PLAYER_DR) and _d_chest_mats:
                                for _c in range(2):
                                    mat_id = rng.choice(_d_chest_mats)
                                    if mat_id in db.items:
                                        self_bag_add(npc, mat_id, 0, 1, None)
                                        _rec_drop(mat_id, 0, 1)
                            if 84072 not in db.no_drop and rng.random() < 0.04 * diff["bossrw"] * SIM_PLAYER_DR:
                                self_bag_add(npc, 84072, 0, 1, None)
                                _rec_drop(84072, 0, 1)
                            b_items_d, _ = _roll_boss_scaled_drops(
                                bmon, db, rng, diff, st_map_id=int(st["mapId"]), st_tw=0,
                                drop_pause_ids=active_drop_pause_ids, allow_affix=True,
                                unid_p=0.25, rolled_p=0.50, affix_p=0.25,
                            )
                            for iid_b, e_b, q_b, aff_b, wx_b in b_items_d:
                                self_bag_add(npc, iid_b, e_b, q_b, aff_b, wx_b)
                                _rec_drop(iid_b, e_b, q_b)
                            run_floors.append({
                                "m": st["name"], "n": 1, "clr": None, "tk": None,
                                "p": None, "ok": True, "bp": round(dragon_p, 2), "bok": True,
                            })
                            ticker.append(f"🐉【屠龍捷報】「{npc['name']}」在{diff['name']}【{st['name']}】成功斬殺【{bmon['name']}】！")
                            new_events.append(f"破關{diff['name']}「{seg['label']}」並擊敗{bmon['name']}！")
                            if npc["lv"] < retire_lv:
                                npc["exp"] += exp_gain
                                while npc["lv"] < retire_lv and npc["exp"] >= (db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]):
                                    npc["exp"] -= db.expt[npc["lv"]] - db.expt[npc["lv"] - 1]
                                    npc["lv"] += 1
                                    if npc["lv"] >= retire_lv:
                                        npc["exp"] = 0
                                        ticker.append(f"🎉【滿級賀電】{CLS_ZH[cls]}「{npc['name']}」屠龍後達成 Lv.{retire_lv}！")
                        else:
                            run_gold_acc -= upkeep_fl
                            upkeep_paid_fl += upkeep_fl
                            wiped = True
                            stop_reason = f"{st['name']}·{bmon['name']}"
                            run_floors.append({
                                "m": st["name"], "n": 1, "clr": None, "tk": None,
                                "p": None, "bp": round(dragon_p, 2), "bok": False,
                            })
                            ticker.append(f"💀【挑戰失利】「{npc['name']}」勇闖{diff['name']}【{st['name']}】遭{bmon['name']}擊退！")
                            new_events.append(f"於{diff['name']}【{st['name']}】遭{bmon['name']}擊退")
                            break

                npc["gold"] = max(0, min(TIER_GOLD_CAP[tier], npc["gold"] + run_gold_acc))
                npc["lawful"] = _update_npc_lawful(int(npc.get("lawful", 0)), wiped, run_kills_acc)
                dq_progress(npc, "k", run_kills_acc, tick_id, db, rng, new_events)
                dq_progress(npc, "g", max(0, run_gold_acc), tick_id, db, rng, new_events)
                boss_wins_run = sum(1 for _fl in run_floors if _fl.get("bok"))
                if boss_wins_run > 0:
                    dq_progress(npc, "b", boss_wins_run, tick_id, db, rng, new_events)
                # 紀錄本場戰鬥資訊至後台 npc_state.json（滾動保留最近 66 ticks）
                sorted_drops = sorted(
                    run_drops.items(),
                    key=lambda kv: db.market_base.get(kv[0][0], 0) * kv[1],
                    reverse=True,
                )[:12]
                clog.append({
                    "t": tick_id,
                    "lv": npc["lv"],
                    "seg": seg["label"],
                    "map": str(run_floors[-1].get("m") or "") if run_floors else "",
                    "diff": diff["name"],
                    "card": npc["card"]["zh"],
                    "aoe": round(prof["aoe_cap"], 2),
                    "luck": round(run_luck, 2),
                    "win": not wiped,
                    "stop": stop_reason,
                    "k": run_kills_acc,
                    "exp": run_exp_acc,
                    "g": run_gold_acc,
                    "lfMul": round(lf_gold_mul_fl, 2),
                    **({"scMul": 2} if sc_gold_mul_fl > 1.0 else {}),
                    **({"potFree": True} if pot_free_fl else ({"potCost": upkeep_paid_fl} if upkeep_paid_fl > 0 else {})),
                    "fl": run_floors,
                    "dr": [
                        {"id": iid_r, "nm": db.items.get(iid_r, {}).get("name", f"#{iid_r}"), "e": e_r, "n": q_r}
                        for (iid_r, e_r), q_r in sorted_drops
                    ],
                })
                # 過關或打完一場有機會進階變身圖鑑卡，並即時重算戰鬥體質
                old_ct = npc["card"]["tier"]
                maybe_upgrade_npc_card(npc, rng, boost=(1.45 if not wiped else 0.65))
                ensure_npc_card_codex(npc)
                if npc["card"]["tier"] != old_ct:
                    prof = npc_combat_profile(npc, db)
                    new_events.append(f"抽到新變身卡【{npc['card']['zh']}·{npc['card']['name']}】！")

        # 滾動裁切戰鬥紀錄，只保留最近 66 ticks
        cutoff_tick = tick_id - 66
        if clog:
            npc["combatLog"] = [r for r in clog if r.get("t", 0) > cutoff_tick]

        # 高金幣 NPC 超過開箱門檻開始開曼孟裝備箱（受 aiMacro.boxMood 抽水調節）
        ai_macro = state.get("aiMacro") or {}
        box_mood = max(0.01, min(3.0, float(ai_macro.get("boxMood", 1.0))))
        sink_cap = int(TIER_SINK_CAP[tier] / box_mood)
        box_spend = 0
        if box_mood <= 0.02:
            box_spend = 0
        elif tier == "scalper":
            if npc["gold"] > sink_cap:
                box_spend = min(npc["gold"] - sink_cap // 2, 3_000_000 if rng.random() < min(0.85, 0.45 * box_mood) else 1_000_000)
            elif npc["gold"] >= 100_000_000 and rng.random() < min(0.65, 0.20 * box_mood):
                box_spend = 1_000_000
        elif npc["gold"] > sink_cap:
            box_spend = min(npc["gold"] - sink_cap // 2, 3_000_000 if rng.random() < min(0.85, 0.35 * box_mood) else 1_000_000)

        if box_spend > 0:
            spend = box_spend
            npc["gold"] -= spend
            if spend >= 1_000_000 and db.box_pool:
                bi = rng.choice(db.box_pool)
                be = 4 if rng.random() < 0.05 else 3 if rng.random() < 0.15 else 2 if rng.random() < 0.30 else 0
                if bi in db.items:
                    if tier == "scalper":
                        it_b = db.items[bi]
                        b_kind = it_b.get("kind", "armor")
                        b_safe = max(0, int(it_b.get("safe", 6 if b_kind == "weapon" else 4)))
                        scr_cost = _town_scroll_cost(db, b_kind)
                        min_target = b_safe + 2
                        cur_e = be
                        exploded = False
                        while True:
                            if cur_e >= ENCH_MAX:
                                break
                            if cur_e >= min_target:
                                push_prob = 0.45 * (0.68 ** (cur_e - min_target))
                                if rng.random() >= push_prob:
                                    break
                            if npc["gold"] < scr_cost:
                                break
                            npc["gold"] -= scr_cost
                            p_step = _npc_enchant_step_prob(b_kind, cur_e, b_safe, blessed=False)
                            if rng.random() < p_step:
                                cur_e += 1
                            elif cur_e >= b_safe:
                                exploded = True
                                break
                        if not exploded:
                            self_bag_add(npc, bi, cur_e, 1, None)
                            if cur_e >= min_target:
                                ticker.append(f"💎【商會豪賭】「{npc['name']}」開箱買捲衝出【+{cur_e} {it_b['name']}】！")
                        elif cur_e >= min_target:
                            ticker.append(f"💥【豪賭成灰】「{npc['name']}」衝 +{cur_e+1} {it_b['name']} 失敗蒸發……")
                    else:
                        self_bag_add(npc, bi, be, 1, None)
                maybe_upgrade_npc_card(npc, rng, boost=2.6)
        npc["gold"] = max(0, min(TIER_GOLD_CAP[tier], npc["gold"]))

        # --- 2. 利用 craftdb.js 提煉中間素材或打造製作裝備/餅乾（消耗真實 49100 倖存幣，受 aiMacro.craftBias 調節） ---
        purged_ids = state.get("purgedShopIds") or {}
        craft_npc_items(npc, db, market, rng, ticker, new_events, ai_macro=ai_macro, tick_id=tick_id, purged_ids=purged_ids, shop_supply=shop_supply_map)

        # --- 2b. 強化基礎能力（依基礎能力總和//2+1 浮動冷卻，全階層預留 500 萬、75% 機率點 1 下） ---
        npc_upgrade_base_abilities(npc, rng, ticker, new_events, upg_mood=float(ai_macro.get("upgMood", 1.0)), tick_id=tick_id)

        # --- 2c. 奇岩賭坊：骰子莊家 ＋ 賽西賽狗場 ---
        npc_gamble_dice_and_dog(npc, rng, ticker, new_events, gamble_mood=float(ai_macro.get("gambleMood", 1.0)))

        # --- 3. 自動換裝＋強化消耗（裝備／卷軸黑洞）---
        ench_bonus = int((state.get("dailyEvent") or {}).get("enchantBonus", 0))
        upgrade_npc_gear_and_enchant(
            npc, db, market, rng, ticker, new_events,
            ench_bonus=ench_bonus,
            enchant_mood=float(ai_macro.get("enchantMood", 1.0)),
            tick_id=tick_id,
            weapon_surge=weapon_surge_on,
            armor_surge=armor_surge_on,
            all_npcs=npcs,
            state=state,
        )

        # --- 3a. V082 怪物卡片合成升星＋裝備自動插卡／換高星卡 ---
        process_npc_mcards(npc, db, rng, ticker, new_events)

        # --- 3b. 奇岩商人偶爾拿背包多餘藍／白裝或安定 0 飾品賭強化轉賣 ---
        scalper_gamble_resell_gear(npc, db, market, rng, ticker)

        # --- 3c. 開啟任務/掉寶寶箱 → 整理背包 → 補進個人商店貨架 ---
        npc_open_chests(npc, tick_id, db, rng, new_events, drop_pause_ids=active_drop_pause_ids)
        restock_npc_shop(npc, db, market, rng, tick_id, state, new_events=new_events)

        if new_events:
            npc["lastEvent"] = new_events[-1]
            alog = npc.setdefault("actLog", [])
            for _ev in new_events:
                alog.append({"t": tick_id, "msg": str(_ev)[:120]})
            _cutoff_act = tick_id - 66
            npc["actLog"] = [x for x in alog if int(x.get("t", 0)) >= _cutoff_act][-66:]

    # --- 4. NPC ↔ NPC 跨商店市場交易（10% 稅金銷毀，減稅日降為 3%）---
    run_npc_market_clearing(npcs, db, market, rng, ticker, state)

    # --- 5. 滿級（預設 Lv.50）退坑循環 → 補進 Lv.1 新手 ---
    for i, npc in enumerate(npcs):
        if npc["lv"] >= retire_lv:
            npc["maxLvTicks"] = npc.get("maxLvTicks", 0) + 1
        # 滿級與非肝帝分級／高齡自然退坑循環（滿級皆需待滿 100 ticks：肝帝/元老 7%、其餘 5%；非肝帝 45-46/47-48/49 等依序為 1%/1.25%/2%，高齡 > 1000 ticks 為 1.2%）
        is_whale_retire = (npc["tier"] == "whale") or bool(npc.get("whaleRetire"))
        retire_prob = 0.0
        if npc["maxLvTicks"] >= 100:
            retire_prob = 0.07 if is_whale_retire else 0.05
        if not is_whale_retire:
            if npc["lv"] < retire_lv:
                if npc["lv"] >= 49:
                    retire_prob = max(retire_prob, 0.02)
                elif npc["lv"] >= 47:
                    retire_prob = max(retire_prob, 0.0125)
                elif npc["lv"] >= 45:
                    retire_prob = max(retire_prob, 0.01)
            if npc.get("ageTicks", 0) > 1000:
                retire_prob = max(retire_prob, 0.012)
        if allow_retire and retire_prob > 0 and rng.random() < retire_prob:
            retired_total += 1
            old_name = npc["name"]
            old_cls = npc["cls"]
            old_tier = npc["tier"]
            retired_by_tier[old_tier] = retired_by_tier.get(old_tier, 0) + 1
            old_lv = npc["lv"]
            used_names.discard(old_name)
            fresh = create_new_npc(
                npc["id"], old_cls, old_tier, used_names, db, rng, whale_retire=bool(npc.get("whaleRetire"))
            )
            npcs[i] = fresh
            ticker.append(
                f"🌟【傳承交棒】Lv.{old_lv} {CLS_ZH[old_cls]}「{old_name}」功成身退！新人「{fresh['name']}」加入冒險！"
            )
            # 新人補進時，從已停產清單自動復出最多 2 件該職業可穿的入門武器/防具，確保傳承新手有裝可用
            purged_map = state.get("purgedShopIds")
            if isinstance(purged_map, dict) and purged_map:
                w_pick = None
                a_pick = None
                cands_reopen: list[tuple[int, int, str]] = []
                for pk in list(purged_map.keys()):
                    try:
                        pid = int(pk)
                    except Exception:
                        continue
                    pit = db.items.get(pid)
                    if not pit or pit.get("kind") not in ("weapon", "armor") or pit.get("lg") or pid in db.recipe_inputs:
                        continue
                    if int(pit.get("reqLv", 0) or 0) <= 15 and db.can_equip(fresh["cls"], pid):
                        has_rec = 1 if (db.recipes_by_out.get(pid) or []) else 0
                        cands_reopen.append((has_rec, db.market_base.get(pid, 0), pk))
                cands_reopen.sort(reverse=True)
                reopened_names: list[str] = []
                for _, _, pk in cands_reopen:
                    pid = int(pk)
                    pk_kind = (db.items.get(pid) or {}).get("kind")
                    if pk_kind == "weapon" and w_pick is None:
                        w_pick = pk
                    elif pk_kind == "armor" and a_pick is None:
                        a_pick = pk
                    if w_pick is not None and a_pick is not None:
                        break
                purged_until = state.get("purgedShopUntil")
                for pk in [x for x in (w_pick, a_pick) if x is not None]:
                    purged_map.pop(pk, None)
                    if isinstance(purged_until, dict):
                        purged_until.pop(pk, None)
                    reopened_names.append((db.items.get(int(pk)) or {}).get("name", f"#{pk}"))
                if reopened_names:
                    ticker.append(
                        f"🔔【經典復刻】隨新人「{fresh['name']}」登場，市場重開「{'、'.join(reopened_names)}」上架與打造！"
                    )

    state["retiredCount"] = retired_total

    # --- 5b. 倖存幣 (49100) 超過 20 枚的 NPC 將多餘數量隨機分給持有量倒數 25% 以下者 ---
    _redistribute_excess_coins(npcs, rng, tick_id, ticker)

    # --- 6. 動態調整物價市場基準（結合真實成交價回饋＋AI 基準倍率）+ 全服通膨檢查 ---
    update_market_prices(npcs, db, market, state)

    # --- 7. 指派在線狀態（約 30~38 人在村莊逛街/擺攤，其餘 32~40 人在打寶）＆ 產生離線叫賣台詞 ---
    for npc in npcs:
        shop_bias = 0.56 if npc.get("shop") else 0.32
        npc["state"] = "village" if rng.random() < shop_bias else "battle"

    vil_npcs = [n for n in npcs if n["state"] == "village"]
    if len(vil_npcs) < 28:
        bat = [n for n in npcs if n["state"] == "battle"]
        rng.shuffle(bat)
        for n in bat[: 28 - len(vil_npcs)]:
            n["state"] = "village"
    elif len(vil_npcs) > 38:
        rng.shuffle(vil_npcs)
        for n in vil_npcs[38:]:
            n["state"] = "battle"

    for npc in npcs:
        talk, shout = generate_offline_bark(npc, db, rng)
        npc["talk"] = talk
        npc["shout"] = shout

    _prefix_ticker_tick(ticker, tk_start, tick_id)
    state["ticker"] = _trim_ticker_per_cat(ticker, 20)

    return state


def self_bag_add(
    npc: dict[str, Any],
    iid: int,
    ench: int,
    qty: int,
    aff: dict[str, str] | None,
    wx: dict[str, Any] | None = None,
) -> None:
    aff_k = aff["k"] if aff else ""
    key = bag_key_build(iid, ench, aff_k, wx)
    bag = npc["bag"]
    bag[key] = bag.get(key, 0) + qty
    if iid in _GEAR_ITEM_IDS:
        coll = npc.setdefault("collSeen", [])
        if iid not in coll:
            coll.append(int(iid))


def sanitize_npc_two_hand(npc: dict[str, Any], db: GameDatabase) -> bool:
    """確保雙手武器與盾牌不會同時裝備；若衝突則將盾牌退回背包並歸還插卡。"""
    eq = npc.get("eq") or {}
    w_obj = eq.get("weapon")
    if not w_obj or "shield" not in eq:
        return False
    if db.items.get(w_obj.get("id"), {}).get("type") not in TWO_HAND_WEAPONS:
        return False
    old_sh = eq.pop("shield")
    old_sk = ((npc.get("mcards") or {}).get("sock") or {}).pop("shield", None)
    if old_sk:
        own_mc = npc.setdefault("mcards", {"own": {}, "sock": {}}).setdefault("own", {})
        for c in old_sk:
            arr_mc = own_mc.setdefault(str(c["m"]), [0, 0, 0])
            arr_mc[max(0, min(2, int(c.get("s", 1)) - 1))] += 1
    sh_aff = {"k": old_sh["aff"]} if old_sh.get("aff") else None
    self_bag_add(npc, old_sh["id"], old_sh.get("ench", 0), 1, sh_aff, old_sh.get("wx"))
    return True


PURGE_DURATION_TICKS = 12
SURGE_DURATION_TICKS = 12
SURGE_COOLDOWN_TICKS = 0
DROP_PAUSE_DURATION_TICKS = 36
BASE_MAT_PAUSE_MIN = 30_000
GEM_TIER_THRESHOLDS: dict[int, tuple[int, str]] = {
    40044: (30_000, "初階"),
    40045: (30_000, "初階"),
    40048: (10_000, "品質"),
    40049: (10_000, "品質"),
    40050: (10_000, "品質"),
    40051: (10_000, "品質"),
    40052: (5_000, "高品質"),
    40054: (5_000, "高品質"),
    40055: (5_000, "高品質"),
}


def _liquidate_gem_half_bags(
    npcs: list[dict[str, Any]],
    db: GameDatabase,
    market: dict[str, int],
    gid: int,
    total_now: int,
    thresh: int,
    tier_lbl: str,
    tick_id: int,
    ticker: list[str],
    is_renew: bool = False,
) -> None:
    """寶石總量超過該階安全線時：只回收各 NPC 背包半數 (採統一賣系統定價) 換金幣，並記錄快報。"""
    unit_pay = _system_sell_unit_price(db, gid, 0, market)
    gkey = f"{gid}:0:"
    sold_tot = 0
    for npc_g in npcs:
        bag_g = npc_g.get("bag") or {}
        have_n = int(bag_g.get(gkey, 0) or 0)
        sell_n = have_n // 2
        if sell_n <= 0:
            continue
        bag_g[gkey] = have_n - sell_n
        if bag_g[gkey] <= 0:
            bag_g.pop(gkey, None)
        cash = sell_n * unit_pay
        npc_g["gold"] = min(TIER_GOLD_CAP[npc_g["tier"]], int(npc_g.get("gold", 0)) + cash)
        sold_tot += sell_n
        nm_g = (db.items.get(gid) or {}).get("name", f"#{gid}")
        _append_npc_act_log(npc_g, tick_id, f"💎【寶石回收】過剩{nm_g}賣系統 ×{sell_n} (+{cash:,}金)")
    nm = (db.items.get(gid) or {}).get("name", f"#{gid}")
    verb = "續停掉落" if is_renew else "暫停掉落"
    ticker.append(
        f"💎【寶石過剩清倉】「{nm}」({tier_lbl}) 全服 {total_now:,} > {thresh:,}，"
        f"回收各 NPC 背包半數共 {sold_tot:,} 顆 (10%價 {unit_pay:,}/顆)，並{verb} {DROP_PAUSE_DURATION_TICKS} tick！"
    )


def _manage_drop_pauses(
    state: dict[str, Any],
    db: GameDatabase,
    npcs: list[dict[str, Any]],
    market: dict[str, int],
    tick_id: int,
    ticker: list[str],
) -> set[int]:
    """管理最底層素材 >= 30,000 停掉 36t，以及寶石分級超過門檻賣背包一半(10%價)+停掉 36t。"""
    non_gem_base = db.base_mat_ids - set(GEM_TIER_THRESHOLDS.keys())
    watch_ids = non_gem_base | set(GEM_TIER_THRESHOLDS.keys())
    totals: dict[int, int] = {}
    for npc_c in npcs:
        for bk, bq in (npc_c.get("bag") or {}).items():
            bi = int(bk.split(":")[0])
            if bi in watch_ids:
                totals[bi] = totals.get(bi, 0) + int(bq or 0)
        for sl in npc_c.get("shop") or []:
            if "mcard" not in sl:
                si = int(sl.get("item", 0))
                if si in watch_ids:
                    totals[si] = totals.get(si, 0) + max(1, int(sl.get("n", 1)))

    dp_map = state.setdefault("dropPauseUntil", {})
    if not isinstance(dp_map, dict):
        dp_map = {}
        state["dropPauseUntil"] = dp_map
    for k_old in list(dp_map.keys()):
        if not str(k_old).isdigit() or int(k_old) not in watch_ids:
            dp_map.pop(k_old, None)

    unpaused_names: list[str] = []
    newly_paused_mats: list[str] = []
    for iid in sorted(watch_ids):
        k_str = str(iid)
        tot_n = totals.get(iid, 0)
        nm = (db.items.get(iid) or {}).get("name", f"#{iid}")
        exp_raw = dp_map.get(k_str)
        if exp_raw is not None:
            try:
                exp_t = int(exp_raw)
            except Exception:
                exp_t = tick_id
            if tick_id < exp_t:
                continue
            if iid in GEM_TIER_THRESHOLDS:
                thresh, t_lbl = GEM_TIER_THRESHOLDS[iid]
                if tot_n > thresh:
                    _liquidate_gem_half_bags(npcs, db, market, iid, tot_n, thresh, t_lbl, tick_id, ticker, is_renew=True)
                    dp_map[k_str] = tick_id + DROP_PAUSE_DURATION_TICKS
                else:
                    dp_map.pop(k_str, None)
                    unpaused_names.append(nm)
            else:
                if tot_n >= BASE_MAT_PAUSE_MIN:
                    dp_map[k_str] = tick_id + DROP_PAUSE_DURATION_TICKS
                else:
                    dp_map.pop(k_str, None)
                    unpaused_names.append(nm)
        else:
            if iid in GEM_TIER_THRESHOLDS:
                thresh, t_lbl = GEM_TIER_THRESHOLDS[iid]
                if tot_n > thresh:
                    _liquidate_gem_half_bags(npcs, db, market, iid, tot_n, thresh, t_lbl, tick_id, ticker, is_renew=False)
                    dp_map[k_str] = tick_id + DROP_PAUSE_DURATION_TICKS
            elif tot_n >= BASE_MAT_PAUSE_MIN:
                dp_map[k_str] = tick_id + DROP_PAUSE_DURATION_TICKS
                newly_paused_mats.append(f"{nm}({tot_n:,})")

    if unpaused_names:
        head = "、".join(unpaused_names[:5])
        tail = f" 等 {len(unpaused_names)} 項" if len(unpaused_names) > 5 else ""
        ticker.append(f"🌤️【掉落解禁】「{head}{tail}」庫存已消化，恢復打怪掉落！")
    if newly_paused_mats:
        head = "、".join(newly_paused_mats[:5])
        tail = f" 等 {len(newly_paused_mats)} 項" if len(newly_paused_mats) > 5 else ""
        ticker.append(f"⛔【產量管制】底層素材「{head}{tail}」全服總量達 {BASE_MAT_PAUSE_MIN:,} 以上，暫停掉落 {DROP_PAUSE_DURATION_TICKS} tick！")

    return {int(k) for k, v in dp_map.items() if tick_id < int(v)}


def _scroll_shop_qty(state: dict[str, Any] | None, scroll_ids: tuple[int, ...]) -> dict[int, int]:
    """統計指定卷軸目前在全服 NPC 商店貨架上的總上架張數。"""
    qty: dict[int, int] = {}
    for npc in (state or {}).get("npcs") or []:
        for lst in npc.get("shop") or []:
            if "mcard" in lst:
                continue
            try:
                liid = int(lst.get("item", 0))
            except Exception:
                continue
            if liid in scroll_ids:
                qty[liid] = qty.get(liid, 0) + max(1, int(lst.get("n", 1)))
    return qty


def _is_scroll_below_threshold(
    db: GameDatabase,
    state: dict[str, Any],
    scroll_ids: tuple[int, ...],
    thresh: float = 0.7,
) -> bool:
    scales = state.get("marketBaseScale") or {}
    market = state.get("market") or {}
    shop_qty = _scroll_shop_qty(state, scroll_ids)
    for iid in scroll_ids:
        # 貨架上完全沒有供給的卷軸不得觸發或延續加強衝
        if shop_qty.get(iid, 0) <= 0:
            continue
        try:
            if float(scales.get(str(iid), 1.0)) < thresh:
                return True
        except Exception:
            pass
        base_p = db.market_base.get(iid, 0)
        if base_p > 0:
            cur_p = market.get(f"{iid}_0", base_p)
            if (float(cur_p) / float(base_p)) < thresh:
                return True
    return False


def _manage_scroll_surges(
    state: dict[str, Any],
    db: GameDatabase,
    market: dict[str, int],
    tick_id: int,
    ticker: list[str],
) -> tuple[bool, bool]:
    """只檢查祝福武／防強化卷：貨架有貨且低於 0.7 基準價時啟動 12 tick 加強衝；到期若仍符合直接延續，售罄歸零則提前退潮。"""
    surge_until = state.setdefault("scrollSurgeUntil", {})
    surge_cd = state.setdefault("scrollSurgeCooldownUntil", {})
    if not isinstance(surge_until, dict):
        surge_until = {}
        state["scrollSurgeUntil"] = surge_until
    if not isinstance(surge_cd, dict):
        surge_cd = {}
        state["scrollSurgeCooldownUntil"] = surge_cd
    if SURGE_COOLDOWN_TICKS <= 0 and surge_cd:
        surge_cd.clear()

    specs = (
        ("weapon", "武器", (SCROLL_WEAPON_BLESSED,)),
        ("armor", "防具", (SCROLL_ARMOR_BLESSED,)),
    )
    active: dict[str, bool] = {}
    for key, zh_lbl, scr_ids in specs:
        exp_t = int(surge_until.get(key, 0) or 0)
        shop_qty = _scroll_shop_qty(state, scr_ids)
        has_supply = any(shop_qty.get(sid, 0) > 0 for sid in scr_ids)
        still_cheap = _is_scroll_below_threshold(db, state, scr_ids, 0.7)
        if exp_t > 0 and tick_id >= exp_t:
            if SURGE_COOLDOWN_TICKS <= 0 and still_cheap:
                surge_until[key] = tick_id + SURGE_DURATION_TICKS
                ticker.append(
                    f"🔥【加強衝延續】全服{zh_lbl}祝福強化卷仍低於 0.7 基準價，直接延續 {SURGE_DURATION_TICKS} tick（目標隨機 +1~+3）！"
                )
                active[key] = True
                continue
            surge_until.pop(key, None)
            if SURGE_COOLDOWN_TICKS > 0:
                surge_cd[key] = tick_id + SURGE_COOLDOWN_TICKS
                ticker.append(
                    f"⏳【強化退潮】全服{zh_lbl}加強衝（{SURGE_DURATION_TICKS} tick）結束，進入 {SURGE_COOLDOWN_TICKS} tick 冷卻期！"
                )
            elif not has_supply:
                ticker.append(f"⏳【強化退潮】全服{zh_lbl}加強衝結束，{zh_lbl}祝福強化卷已售罄（貨架歸零）！")
            else:
                ticker.append(f"⏳【強化退潮】全服{zh_lbl}加強衝結束，祝福強化卷價格已回升至 0.7 基準價以上！")
            exp_t = 0
        if exp_t > 0 and tick_id < exp_t:
            if not has_supply:
                surge_until.pop(key, None)
                ticker.append(f"⏳【強化退潮】全服{zh_lbl}祝福強化卷已售罄（貨架歸零），提前結束加強衝！")
                active[key] = False
                continue
            active[key] = True
            continue
        cd_t = int(surge_cd.get(key, 0) or 0)
        if cd_t > 0 and tick_id >= cd_t:
            surge_cd.pop(key, None)
            cd_t = 0
        if cd_t == 0 and still_cheap:
            surge_until[key] = tick_id + SURGE_DURATION_TICKS
            ticker.append(
                f"🔥【卷軸降價加強衝】{zh_lbl}祝福強化卷低於 0.7 基準價，啟動 {SURGE_DURATION_TICKS} tick 全服加強衝（目標隨機 +1~+3）！"
            )
            active[key] = True
        else:
            active[key] = False
    return active["weapon"], active["armor"]


def _is_lifesteal_gear(db: GameDatabase, iid: int, wx: dict[str, Any] | None = None) -> bool:
    """判斷是否為帶吸血／吸護盾能力之裝備（含原型 fx/add/名稱或神話詞綴 leech/drain）。"""
    it = db.items.get(iid) or {}
    fx = it.get("fx") or {}
    add = it.get("add") or {}
    nm = str(it.get("name") or "")
    if fx.get("leech") or fx.get("drain") or fx.get("wLeech") or fx.get("wDrain"):
        return True
    if add.get("leech") or add.get("drain") or add.get("wLeech") or add.get("wDrain"):
        return True
    if "吸血" in nm or "嗜血" in nm:
        return True
    if isinstance(wx, dict):
        for ak, _ in (wx.get("a") or []):
            if ak in ("leech", "drain"):
                return True
    return False


def _sanitize_purged_shop_ids(state: dict[str, Any], db: GameDatabase) -> list[str]:
    """清理不該被停產的材料／吸血／非武防道具，並補齊 purgedShopUntil 預設 12 tick 期限。"""
    purged_map = state.get("purgedShopIds")
    purged_until = state.setdefault("purgedShopUntil", {})
    if not isinstance(purged_map, dict) or not purged_map:
        if isinstance(purged_until, dict):
            purged_until.clear()
        return []
    cur_tick = int(state.get("tick", 0) or 0)
    removed: list[str] = []
    for k in list(purged_map.keys()):
        try:
            iid = int(k)
        except Exception:
            purged_map.pop(k, None)
            purged_until.pop(k, None)
            continue
        it = db.items.get(iid)
        if not it or it.get("kind") not in ("weapon", "armor") or it.get("lg") or iid in db.recipe_inputs or iid in PRIORITY_SCARCE_EQUIP_IDS or _is_lifesteal_gear(db, iid):
            purged_map.pop(k, None)
            purged_until.pop(k, None)
            removed.append((it or {}).get("name", f"#{iid}"))
            continue
        if str(k) not in purged_until:
            purged_until[str(k)] = cur_tick + PURGE_DURATION_TICKS
    for uk in list(purged_until.keys()):
        if str(uk) not in purged_map:
            purged_until.pop(uk, None)
    return removed


def _expire_purged_shop_ids(
    state: dict[str, Any],
    db: GameDatabase,
    tick_id: int,
    ticker: list[str],
) -> list[str]:
    """停產清場項目持續 12 個 tick 後自動解除停產，恢復打造與上架。"""
    purged_map = state.get("purgedShopIds")
    purged_until = state.get("purgedShopUntil")
    if not isinstance(purged_map, dict) or not purged_map:
        return []
    if not isinstance(purged_until, dict):
        purged_until = state.setdefault("purgedShopUntil", {})
    expired_names: list[str] = []
    for k in list(purged_map.keys()):
        try:
            exp_t = int(purged_until.get(k, tick_id + PURGE_DURATION_TICKS))
        except Exception:
            exp_t = tick_id
        if tick_id >= exp_t:
            purged_map.pop(k, None)
            purged_until.pop(k, None)
            try:
                iid = int(k)
            except Exception:
                iid = 0
            expired_names.append((db.items.get(iid) or {}).get("name", f"#{k}"))
    if expired_names:
        head = "、".join(expired_names[:5])
        tail = f" 等 {len(expired_names)} 項" if len(expired_names) > 5 else ""
        ticker.append(
            f"⏰【停產期滿】「{head}{tail}」已滿 {PURGE_DURATION_TICKS} 個 tick，自動解除停產並恢復打造上架！"
        )
    return expired_names


EXCHANGE_MAT_IDS = (40494, 40520, 40502, 40505, 40503, 40504, 40508, 40495, 40497, 40509, 40521)
EXCHANGE_MAT_SET = frozenset(EXCHANGE_MAT_IDS)
# 指定高價值實戰製作裝：僅在全服貨架不足 2 件時給予缺貨優先權與保底機率（達 2 件即停止加成、避免狂造）
PRIORITY_SCARCE_EQUIP_IDS = frozenset({
    20187,   # 力量手套
    20138,   # 精靈金屬盔甲
    20033,   # 艾爾穆的祝福
    330005,  # 抗魔法脛甲
    20125,   # 鏈甲
    330000,  # 鋼鐵脛甲
    20137,   # 精靈鏈甲
    13,      # 死亡之指
    126,     # 瑪那魔杖
})


def _plan_craft_recipe(
    db: GameDatabase,
    bag_cnt_fn: Any,
    out_id: int,
    qty: int = 1,
) -> dict[str, Any] | None:
    """對齊 1_完整版 craft.js CraftEngine.plan 的遞迴展開扣料引擎：
    優先扣除背包現有中間成品，不足部分逐層往下展開扣除底層素材並累計金幣／倖存幣費用。
    """
    root_recs = db.recipes_by_out.get(out_id)
    if not root_recs or qty <= 0:
        return None
    order: list[int] = []
    vis: dict[int, int] = {}

    def _dfs(iid: int) -> bool:
        st = vis.get(iid, 0)
        if st == 2:
            return True
        if st == 1:
            return False
        vis[iid] = 1
        recs = db.recipes_by_out.get(iid)
        if recs:
            for c_id, _ in recs[0]["inputs"]:
                if not _dfs(c_id):
                    return False
        vis[iid] = 2
        order.append(iid)
        return True

    if not _dfs(out_id):
        return None
    order.reverse()

    need: dict[int, int] = {out_id: int(qty)}
    avail: dict[int, int] = {}
    base_req: dict[int, int] = {}
    use_held: dict[int, int] = {}
    total_gold = 0
    total_coin = 0

    for iid in order:
        want = need.get(iid, 0)
        if want <= 0:
            continue
        recs = db.recipes_by_out.get(iid)
        if not recs:
            base_req[iid] = base_req.get(iid, 0) + want
            continue
        rec = recs[0]
        left = want
        if iid != out_id:
            if iid not in avail:
                avail[iid] = max(0, int(bag_cnt_fn(iid)))
            take_mid = min(avail[iid], left)
            if take_mid > 0:
                avail[iid] -= take_mid
                use_held[iid] = use_held.get(iid, 0) + take_mid
                left -= take_mid
        if left > 0:
            ry = max(1, int(rec.get("yield", 1)))
            times = (left + ry - 1) // ry
            total_gold += int(rec.get("gold", 0)) * times
            total_coin += int(rec.get("coin", 0)) * times
            for c_id, c_cnt in rec["inputs"]:
                need[c_id] = need.get(c_id, 0) + int(c_cnt) * times

    for b_id, b_need in base_req.items():
        if int(bag_cnt_fn(b_id)) < b_need:
            return None

    consume: dict[int, int] = dict(base_req)
    for u_id, u_n in use_held.items():
        consume[u_id] = consume.get(u_id, 0) + u_n

    root_y = max(1, int(root_recs[0].get("yield", 1)))
    return {
        "gives": root_y * int(qty),
        "gold": total_gold,
        "coin": total_coin,
        "consume": consume,
    }


def _max_craft_batches(
    db: GameDatabase,
    bag_cnt_fn: Any,
    out_id: int,
    cap: int,
    gold_avail: int,
    coin_avail: int,
) -> int:
    """以二分搜尋求遞迴配方在現行背包與費用上限內可一次合成的最大批數。"""
    if cap <= 0:
        return 0
    p1 = _plan_craft_recipe(db, bag_cnt_fn, out_id, 1)
    if not p1 or p1["gold"] > gold_avail or p1["coin"] > coin_avail:
        return 0
    lo, hi = 1, cap
    while lo < hi:
        mid = (lo + hi + 1) // 2
        pm = _plan_craft_recipe(db, bag_cnt_fn, out_id, mid)
        if pm and pm["gold"] <= gold_avail and pm["coin"] <= coin_avail:
            lo = mid
        else:
            hi = mid - 1
    return lo


def craft_npc_items(
    npc: dict[str, Any],
    db: GameDatabase,
    market: dict[str, int],
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    ai_macro: dict[str, Any] | None = None,
    tick_id: int = 0,
    purged_ids: dict[str, int] | None = None,
    shop_supply: dict[int, int] | None = None,
) -> None:
    """依 CRAFTDB 配方與遞迴展開引擎讓 NPC 把收集到的材料提煉成中階材料或成品裝備（支援 AI 總監大權重範圍與 0.01 停製下限）"""
    if not db.recipes:
        return
    bag = npc["bag"]
    cb = (ai_macro or {}).get("craftBias") or {}
    mid_mult = max(0.01, min(5.0, float(cb.get("mid", 1.0))))
    wp_mult = max(0.01, min(5.0, float(cb.get("weapon", 1.0))))
    arm_mult = max(0.01, min(5.0, float(cb.get("armor", 1.0))))
    mid_batch_max = max(1, min(200, int((ai_macro or {}).get("midBatchMax", 12))))
    mat_bias = (ai_macro or {}).get("matExchangeBias") or {}

    def _mat_w(oid: int) -> float:
        try:
            return max(0.01, min(8.0, float(mat_bias.get(str(oid), mat_bias.get(oid, 1.0)))))
        except Exception:
            return 1.0

    def bag_cnt(iid: int) -> int:
        return bag.get(f"{iid}:0:", 0)

    def bag_take(iid: int, qty: int) -> None:
        k = f"{iid}:0:"
        if k in bag:
            bag[k] -= qty
            if bag[k] <= 0:
                del bag[k]

    # 純寶石固定壓縮（每 50 顆鑽石自動換 1 顆品質鑽石），不受 AI 總監精煉素材×0.10 連坐降速，也不受單輪 3~4 種配方的名額擠壓
    if db.recipes_by_out.get(40048) and bag_cnt(40044) >= 50:
        gem_batches = bag_cnt(40044) // 50
        gem_plan = _plan_craft_recipe(db, bag_cnt, 40048, gem_batches)
        if gem_plan and spend_gold_and_coins(npc, gem_plan["gold"], gem_plan["coin"], db):
            for in_id, cnt in gem_plan["consume"].items():
                bag_take(in_id, cnt)
            self_bag_add(npc, 40048, 0, gem_plan["gives"], None)
            out_g_nm = db.items.get(40048, {}).get("name", "品質鑽石")
            new_events.append(f"兌換提煉 {out_g_nm} ×{gem_plan['gives']}")

    # 先有機率把基礎素材批次提煉成純粹的米索莉塊/線/網/蛻皮/樹皮/奧里哈魯根/金屬板/精靈羽翼等中間料（跳過無配方用途的魔笛、禁做的精靈餅乾與已獨立壓縮的品質鑽石）
    intermediate_recipes = [
        r for r in db.recipes
        if db.items.get(r["out"], {}).get("kind") == "etc" and r["out"] not in (40378, 40068, 40048) and not _is_useless_etc_item(db, r["out"])
    ]
    # 高權重材料（如 AI 總監調高 40521 精靈羽翼或 40494 純粹的米索莉塊）優先提煉，避免先被下游拆分或消耗
    intermediate_recipes.sort(key=lambda r: _mat_w(r["out"]) + rng.random() * 0.6, reverse=True)
    max_kinds = 4 if (mid_mult > 1.35 or mid_batch_max >= 20 or any(_mat_w(k) >= 1.8 for k in EXCHANGE_MAT_IDS)) else 3
    crafted_mid = 0
    have_coin_mid = bag_cnt(SCROLL_GOLD_COIN)
    for r in intermediate_recipes:
        if crafted_mid >= max_kinds:
            break
        mw = _mat_w(r["out"])
        # AI 總監將個別材料權重壓到 0.02 以下時徹底停製，不再空轉累積庫存
        if mw <= 0.02:
            continue
        eff_w = min(mw, mid_mult * mw) if mw < 1.0 else (mid_mult * mw)
        # 只保留一定機率提煉，讓原料與半成品同時會在市面上流動
        if rng.random() > min(0.96, 0.35 * eff_w):
            continue
        max_make = _max_craft_batches(db, bag_cnt, r["out"], mid_batch_max, npc["gold"], have_coin_mid)
        if max_make <= 0:
            continue
        if r["out"] in EXCHANGE_MAT_SET:
            # 純素材提煉支援批次兌換（受抑製材料不吃高倍 mid_batch_max，避免與 AI 抑制方向衝突）
            keep = min(3, max(0, max_make // 5)) if len(r["inputs"]) == 1 and eff_w < 2.2 else 0
            avail = max(1, max_make - keep)
            batch_cap = mid_batch_max if mw >= 1.0 else max(1, int(round(mid_batch_max * mw)))
            want = max(1, int(round(avail * min(0.88, 0.35 * eff_w))))
            batches = min(avail, batch_cap, want)
        else:
            batches = 1
        plan = _plan_craft_recipe(db, bag_cnt, r["out"], batches)
        if not plan or not spend_gold_and_coins(npc, plan["gold"], plan["coin"], db):
            continue
        for in_id, cnt in plan["consume"].items():
            bag_take(in_id, cnt)
        have_coin_mid = bag_cnt(SCROLL_GOLD_COIN)
        self_bag_add(npc, r["out"], 0, plan["gives"], None)
        crafted_mid += 1
        if r["out"] in EXCHANGE_MAT_SET and batches >= 2:
            out_m_nm = db.items.get(r["out"], {}).get("name", r["outName"])
            new_events.append(f"兌換提煉 {out_m_nm} ×{plan['gives']}")

    # 再檢視是否能合成高價值製作裝（使用與遊戲端相同的遞迴展開扣料，有現成中間料優先用，不足直接從底層展開）
    equip_recipes = [r for r in db.recipes if db.items.get(r["out"], {}).get("kind") in ("weapon", "armor")]
    rng.shuffle(equip_recipes)
    if shop_supply is not None:
        def _equip_pri(r: dict[str, Any]) -> int:
            oid = int(r["out"])
            if oid in PRIORITY_SCARCE_EQUIP_IDS:
                sn = shop_supply.get(oid, 0)
                if sn == 0:
                    return 0
                if sn == 1:
                    return 1
            return 2
        equip_recipes.sort(key=_equip_pri)
    for r in equip_recipes:
        oid = int(r["out"])
        if purged_ids and str(oid) in purged_ids:
            continue
        out_it = db.items.get(oid, {})
        cat_m = wp_mult if out_it.get("kind") == "weapon" else arm_mult
        sup_n = shop_supply.get(oid, 99) if shop_supply is not None else 99
        is_scarce_pri = oid in PRIORITY_SCARCE_EQUIP_IDS and sup_n < 2
        eff_cat_m = max(cat_m, 1.05 if sup_n == 0 else 0.75) if is_scarce_pri else cat_m
        if rng.random() > min(0.95, 0.72 * eff_cat_m):
            continue
        plan = _plan_craft_recipe(db, bag_cnt, oid, 1)
        if not plan:
            continue
        # 非核心急缺清單之裝備配方：若純金幣成本 > 目前期望市價 1.5×（嚴重賠本）則不製作；有倖存幣缺口仍依原價門檻把關
        exp_val = calc_expected_price(db, oid, 0, market) * max(1, int(plan["gives"]))
        have_coin = bag_cnt(SCROLL_GOLD_COIN)
        short_coin = max(0, plan["coin"] - have_coin)
        if short_coin > 0:
            c_p = db.shop_anchor.get(SCROLL_GOLD_COIN, 1_000_000)
            if exp_val < plan["gold"] + short_coin * c_p * 1.1:
                continue
        elif oid not in PRIORITY_SCARCE_EQUIP_IDS and plan["gold"] > exp_val * 1.5:
            continue
        if not spend_gold_and_coins(npc, plan["gold"], plan["coin"], db):
            continue
        for in_id, cnt in plan["consume"].items():
            bag_take(in_id, cnt)
        dq_progress(npc, "cr", 1, tick_id, db, rng, new_events)
        if out_it.get("kind") == "weapon":
            wx_c = wx_roll_py(rng, unid=True) if rng.random() < 0.14 else (wx_roll_py(rng) if rng.random() < 0.18 else None)
            self_bag_add(npc, oid, 0, plan["gives"], None, wx_c)
        else:
            aff = rng.choice(AFFIX_POOL) if (out_it.get("kind") == "armor" and rng.random() < 0.14) else None
            self_bag_add(npc, oid, 0, plan["gives"], aff)
        if shop_supply is not None:
            shop_supply[oid] = shop_supply.get(oid, 0) + max(1, int(plan["gives"]))
        out_name = db.items.get(r["out"], {}).get("name", r["outName"])
        if calc_expected_price(db, r["out"], 0, market) >= 350_000:
            ticker.append(f"⚒️【巧手鍛造】「{npc['name']}」湊齊材料打造出【{out_name}】！")
            new_events.append(f"剛去妖精森林找工匠做出了一件 {out_name}！")
        break

    # 裝備打造完成後才執行 NPC 寶石向上壓縮與過剩同階轉換（不搶佔當輪裝備配方用料）
    for src_g, dst_g, keep_g, ratio_g in (
        (40045, 40049, 15, 50),
        (40046, 40050, 0, 50),
        (40047, 40051, 0, 50),
    ):
        avail_g = bag_cnt(src_g) - keep_g
        batches_g = avail_g // ratio_g
        if batches_g > 0 and dst_g in db.items:
            bag_take(src_g, batches_g * ratio_g)
            self_bag_add(npc, dst_g, 0, batches_g, None)
            new_events.append(f"兌換提煉 {db.items[dst_g].get('name', f'#{dst_g}')} ×{batches_g}")

    for src_g, target_pool, keep_g, ratio_g in (
        (40051, (40049, 40050, 40048), 5, 20),
        (40053, (40052, 40054, 40055), 0, 20),
    ):
        avail_g = bag_cnt(src_g) - keep_g
        batches_g = avail_g // ratio_g
        if batches_g <= 0:
            continue
        valid_tgts = [gid for gid in target_pool if gid in db.items]
        if not valid_tgts:
            continue
        bag_take(src_g, batches_g * ratio_g)
        gained_map: dict[int, int] = {}
        for _ in range(batches_g):
            picked_g = min(valid_tgts, key=lambda gid: bag_cnt(gid))
            self_bag_add(npc, picked_g, 0, 1, None)
            gained_map[picked_g] = gained_map.get(picked_g, 0) + 1
        gained_txt = "、".join(
            f"{db.items[gid].get('name', f'#{gid}')}×{cnt_g}"
            for gid, cnt_g in gained_map.items()
        )
        src_nm = db.items.get(src_g, {}).get("name", f"#{src_g}")
        new_events.append(f"寶石轉換：{src_nm}×{batches_g * ratio_g} 換 {gained_txt}")


def _record_npc_trade(
    state: dict[str, Any] | None,
    buyer: dict[str, Any],
    seller: dict[str, Any],
    iid_t: int,
    nm_t: str,
    ench_t: int,
    qty_t: int,
    price_t: int,
    ratio_t: float,
    tax_rate: float = 0.10,
    aff_name: str | None = None,
    wx_tag_t: str | None = None,
    aff_mul_t: float | None = None,
    mcard_id: int | None = None,
    mcard_star: int | None = None,
) -> None:
    """執行 NPC 買賣金額轉移與交易稅銷毀，並寫入 state['tradeLog']。"""
    net_get = int(price_t * (1.0 - tax_rate))
    tax_paid = max(0, price_t - net_get)
    buyer["gold"] -= price_t
    seller["gold"] = min(TIER_GOLD_CAP[seller["tier"]], seller["gold"] + net_get)
    if state is None:
        return
    row: dict[str, Any] = {
        "t": int(state.get("tick", 0)),
        "bId": buyer["id"],
        "b": buyer["name"],
        "bt": buyer["tier"],
        "sId": seller["id"],
        "s": seller["name"],
        "st": seller["tier"],
        "id": iid_t,
        "nm": nm_t,
        "e": ench_t,
        "n": qty_t,
        "aff": aff_name,
        "wx": wx_tag_t,
        "affMul": aff_mul_t,
        "p": price_t,
        "tax": tax_paid,
        "r": round(ratio_t, 2),
    }
    if mcard_id is not None:
        row["mcard"] = mcard_id
        row["star"] = mcard_star
    state.setdefault("tradeLog", []).append(row)


def upgrade_npc_gear_and_enchant(
    npc: dict[str, Any],
    db: GameDatabase,
    market: dict[str, int],
    rng: random.Random,
    ticker: list[str],
    new_events: list[str],
    ench_bonus: int = 0,
    enchant_mood: float = 1.0,
    tick_id: int = 0,
    weapon_surge: bool = False,
    armor_surge: bool = False,
    all_npcs: list[dict[str, Any]] | None = None,
    state: dict[str, Any] | None = None,
) -> None:
    cls = npc["cls"]
    eq = npc["eq"]
    bag = npc["bag"]

    w_scr = f"{SCROLL_WEAPON_NORMAL}:0:"
    bw_scr = f"{SCROLL_WEAPON_BLESSED}:0:"
    a_scr = f"{SCROLL_ARMOR_NORMAL}:0:"
    ba_scr = f"{SCROLL_ARMOR_BLESSED}:0:"

    gold_reserve = 250_000
    starter_w_ids = set(db.startw.values())

    def _is_plain_starter(obj_d: dict[str, Any] | None) -> bool:
        if not obj_d or int(obj_d.get("id", 0)) not in starter_w_ids or obj_d.get("aff"):
            return False
        wx_d = obj_d.get("wx")
        return not (isinstance(wx_d, dict) and (wx_d.get("q") or wx_d.get("a")))

    def _slot_matches(it_d: dict[str, Any], target_slot: str) -> bool:
        sl = "weapon" if it_d["kind"] == "weapon" else it_d.get("slot", "armor")
        if sl == "ring":
            return target_slot in ("ring1", "ring2")
        return sl == target_slot

    def _has_bag_backup_for_slot(target_slot: str) -> bool:
        has_2h = "weapon" in eq and db.items.get(eq["weapon"].get("id"), {}).get("type") in TWO_HAND_WEAPONS
        if target_slot == "shield" and has_2h:
            return False
        for k_b, q_b in bag.items():
            if int(q_b or 0) <= 0:
                continue
            iid_b, _, _, _ = bag_key_parse(k_b)
            if not db.can_equip(cls, iid_b):
                continue
            if _slot_matches(db.items[iid_b], target_slot):
                return True
        return False

    def _equip_best_from_bag(slot_filter: set[str] | None = None) -> list[str]:
        """從背包挑更好的裝備換上（以可安全點到的安定值潛力比對）；可只檢查指定部位。"""
        equipped_slots: list[str] = []
        avail_gold = max(0, int(npc.get("gold", 0)) - gold_reserve)
        w_store_cost = max(1, _town_scroll_cost(db, "weapon"))
        a_store_cost = max(1, _town_scroll_cost(db, "armor"))
        extra_w = int(bag.get(w_scr, 0) or 0) + int(bag.get(bw_scr, 0) or 0) + avail_gold // w_store_cost
        extra_a = int(bag.get(a_scr, 0) or 0) + int(bag.get(ba_scr, 0) or 0) + avail_gold // a_store_cost
        for key in list(bag.keys()):
            if bag.get(key, 0) <= 0:
                continue
            iid, ench, aff_k, wx_o = bag_key_parse(key)
            if not db.can_equip(cls, iid):
                continue
            it = db.items[iid]
            slot = "weapon" if it["kind"] == "weapon" else it.get("slot", "armor")
            if slot == "ring":
                if slot_filter:
                    cand_rings = [rs for rs in ("ring1", "ring2") if rs in slot_filter]
                    if not cand_rings:
                        continue
                    slot = next((rs for rs in cand_rings if rs not in eq), cand_rings[0])
                else:
                    slot = "ring1" if "ring1" not in eq else "ring2"
            elif slot_filter and slot not in slot_filter:
                continue
            # 雙手武器不與盾共存
            if slot == "shield" and "weapon" in eq and db.items[eq["weapon"]["id"]].get("type") in TWO_HAND_WEAPONS:
                continue

            # 未鑑定武器自穿前先花金幣鑑定一次
            if wx_o and wx_o.get("q") and npc["gold"] >= 35_000:
                npc["gold"] -= 25_000
                wx_o = wx_roll_py(rng)
                avail_gold = max(0, int(npc.get("gold", 0)) - gold_reserve)
                extra_w = int(bag.get(w_scr, 0) or 0) + int(bag.get(bw_scr, 0) or 0) + avail_gold // w_store_cost
                extra_a = int(bag.get(a_scr, 0) or 0) + int(bag.get(ba_scr, 0) or 0) + avail_gold // a_store_cost
            extra_steps = extra_w if it["kind"] == "weapon" else extra_a
            bonus_new = (2.5 if aff_k else 0.0) + wx_power_bonus(wx_o)
            new_actual = db.item_power_score(cls, iid, ench) + bonus_new
            new_pot = db.item_potential_score(cls, iid, ench, extra_steps=extra_steps) + bonus_new
            cur = eq.get(slot)
            if cur:
                bonus_cur = (2.5 if cur.get("aff") else 0.0) + wx_power_bonus(cur.get("wx"))
                cur_actual = db.item_power_score(cls, cur["id"], cur.get("ench", 0)) + bonus_cur
                cur_pot = db.item_potential_score(cls, cur["id"], cur.get("ench", 0)) + bonus_cur
            else:
                cur_actual = -1.0
                cur_pot = -1.0
            should_swap = (new_pot > cur_pot + 0.5) or (abs(new_pot - cur_pot) <= 0.5 and new_actual > cur_actual + 0.5)
            if should_swap:
                bag[key] -= 1
                if bag[key] <= 0:
                    del bag[key]
                if cur:
                    # 若舊裝身上有怪物插卡，換裝時若付得出拔卡費則自動退回圖鑑
                    old_sk = ((npc.get("mcards") or {}).get("sock") or {}).pop(slot, None)
                    if old_sk:
                        g_tot = sum(db.mcard_unsock.get(int(c.get("s", 1)), (100_000, 5))[0] for c in old_sk)
                        c_tot = sum(db.mcard_unsock.get(int(c.get("s", 1)), (100_000, 5))[1] for c in old_sk)
                        if spend_gold_and_coins(npc, g_tot, c_tot, db):
                            own_mc = npc.setdefault("mcards", {"own": {}, "sock": {}}).setdefault("own", {})
                            for c in old_sk:
                                arr_mc = own_mc.setdefault(str(c["m"]), [0, 0, 0])
                                arr_mc[max(0, min(2, int(c.get("s", 1)) - 1))] += 1
                    # 初始無詞綴白武換下直接淘汰，不回背包擺攤
                    if not _is_plain_starter(cur):
                        cur_aff = {"k": cur["aff"]} if cur.get("aff") else None
                        self_bag_add(npc, cur["id"], cur.get("ench", 0), 1, cur_aff, cur.get("wx"))
                new_eq = {"id": iid, "ench": ench, "n": 1}
                if aff_k:
                    new_eq["aff"] = aff_k
                if wx_o and (wx_o.get("q") or wx_o.get("a")):
                    new_eq["wx"] = wx_o
                eq[slot] = new_eq
                if slot not in equipped_slots:
                    equipped_slots.append(slot)
                if slot == "weapon" and it.get("type") in TWO_HAND_WEAPONS and "shield" in eq:
                    sanitize_npc_two_hand(npc, db)
        return equipped_slots

    # A. 從背包挑更好的裝備換上
    _equip_best_from_bag()

    # B. 用打到/買到的卷軸衝裝：所有階層全身安定值以內皆一次補滿；過安定維持每 tick 各 1 次高風險衝裝

    def _take_or_buy_pre_safe_scroll(kind: str, allow_shop_buy: bool = True) -> tuple[bool, bool]:
        n_k = w_scr if kind == "weapon" else a_scr
        b_k = bw_scr if kind == "weapon" else ba_scr
        scr_cost = _town_scroll_cost(db, kind)
        if bag.get(n_k, 0) > 0:
            bag[n_k] -= 1
            if bag[n_k] <= 0:
                del bag[n_k]
            return True, False
        if allow_shop_buy and npc["gold"] >= scr_cost + gold_reserve:
            npc["gold"] -= scr_cost
            return True, False
        if bag.get(b_k, 0) > 0:
            bag[b_k] -= 1
            if bag[b_k] <= 0:
                del bag[b_k]
            return True, True
        return False, False

    def _enchant_to_safe(
        obj: dict[str, Any],
        kind: str,
        safe: int,
        allow_shop_buy: bool | None = None,
    ) -> None:
        if allow_shop_buy is None:
            allow_shop_buy = not (kind == "weapon" and _is_plain_starter(obj))
        while safe > 0 and obj.get("ench", 0) < safe:
            ok, blessed = _take_or_buy_pre_safe_scroll(kind, allow_shop_buy=allow_shop_buy)
            if not ok:
                break
            cur_e = obj.get("ench", 0)
            dq_progress(npc, "en", 1, tick_id, db, rng, new_events)
            p = _npc_enchant_step_prob(kind, cur_e, safe, blessed=blessed)
            if rng.random() < p:
                obj["ench"] = cur_e + 1
            else:
                break

    w_surge_extra = rng.randint(1, 3) if weapon_surge else 0
    a_surge_extra = rng.randint(1, 3) if armor_surge else 0

    def _bless_cap_for(kind: str, surge_extra: int = 0) -> int:
        mood_extra = 1 if enchant_mood >= 1.35 else 0
        if kind == "weapon":
            if npc["tier"] == "whale" or npc["gold"] >= 20_000_000 or enchant_mood >= 1.25:
                return ENCH_MAX_BW
            if npc["tier"] in ("regular", "scalper"):
                return min(ENCH_MAX_BW, 12 + ench_bonus + mood_extra + surge_extra)
            return min(ENCH_MAX_BW, 10 + surge_extra)
        if npc["tier"] in ("whale", "regular", "scalper") or enchant_mood >= 1.15:
            return ENCH_MAX_B
        return min(ENCH_MAX_B, (8 + surge_extra) if surge_extra > 0 else ENCH_MAX)

    def _oversafe_cfg(slot_key: str, kind: str) -> tuple[bool, int, str | None]:
        """過安定強化：安定值→安定值+1 改為 80% 一般卷 / 20% 祝福卷（於執行時擲骰）；其餘過安定區段強制只用祝福卷。"""
        obj = eq.get(slot_key)
        if not obj:
            return False, 0, None
        it = db.items.get(obj["id"], {})
        default_safe = 6 if kind == "weapon" else 4
        safe = max(0, int(it.get("safe", default_safe)))
        cur_e = obj.get("ench", 0)
        n_k = w_scr if kind == "weapon" else a_scr
        b_k = bw_scr if kind == "weapon" else ba_scr
        has_b = bag.get(b_k, 0) > 0
        surge_on = weapon_surge if kind == "weapon" else armor_surge
        s_extra = w_surge_extra if kind == "weapon" else a_surge_extra
        mood_extra = 1 if enchant_mood >= 1.35 else 0

        if safe == 0:
            base_cap_0 = 3 if (npc["tier"] == "whale" or npc["gold"] >= 30_000_000) else (2 if npc["tier"] in ("regular", "scalper") else 1)
            cap_0 = base_cap_0 + s_extra + ench_bonus + mood_extra
            if cur_e == 0:
                max_try = min(_bless_cap_for(kind, s_extra) if has_b else ENCH_MAX, cap_0)
                return surge_on, max_try, (n_k if cur_e < max_try else None)
            max_try = min(_bless_cap_for(kind, s_extra), cap_0) if has_b else 0
            use_key = b_k if (has_b and cur_e < max_try) else None
            return surge_on, max_try, use_key

        if kind == "weapon" and _is_plain_starter(obj):
            return surge_on, 0, None

        norm_cap = min(ENCH_MAX, safe + 1 + ench_bonus + mood_extra + s_extra)
        max_try = max(norm_cap, _bless_cap_for(kind, s_extra)) if has_b else norm_cap
        if cur_e < safe or cur_e >= max_try:
            return surge_on, max_try, None
        use_key = n_k if cur_e == safe else (b_k if has_b else None)
        return surge_on, max_try, use_key

    def _buy_best_from_market(slot_key: str, kind: str) -> bool:
        """背包無備品時，從其他 NPC 商店買入可負擔且相容的最佳裝備直接補穿。"""
        if not all_npcs:
            return False
        if slot_key == "shield" and "weapon" in eq and db.items.get(eq["weapon"].get("id"), {}).get("type") in TWO_HAND_WEAPONS:
            return False
        tax_rate_m = float(((state or {}).get("dailyEvent") or {}).get("taxRate", 0.10))
        buy_tol_m = max(1.15, float(TIER_BUY_TOL.get(npc["tier"], 1.0)))
        scr_n_key, scr_b_key = (w_scr, bw_scr) if kind == "weapon" else (a_scr, ba_scr)
        store_cost_m = max(1, _town_scroll_cost(db, kind))
        best: tuple[tuple[float, float, int], dict[str, Any], dict[str, Any], int, int, float, float] | None = None

        for seller in all_npcs:
            if seller["id"] == npc["id"]:
                continue
            for lst in seller.get("shop", []):
                if "mcard" in lst or int(lst.get("n", 0)) <= 0:
                    continue
                iid = int(lst.get("item", 0))
                if iid not in db.items or not db.can_equip(cls, iid):
                    continue
                it = db.items[iid]
                if not _slot_matches(it, slot_key):
                    continue
                lst_n = max(1, int(lst.get("n", 1)))
                sub_cost = int(lst["price"]) if lst_n == 1 else max(1, int(lst["price"]) // lst_n)
                if npc["gold"] < sub_cost + gold_reserve:
                    continue
                ench = int(lst.get("ench", 0))
                aff_mult_l = _listing_aff_mult(lst)
                est = max(1, int(calc_live_price(db, iid, ench, market, state or {}) * aff_mult_l))
                ratio = sub_cost / est
                if ratio > buy_tol_m:
                    continue
                avail_after = max(0, int(npc["gold"]) - sub_cost - gold_reserve)
                extra_steps = int(bag.get(scr_n_key, 0) or 0) + int(bag.get(scr_b_key, 0) or 0) + avail_after // store_cost_m
                lst_wx = lst.get("wx")
                wx_bonus = 3.5 if (isinstance(lst_wx, dict) and lst_wx.get("q")) else wx_power_bonus(lst_wx)
                bonus_new = (2.5 if lst.get("aff") else 0.0) + wx_bonus
                pot_s = db.item_potential_score(cls, iid, ench, extra_steps=extra_steps) + bonus_new
                act_s = db.item_power_score(cls, iid, ench) + bonus_new
                cand_key = (pot_s, act_s, -sub_cost)
                if best is None or cand_key > best[0]:
                    best = (cand_key, seller, lst, lst_n, sub_cost, ratio, aff_mult_l)

        if best is None:
            return False
        _, seller, lst, lst_n, sub_cost, ratio, aff_mult_l = best
        iid = int(lst["item"])
        ench = int(lst.get("ench", 0))
        aff_obj = lst.get("aff")
        aff_k = aff_obj.get("k") if isinstance(aff_obj, dict) else (aff_obj if isinstance(aff_obj, str) else None)
        lst_wx = lst.get("wx")
        wx_o = dict(lst_wx) if isinstance(lst_wx, dict) else None
        if wx_o and wx_o.get("q") and npc["gold"] >= sub_cost + 35_000 + gold_reserve:
            npc["gold"] -= 25_000
            wx_o = wx_roll_py(rng)

        if lst_n <= 1:
            seller["shop"] = [x for x in seller["shop"] if x["id"] != lst["id"]]
        else:
            lst["n"] = lst_n - 1
            lst["price"] = max(1, int(lst["price"]) - sub_cost)

        nm_t = db.items.get(iid, {}).get("name", f"#{iid}")
        wx_tag_t = _wx_short_tag(lst.get("wx"))
        _record_npc_trade(
            state, npc, seller, iid, nm_t, ench, 1, sub_cost, ratio, tax_rate=tax_rate_m,
            aff_name=aff_obj.get("name") if isinstance(aff_obj, dict) else None,
            wx_tag_t=wx_tag_t,
            aff_mul_t=round(aff_mult_l, 2) if aff_mult_l != 1.0 else None,
        )
        new_eq: dict[str, Any] = {"id": iid, "ench": ench, "n": 1}
        if aff_k:
            new_eq["aff"] = aff_k
        if wx_o and (wx_o.get("q") or wx_o.get("a")):
            new_eq["wx"] = wx_o
        eq[slot_key] = new_eq
        if iid in _GEAR_ITEM_IDS:
            coll = npc.setdefault("collSeen", [])
            if iid not in coll:
                coll.append(iid)
        if slot_key == "weapon" and db.items[iid].get("type") in TWO_HAND_WEAPONS and "shield" in eq:
            sanitize_npc_two_hand(npc, db)
        disp = f"+{ench} {nm_t}" if ench > 0 else nm_t
        new_events.append(f"向「{seller['name']}」買下【{disp}】({sub_cost:,}金)補穿！")
        if sub_cost >= 400_000:
            if wx_tag_t:
                disp = f"{disp}·{wx_tag_t}"
            ticker.append(f"💰【市集成交】「{npc['name']}」向「{seller['name']}」買下【{disp}】({sub_cost:,}金)！")
        return True

    def _recover_exploded_slot(slot_key: str, kind: str) -> None:
        """爆裝後統一補穿：先看背包 -> 再去市場買 -> 都沒有時防具不買、武器買新手+0，最後皆衝至安定值。"""
        _equip_best_from_bag({slot_key})
        if slot_key not in eq:
            _buy_best_from_market(slot_key, kind)
        if slot_key not in eq and kind == "weapon":
            sw_id = db.startw.get(cls, 172)
            sw_cost = int(db.shop_anchor.get(sw_id, 10_000))
            if npc["gold"] >= sw_cost:
                npc["gold"] -= sw_cost
            eq["weapon"] = {"id": sw_id, "ench": 0, "n": 1}
            if db.items.get(sw_id, {}).get("type") in TWO_HAND_WEAPONS and "shield" in eq:
                sanitize_npc_two_hand(npc, db)
        if slot_key in eq:
            _rep = eq[slot_key]
            _def_safe = 6 if kind == "weapon" else 4
            _rsafe = max(0, int(db.items.get(_rep["id"], {}).get("safe", _def_safe)))
            if _rsafe > 0:
                _enchant_to_safe(_rep, kind, _rsafe, allow_shop_buy=True)

    def _try_oversafe_slot(slot_key: str, kind: str) -> str:
        obj = eq.get(slot_key)
        if not obj:
            return "fail"
        surge_on, _, use_key = _oversafe_cfg(slot_key, kind)
        if not use_key:
            return "fail"
        if not surge_on and enchant_mood < 0.75 and rng.random() > enchant_mood:
            return "fail"
        it = db.items.get(obj["id"], {})
        default_safe = 6 if kind == "weapon" else 4
        safe = max(0, int(it.get("safe", default_safe)))
        cur_e = obj.get("ench", 0)
        stop_at = 2 if safe == 0 else (10 if kind == "weapon" else safe + 3)
        # 高強化見好就收：武器 >= +10、防具 >= 安定+3、安定0 >= +2 僅保留 10% 機率繼續衝（90% 見好就收停手，平時與加強衝皆適用，不扣額度）
        if cur_e >= stop_at and rng.random() >= 0.10:
            return "quit_ahead"
        b_k = bw_scr if kind == "weapon" else ba_scr
        # 安定值 → 安定值+1：80% 用一般卷，20% 用祝福卷（沒祝福卷則自動退回一般卷）
        if cur_e == safe and bag.get(b_k, 0) > 0 and rng.random() < 0.20:
            use_key = b_k
        blessed = use_key == b_k
        if bag.get(use_key, 0) > 0:
            bag[use_key] -= 1
            if bag[use_key] <= 0:
                del bag[use_key]
        elif not blessed:
            scr_cost = _town_scroll_cost(db, kind)
            if npc["gold"] < scr_cost + gold_reserve:
                return "fail"
            npc["gold"] -= scr_cost
        else:
            return "fail"
        dq_progress(npc, "en", 1, tick_id, db, rng, new_events)
        p = _npc_enchant_step_prob(kind, cur_e, safe, blessed=blessed)
        if rng.random() < p:
            obj["ench"] = cur_e + 1
            if obj["ench"] >= 7 or (safe == 0 and obj["ench"] >= 2):
                if kind == "weapon":
                    tag_w = "✨【神兵問世】" if obj["ench"] >= 10 else "🔥【衝裝成功】"
                    ticker.append(f"{tag_w}「{npc['name']}」將【+{obj['ench']} {it['name']}】強化成功！")
                    new_events.append(f"剛把 {it['name']} 衝到 +{obj['ench']}，心情超好！")
                else:
                    ticker.append(f"✨【防具神話】「{npc['name']}」強化出【+{obj['ench']} {it.get('name', '防具')}】！")
            return "ok"
        if kind == "weapon":
            ticker.append(f"💥【化為光影】「{npc['name']}」衝 +{cur_e+1} {it['name']} 失敗爆掉了……")
            new_events.append(f"剛衝 +{cur_e+1} {it['name']} 爆了，正在奇岩發呆療傷…")
        else:
            arm_nm = it.get("name", "防具")
            if cur_e >= 6 or (safe == 0 and cur_e >= 2):
                ticker.append(f"💥【化為光影】「{npc['name']}」衝 +{cur_e+1} {arm_nm} 失敗爆掉了……")
            new_events.append(f"剛衝 +{cur_e+1} {arm_nm} 爆掉了…")
        del eq[slot_key]
        ((npc.get("mcards") or {}).get("sock") or {}).pop(slot_key, None)
        _recover_exploded_slot(slot_key, kind)
        return "fail"

    # B1. 先將身上武器與所有可安全強化防具補滿至安定值（全員皆點滿）
    w_obj = eq.get("weapon")
    if w_obj:
        w_safe = max(0, int(db.items.get(w_obj["id"], {}).get("safe", 6)))
        _enchant_to_safe(w_obj, "weapon", w_safe)

    arm_slots = [s for s in eq.keys() if s != "weapon"]
    for _sl in arm_slots:
        _a_obj = eq.get(_sl)
        if not _a_obj:
            continue
        _asafe = max(0, int(db.items.get(_a_obj["id"], {}).get("safe", 4)))
        if _asafe > 0:
            _enchant_to_safe(_a_obj, "armor", _asafe)

    # B2. 過安定高風險強化：武/防皆套用防裸奔保護；防具觸發 90% 見好就收停手者跳過且不扣額度
    w_attempts = rng.randint(2, 4) if weapon_surge else 1
    for _ in range(w_attempts):
        if "weapon" not in eq or not (npc["gold"] >= 3_000_000 or _has_bag_backup_for_slot("weapon")):
            break
        if _try_oversafe_slot("weapon", "weapon") != "ok":
            break

    a_attempts = rng.randint(2, 4) if armor_surge else 1
    skipped_arm_slots: set[str] = set()
    done_a = 0
    while done_a < a_attempts:
        over_arm_slots = [
            _sl for _sl in arm_slots
            if _sl in eq
            and _sl not in skipped_arm_slots
            and (npc["gold"] >= 3_000_000 or _has_bag_backup_for_slot(_sl))
            and _oversafe_cfg(_sl, "armor")[2] is not None
        ]
        if not over_arm_slots:
            break
        _picked_arm = rng.choice(over_arm_slots)
        _arm_res = _try_oversafe_slot(_picked_arm, "armor")
        if _arm_res == "quit_ahead":
            skipped_arm_slots.add(_picked_arm)
            continue
        if _arm_res == "fail":
            skipped_arm_slots.add(_picked_arm)
        done_a += 1


def scalper_gamble_resell_gear(
    npc: dict[str, Any],
    db: GameDatabase,
    market: dict[str, int],
    rng: random.Random,
    ticker: list[str],
) -> None:
    """奇岩商人偶爾拿背包多餘白／藍裝或安定 0 飾品（戒/鍊/耳/臂甲），優先吃背包祝福券、沒有才用一般卷賭強化轉賣（最高 +9）"""
    if npc["tier"] != "scalper" or npc["gold"] < 5_000_000 or rng.random() >= 0.28:
        return
    bag = npc.get("bag") or {}
    cands: list[tuple[str, int, int, str, dict[str, Any] | None, int, dict[str, Any]]] = []
    for key, cnt in list(bag.items()):
        if cnt <= 0:
            continue
        iid, ench, aff_k, wx_o = bag_key_parse(key)
        if iid in db.no_sell or iid in db.no_drop or iid == 172:
            continue
        it = db.items.get(iid)
        if not it or it.get("kind") not in ("weapon", "armor"):
            continue
        safe = int(it.get("safe", 6 if it.get("kind") == "weapon" else 4))
        if safe < 0 or ench > safe + 1:
            continue
        est = calc_expected_price(db, iid, ench, market)
        if safe > 0 and est < 25_000:
            continue
        cands.append((key, iid, ench, aff_k, wx_o, safe, it))
    if not cands:
        return

    cands.sort(key=lambda c: (bag.get(c[0], 0), calc_expected_price(db, c[1], c[2], market)), reverse=True)
    key, iid, cur_e, aff_k, wx_o, safe, it = rng.choice(cands[: min(5, len(cands))])
    kind = it.get("kind", "armor")
    b_scr_k = f"{SCROLL_WEAPON_BLESSED if kind == 'weapon' else SCROLL_ARMOR_BLESSED}:0:"
    n_scr_k = f"{SCROLL_WEAPON_NORMAL if kind == 'weapon' else SCROLL_ARMOR_NORMAL}:0:"
    scr_cost = _town_scroll_cost(db, kind)
    if (
        int(bag.get(b_scr_k, 0) or 0) <= 0
        and int(bag.get(n_scr_k, 0) or 0) <= 0
        and npc["gold"] < scr_cost * 3 + 2_000_000
    ):
        return

    bag[key] -= 1
    if bag[key] <= 0:
        del bag[key]

    start_e = cur_e
    exploded = False
    while True:
        if cur_e >= ENCH_MAX:
            break
        if cur_e >= safe + 1:
            cont_p = 0.45 if safe == 0 else 0.52
            if cur_e >= safe + 2:
                cont_p = (0.35 if safe == 0 else 0.42) * (0.62 ** (cur_e - (safe + 2)))
            if rng.random() >= cont_p:
                break
        if npc["gold"] < 2_000_000:
            break
        if int(bag.get(b_scr_k, 0) or 0) > 0:
            bag[b_scr_k] -= 1
            if bag[b_scr_k] <= 0:
                del bag[b_scr_k]
            blessed = True
        elif int(bag.get(n_scr_k, 0) or 0) > 0:
            bag[n_scr_k] -= 1
            if bag[n_scr_k] <= 0:
                del bag[n_scr_k]
            blessed = False
        else:
            if npc["gold"] < scr_cost + 2_000_000:
                break
            npc["gold"] -= scr_cost
            blessed = False
        p = _npc_enchant_step_prob(kind, cur_e, safe, blessed=blessed)
        if rng.random() < p:
            cur_e += 1
        elif cur_e >= safe:
            exploded = True
            break

    if not exploded:
        aff_obj = next((a for a in AFFIX_POOL if a["k"] == aff_k), None) if aff_k else None
        self_bag_add(npc, iid, cur_e, 1, aff_obj, wx_o)
        if cur_e > start_e and ((safe == 0 and cur_e >= 2) or (safe > 0 and cur_e >= safe + 2)):
            ticker.append(f"🎲【商人加工】「{npc['name']}」拿庫存試手氣，點出【+{cur_e} {it['name']}】上架轉賣！")
    elif cur_e >= max(1, safe + 1):
        ticker.append(f"💥【加工成灰】「{npc['name']}」將庫存 {it['name']} 衝 +{cur_e+1} 失敗蒸發……")


USELESS_CONSUMABLE_IDS: frozenset[int] = frozenset({40100, 40079, 40017, 40025, 240074, 240087})
CONSUMABLE_OVERFLOW_CAPS: dict[int, int] = {
    40013: 120, 40014: 120, 40015: 120, 40016: 120, 40018: 120, 40068: 120,
    40010: 200, 40011: 200, 40012: 200,
    40089: 20,
}


def _is_useless_etc_item(db: GameDatabase, iid: int) -> bool:
    """判斷是否為無配方、無實戰／消耗用途的雜物、食物、箭矢、無用卷藥或純賣錢道具（禁止上架、直接變現）。"""
    if iid in USELESS_CONSUMABLE_IDS:
        return True
    if iid in (GOLD_ID, 49500, SCROLL_GOLD_COIN, 84072, 40070):
        return False
    it = db.items.get(iid)
    if not it or it.get("kind") != "etc":
        return False
    if it.get("type") in ("potion", "scroll", "spellbook", "gem", "chest", "coin", "bar", "petitem"):
        return False
    return iid not in db.recipe_inputs


def _liquidate_useless_etc_gold(db: GameDatabase, iid: int, qty: int, market: dict[str, int]) -> int:
    return _system_sell_unit_price(db, iid, 0, market) * max(1, qty)


def _listing_aff_mult(lst: dict[str, Any]) -> float:
    """回傳掛單商品的詞綴／神話估值倍率，讓買方比價與流拍估價與賣方定價口徑一致。"""
    wx = lst.get("wx")
    if isinstance(wx, dict) and (wx.get("q") or wx.get("a")):
        return wx_price_mult(wx)
    return 1.18 if lst.get("aff") else 1.0


def _wx_short_tag(wx: Any) -> str | None:
    if not isinstance(wx, dict):
        return None
    if wx.get("q"):
        return "未鑑定"
    a_list = wx.get("a") or []
    if not a_list:
        return None
    r = int(wx.get("r") or 1)
    tier_lbl = "神話3階" if r >= 3 else ("神話2階" if r == 2 else "神話1階")
    parts: list[str] = []
    for row in (wx.get("t") or []):
        if isinstance(row, (list, tuple)) and row:
            lbl = str(row[0] or "").strip()
            val = str(row[1] or "").strip() if len(row) > 1 else ""
            if lbl:
                parts.append(f"{lbl} {val}".strip())
    if not parts:
        for pair in a_list:
            if isinstance(pair, (list, tuple)) and pair:
                k = str(pair[0])
                v = pair[1] if len(pair) > 1 else ""
                d = WX_BYK_PY.get(k)
                if d:
                    val_s = "每場 1 次" if k == "orLife" else f"{d[6]}{v}{d[5]}"
                    parts.append(f"{d[1]} {val_s}".strip())
                else:
                    parts.append(f"{k} {v}".strip())
    return f"{tier_lbl}｜{' · '.join(parts)}" if parts else tier_lbl


def _shop_stack_cap_for_unit_price(unit_p: int) -> int | None:
    """依實際上架單價限制單格堆疊上限：>100萬最多3個、30萬~100萬最多6個、5萬~30萬最多20個、其餘不限。"""
    if unit_p > 1_000_000:
        return 3
    if unit_p >= 300_000:
        return 6
    if unit_p >= 50_000:
        return 20
    return None


def _active_scroll_surges(state: dict[str, Any] | None, tick_id: int) -> tuple[bool, bool]:
    """回傳 (武器強化衝刺啟用中, 防具強化衝刺啟用中)。"""
    su = (state or {}).get("scrollSurgeUntil") or {}
    try:
        w_on = tick_id < int(su.get("weapon", 0) or 0)
    except Exception:
        w_on = False
    try:
        a_on = tick_id < int(su.get("armor", 0) or 0)
    except Exception:
        a_on = False
    return w_on, a_on


def restock_npc_shop(
    npc: dict[str, Any],
    db: GameDatabase,
    market: dict[str, int],
    rng: random.Random,
    tick_id: int,
    state: dict[str, Any],
    new_events: list[str] | None = None,
) -> None:
    shop: list[dict[str, Any]] = npc.setdefault("shop", [])
    HIGH_VALUE_KEEP = 5_000_000
    w_surge, a_surge = _active_scroll_surges(state, tick_id)
    starter_w_ids_rest = set(db.startw.values())
    junk_sold: list[tuple[str, int]] = []
    junk_gold = 0
    discarded_items: list[tuple[str, int]] = []
    # 移除或處理掛太久沒賣掉的舊貨：
    # 1) 48~59 ticks 打 9 折促銷；
    # 2) 第 1 次滿 60 ticks 沒賣掉 → 打折 (65%，不破保底 55%) 重新上架；
    # 3) 重掛滿 60 ticks 仍沒賣掉 → 估值 >= 500 萬保留回背包，其餘直接賣遊戲商店回收
    kept: list[dict[str, Any]] = []
    for lst in shop:
        if "mcard" not in lst and int(lst.get("item", 0)) in starter_w_ids_rest and not lst.get("aff") and not lst.get("wx"):
            _sid = int(lst["item"])
            _se = int(lst.get("ench", 0))
            _snm = (db.items.get(_sid) or {}).get("name", f"#{_sid}")
            discarded_items.append((f"+{_se} {_snm}" if _se > 0 else _snm, int(lst.get("n", 1))))
            continue
        if "mcard" not in lst and _is_useless_etc_item(db, int(lst.get("item", 0))):
            _jid = int(lst["item"])
            _jn = int(lst.get("n", 1))
            cash = _liquidate_useless_etc_gold(db, _jid, _jn, market)
            npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + cash)
            _jnm = (db.items.get(_jid) or {}).get("name", f"#{_jid}")
            junk_sold.append((_jnm, _jn))
            junk_gold += cash
            continue
        is_scalper_shop = npc["tier"] == "scalper"
        disc_age = 24 if is_scalper_shop else 48
        relist_age = 36 if is_scalper_shop else 60
        age = tick_id - lst.get("tick", tick_id)
        if age >= disc_age:
            is_mc = "mcard" in lst
            mk = f"mc_{lst['mcard']}_{lst.get('star', 1)}" if is_mc else f"{lst['item']}_{lst.get('ench', 0)}"
            state.setdefault("unsoldPress", {})[mk] = state.get("unsoldPress", {}).get(mk, 0) + 1
            if is_mc:
                est_l = mcard_expected_price(db, int(lst["mcard"]), int(lst.get("star", 1)), state) * max(1, lst.get("n", 1))
            else:
                est_l = int(calc_live_price(db, lst["item"], lst.get("ench", 0), market, state) * _listing_aff_mult(lst)) * max(1, lst.get("n", 1))
            scalper_direct_clear = (
                is_scalper_shop
                and age >= relist_age
                and not is_mc
                and est_l < 1_000_000
                and not lst.get("wx")
                and not (db.items.get(int(lst.get("item", 0))) or {}).get("lg")
            )
            if age < relist_age:
                floor_r = 0.75 if is_scalper_shop else 0.72
                floor_p = max(50, int(est_l * floor_r))
                lst["price"] = max(floor_p, int(lst["price"] * 0.90))
                kept.append(lst)
            elif not lst.get("relisted") and not scalper_direct_clear:
                relist_floor = max(50, int(est_l * 0.55))
                lst["price"] = max(relist_floor, int(round(lst["price"] * 0.65 / 5.0) * 5))
                lst["tick"] = tick_id
                lst["relisted"] = True
                kept.append(lst)
            else:
                if is_mc:
                    own_mc = npc.setdefault("mcards", {"own": {}, "sock": {}}).setdefault("own", {})
                    mc_arr = own_mc.setdefault(str(lst["mcard"]), [0, 0, 0])
                    mc_s = max(1, min(3, int(lst.get("star", 1))))
                    mc_arr[mc_s - 1] = int(mc_arr[mc_s - 1]) + max(1, int(lst.get("n", 1)))
                elif est_l >= HIGH_VALUE_KEEP:
                    self_bag_add(npc, lst["item"], lst.get("ench", 0), lst.get("n", 1), lst.get("aff"), lst.get("wx"))
                else:
                    # 估值未達 500 萬且重掛仍流拍（或商人滿 36 ticks 未售出之一般商品）：直接賣商店回收換現金
                    _eiid = int(lst.get("item", 0))
                    _eench = int(lst.get("ench", 0))
                    _eqty = max(1, int(lst.get("n", 1)))
                    _est_u = max(1, est_l // _eqty)
                    vendor_gold = _system_sell_unit_price(db, _eiid, _eench, market, est_override=_est_u) * _eqty
                    npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + vendor_gold)
                    if new_events is not None:
                        _enm = (db.items.get(_eiid) or {}).get("name", f"#{_eiid}")
                        _elbl = f"+{_eench} {_enm}" if _eench > 0 else _enm
                        new_events.append(f"🏪【系統回收】流拍「{_elbl}」×{_eqty} 賣商店 (+{vendor_gold:,}金)")
        else:
            kept.append(lst)

    # 拆回既有巨無霸舊掛單：超過單價對應上限 (3/6/20) 的堆疊保留上限於架上，溢出數量退回背包待分批重上架
    for lst in kept:
        if "mcard" in lst:
            continue
        old_n = int(lst.get("n", 1))
        if old_n <= 1:
            continue
        liid = int(lst.get("item", 0))
        if (db.items.get(liid) or {}).get("kind") != "etc":
            continue
        unit_p_old = int(lst.get("price", 0)) // old_n
        cap_old = _shop_stack_cap_for_unit_price(unit_p_old)
        if cap_old is not None and old_n > cap_old:
            excess_n = old_n - cap_old
            lst["n"] = cap_old
            lst["price"] = max(35, int(round(int(lst["price"]) * cap_old / old_n / 5.0) * 5))
            self_bag_add(npc, liid, lst.get("ench", 0), excess_n, lst.get("aff"), lst.get("wx"))

    shop[:] = kept

    max_slots = 15 if npc["tier"] == "scalper" else 11 if npc["tier"] == "whale" else 9 if npc["tier"] == "regular" else 8
    bag = npc["bag"]
    lo_m, hi_m = TIER_SELL_MULT[npc["tier"]]

    # 先統計背包內多餘未鑲嵌之怪物卡（優先上架多餘 3★；僅在全身插槽已滿 3★ 後才釋出零散 2★，避免提早賣光 2★ 合成種子）
    mcard_cands: list[tuple[int, int]] = []
    if db.mcards_cat:
        own_mc = (npc.get("mcards") or {}).get("own") or {}
        sock_mc = (npc.get("mcards") or {}).get("sock") or {}
        eq_now = npc.get("eq") or {}
        all_ge3 = bool(eq_now) and all(
            len(sock_mc.get(sl) or []) >= lim and all(int(c.get("s", 1)) >= 3 for c in (sock_mc.get(sl) or [])[:lim])
            for sl, lim in db.msock_slots.items()
            if sl in eq_now
        )
        for mk, arr in own_mc.items():
            if not isinstance(arr, list) or len(arr) < 3:
                continue
            mid = int(mk)
            if mid not in db.mcard_by_id:
                continue
            if int(arr[2]) > 0 and not any(s.get("mcard") == mid and int(s.get("star", 1)) == 3 for s in shop):
                mcard_cands.append((mid, 3))
            elif (
                int(arr[1]) == 1
                and all_ge3
                and not any(s.get("mcard") == mid and int(s.get("star", 1)) == 2 for s in shop)
            ):
                mcard_cands.append((mid, 2))
        mcard_cands.sort(key=lambda x: (x[1], mcard_expected_price(db, x[0], x[1], state)), reverse=True)
    reserve_mc_slots = min(2, len(mcard_cands))
    bag_slot_cap = max(0, max_slots - reserve_mc_slots)
    mc_total_cap = max_slots
    if npc["tier"] == "scalper":
        # 奇岩商人一般背包補貨上限壓在 10 格（總格數上限 12 格，保留低掃套利空間，避免 >=13 格觸發禁掃鎖死）
        bag_slot_cap = min(bag_slot_cap, 10)
        mc_total_cap = 12

    # 奸商優先高價／高流通品擺滿 15 格，避免貨架被便宜雜物卡死；一般玩家保留 1-2 張捲自用，其餘賣掉換金幣
    keys = list(bag.keys())
    if npc["tier"] == "scalper":
        # 背包爆倉過多 (>45 種) 時，商人會將過剩低流動普通庫存批發變現 (45%)，防止死貨卡住現金
        if len(keys) > 45:
            rng.shuffle(keys)
            while len(keys) > 40:
                dk = keys.pop()
                dc = bag.get(dk, 0)
                if dc <= 0:
                    continue
                di, de, _, _ = bag_key_parse(dk)
                if di in db.items and di not in db.no_sell and di not in db.no_drop and not db.items[di].get("lg") and not (npc["cls"] != "ill" and db.items[di].get("type") == "kiringku"):
                    d_est = calc_expected_price(db, di, de, market)
                    if d_est < 350_000:
                        d_unit = _system_sell_unit_price(db, di, de, market, est_override=d_est)
                        npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + d_unit * dc)
                        del bag[dk]
        keys = list(bag.keys())
        keys.sort(
            key=lambda k: calc_expected_price(db, int(k.split(":")[0]), int(k.split(":")[1]), market) * rng.uniform(0.65, 1.35),
            reverse=True,
        )
    else:
        rng.shuffle(keys)

    # 全職業背包裝備溢出清倉：多餘未穿戴裝備超過 16 件時，優先從最低價 +0 無詞綴裝直接賣遊戲商店（>= 500 萬保留）
    gear_entries: list[tuple[int, int, str, int, int, int]] = []
    total_bag_gear = 0
    for gk in list(bag.keys()):
        g_cnt = int(bag.get(gk, 0) or 0)
        if g_cnt <= 0:
            continue
        gi, ge, ga_k, g_wx = bag_key_parse(gk)
        g_it = db.items.get(gi)
        if not g_it or g_it.get("kind") not in ("weapon", "armor"):
            continue
        total_bag_gear += g_cnt
        if gi in db.no_sell or gi in db.no_drop or g_it.get("lg") or (npc["cls"] != "ill" and g_it.get("type") == "kiringku"):
            continue
        g_est = int(calc_expected_price(db, gi, ge, market) * wx_price_mult(g_wx))
        if g_est >= HIGH_VALUE_KEEP:
            continue
        prio = 0 if (ge == 0 and not ga_k and not g_wx) else 1
        gear_entries.append((prio, g_est, gk, g_cnt, gi, ge))
    if total_bag_gear > 16 and gear_entries:
        gear_entries.sort(key=lambda x: (x[0], x[1]))
        to_trim = total_bag_gear - 16
        for _, g_est, gk, g_cnt, gi, ge in gear_entries:
            if to_trim <= 0:
                break
            sell_c = min(g_cnt, to_trim)
            g_unit = _system_sell_unit_price(db, gi, ge, market, est_override=g_est)
            npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + g_unit * sell_c)
            bag[gk] -= sell_c
            if bag[gk] <= 0:
                del bag[gk]
            to_trim -= sell_c
        keys = [k for k in keys if k in bag]

    # 先整包掃完禁品／停產／初始無詞綴白武／無用途雜物與消耗品，避免貨架滿格提早 break 造成漏清
    purged_map = state.get("purgedShopIds") or {}
    clean_keys: list[str] = []
    for key in keys:
        cnt = bag.get(key, 0)
        if cnt <= 0:
            continue
        iid, ench, aff_k, wx_o = bag_key_parse(key)
        it = db.items.get(iid)
        if not it or iid in db.no_sell or iid in db.no_drop:
            if it and iid != GOLD_ID:
                discarded_items.append((it.get("name", f"#{iid}"), cnt))
            bag.pop(key, None)
            continue
        if str(iid) in purged_map and ench <= int(purged_map[str(iid)]) and not wx_o and not it.get("lg") and not _is_lifesteal_gear(db, iid, wx_o):
            _dlbl = f"+{ench} {it['name']}" if ench > 0 else it["name"]
            discarded_items.append((_dlbl, cnt))
            del bag[key]
            continue
        if iid in starter_w_ids_rest and not aff_k and not wx_o:
            _slbl = f"+{ench} {it['name']}" if ench > 0 else it["name"]
            discarded_items.append((_slbl, cnt))
            del bag[key]
            continue
        base_est = calc_expected_price(db, iid, ench, market)
        if _is_useless_etc_item(db, iid) or (base_est < 300 and it.get("kind") == "etc" and it.get("type") not in ("material", "gem", "scroll", "spellbook", "arrow")):
            _vcash = _liquidate_useless_etc_gold(db, iid, cnt, market)
            npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + _vcash)
            junk_sold.append((it.get("name", f"#{iid}"), cnt))
            junk_gold += _vcash
            del bag[key]
            continue
        # 奇岩商人過濾無人問津的低價 +0 普通白／藍裝（safe > 0、無詞綴、非神話傳奇、非奇古獸、市價 < 25 萬）：不佔貨架格直接變現
        if (
            npc["tier"] == "scalper"
            and it.get("kind") in ("weapon", "armor")
            and ench == 0
            and not aff_k
            and not wx_o
            and not it.get("lg")
            and it.get("type") != "kiringku"
            and int(it.get("safe", 6 if it.get("kind") == "weapon" else 4)) > 0
            and base_est < 250_000
        ):
            _sc_cash = _system_sell_unit_price(db, iid, ench, market, est_override=base_est) * cnt
            npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], npc["gold"] + _sc_cash)
            junk_sold.append((it.get("name", f"#{iid}"), cnt))
            junk_gold += _sc_cash
            del bag[key]
            continue
        clean_keys.append(key)

    # 非幻術師 NPC 開箱或打到的奇古獸優先釋出上架（不讓它卡在滿包雜物後排，必要時把架上最便宜的非奇古獸雜貨退回背包騰出格位）
    if npc["cls"] != "ill":
        kir_keys = [k for k in clean_keys if (db.items.get(int(k.split(":")[0])) or {}).get("type") == "kiringku"]
        if kir_keys:
            kir_set = set(kir_keys)
            clean_keys = kir_keys + [k for k in clean_keys if k not in kir_set]
            need_kir = 0
            for kk in kir_keys:
                ki, ke, _, kw = bag_key_parse(kk)
                k_lim = 1 if (ke == 0 and not kw) else 2
                k_same = sum(1 for s in shop if s.get("item") == ki and s.get("ench", 0) == ke and bool(s.get("wx")) == bool(kw))
                if k_same < k_lim:
                    need_kir += 1
            free_slots = max(0, bag_slot_cap - len(shop))
            evict_need = max(0, need_kir - free_slots)
            if evict_need > 0 and shop:
                evict_cands = [
                    s for s in shop
                    if "mcard" not in s
                    and not (db.items.get(int(s.get("item", 0))) or {}).get("lg")
                    and (db.items.get(int(s.get("item", 0))) or {}).get("type") != "kiringku"
                ]
                evict_cands.sort(key=lambda s: int(s.get("price", 0)))
                evict_ids = {s["id"] for s in evict_cands[:evict_need]}
                if evict_ids:
                    new_shop: list[dict[str, Any]] = []
                    for s in shop:
                        if s["id"] in evict_ids:
                            self_bag_add(npc, s["item"], s.get("ench", 0), s.get("n", 1), s.get("aff"), s.get("wx"))
                        else:
                            new_shop.append(s)
                    shop[:] = new_shop

    for key in clean_keys:
        cnt = bag.get(key, 0)
        if cnt <= 0:
            continue
        iid, ench, aff_k, wx_o = bag_key_parse(key)
        it = db.items.get(iid)
        if not it:
            continue

        # 無用途雜物／食物／箭矢／過低價值道具已在前段清完
        base_est = calc_expected_price(db, iid, ench, market)
        est = calc_live_price(db, iid, ench, market, state)

        def _pick_stack_sell(avail_n: int) -> int:
            pool = [20, 50, 100, 200] if avail_n >= 100 else [2, 5, 10, 25, 50, 100, 200]
            return min(avail_n, rng.choice(pool))

        # 藥水、卷軸、材料、寶石（含配方原料）無論高低單價皆套用合理批發上架；
        # 強化捲一般自留 2 張，加強衝期間自留拉高至 4 張（休閒保留 2 張）；輔助藥水自留最多 10 瓶備戰（非本職二段藥水全數上架賣掉）
        keep_scroll_npc = npc["tier"] in ("whale", "regular", "scalper")
        sec_self_id = _npc_sec_pot_id(npc["cls"])
        is_w_scr = iid in (SCROLL_WEAPON_NORMAL, SCROLL_WEAPON_BLESSED)
        is_a_scr = iid in (SCROLL_ARMOR_NORMAL, SCROLL_ARMOR_BLESSED)
        if is_w_scr or is_a_scr:
            surge_on = w_surge if is_w_scr else a_surge
            keep_scr = (4 if keep_scroll_npc else 2) if surge_on else (2 if keep_scroll_npc else 0)
            if keep_scr > 0:
                if cnt <= keep_scr:
                    continue
                sell_n = _pick_stack_sell(cnt - keep_scr)
            else:
                sell_n = _pick_stack_sell(cnt)
        elif iid in (40013, 40018, 40015, sec_self_id):
            keep_buf = 5 if (iid == 40018 and npc["tier"] in ("casual", "scalper")) else BUFF_POTION_MAX_CARRY
            if cnt <= keep_buf:
                continue
            surplus_b = cnt - keep_buf
            b_pool = [5, 10, 20, 50] if surplus_b >= 20 else [1, 2, 5, 10]
            sell_n = min(surplus_b, rng.choice(b_pool))
        elif iid in (40014, 40016, 40068):
            # 非本職二段加速直接上架賣給有需要的 NPC
            s_pool = [5, 10, 20] if cnt >= 20 else [1, 2, 5, 10]
            sell_n = min(cnt, rng.choice(s_pool))
        elif iid == 40089:
            # 復活卷軸固定自留 5 張戰備，多餘正常小疊擺攤（後續超過 20 張上限者由系統回收）
            if cnt <= 5:
                continue
            sell_n = min(cnt - 5, rng.choice([2, 5, 10]))
        elif iid in (40010, 40011, 40012):
            keep_heal = 30 if npc["tier"] == "scalper" else 60
            if cnt <= keep_heal:
                continue
            sell_n = min(cnt - keep_heal, rng.choice([5, 10, 20, 50]))
        elif it.get("kind") != "etc":
            sell_n = 1
        elif iid == 40044:
            # 鑽石優先留滿 50 顆壓縮成品質鑽石，不把未滿 50 的零散鑽石上架賣掉
            if cnt < 50:
                continue
            sell_n = _pick_stack_sell(cnt - 49)
        elif it.get("type") in ("potion", "scroll", "material", "gem") or iid in db.recipe_inputs:
            sell_n = _pick_stack_sell(cnt)
        elif base_est >= 100_000:
            sell_n = 1 if cnt == 1 else min(cnt, rng.choice([1, 2]))
        elif base_est >= 15_000:
            sell_n = min(cnt, rng.choice([1, 2, 3, 5]))
        else:
            sell_n = _pick_stack_sell(cnt)

        if len(shop) >= bag_slot_cap:
            break

        # 非堆疊品逐件上架
        if it.get("kind") == "etc" and not it.get("stack", 1):
            sell_n = 1

        # 防止同一 NPC 同品項擺太多格（消耗品與普通+0裝備最多 1 格；高強化或帶神話詞綴裝最多 2 格）
        same_cnt = sum(
            1 for s in shop
            if s.get("item") == iid and s.get("ench", 0) == ench and bool(s.get("wx")) == bool(wx_o)
        )
        if same_cnt >= (1 if (it.get("kind") == "etc" or (ench == 0 and not wx_o)) else 2):
            continue

        mult = rng.uniform(lo_m, hi_m)
        ai_macro_sell = float(((state.get("aiMacro") or {}).get("sellUrgency", 1.0)))
        shop_bias_s = str((npc.get("aiDir") or {}).get("shopBias", "")).lower()
        bias_mul = 0.86 if shop_bias_s == "dump" else (1.12 if shop_bias_s == "hoard" else 1.0)
        if npc["tier"] in ("casual", "regular"):
            mult *= float((state.get("dailyEvent") or {}).get("sellUrgency", 1.0)) * ai_macro_sell * bias_mul
        else:
            mult *= (0.5 + 0.5 * ai_macro_sell) * bias_mul
        aff_bonus = _listing_aff_mult({"wx": wx_o, "aff": aff_k})
        unit_price = max(35, int(round(est * mult * aff_bonus / 5.0) * 5))
        # 若為鎮上 NPC 商店常駐無限販售品，價格不應高過商店原價的 94%
        if iid in db.shop_anchor and it.get("kind") == "etc":
            unit_price = min(unit_price, max(10, int(db.shop_anchor[iid] * (0.95 if npc["tier"] == "scalper" else 0.88))))
        if it.get("kind") == "etc":
            stack_cap = _shop_stack_cap_for_unit_price(unit_price)
            if stack_cap is not None and sell_n > stack_cap:
                sell_n = stack_cap
        if iid in (172, 40743, 40319):  # 不賣新手白弓/箭/精靈玉垃圾
            del bag[key]
            continue

        seq = state["nextSeq"]
        state["nextSeq"] += 1
        listing: dict[str, Any] = {
            "id": f"w_{seq}",
            "item": iid,
            "ench": ench,
            "n": sell_n,
            "price": unit_price * sell_n,
            "tick": tick_id,
        }
        if aff_k:
            aff_obj = next((a for a in AFFIX_POOL if a["k"] == aff_k), None)
            if aff_obj:
                listing["aff"] = aff_obj
        if wx_o:
            listing["wx"] = wx_o
        shop.append(listing)
        bag[key] -= sell_n
        if bag[key] <= 0:
            del bag[key]

    # 上架多餘未鑲嵌怪物卡（先扣庫存再進個人商店，與道具同樣依 tier 溢價／折價定價）
    if mcard_cands and len(shop) < mc_total_cap:
        own_mc = (npc.get("mcards") or {}).get("own") or {}
        for mid, star in mcard_cands:
            if len(shop) >= mc_total_cap:
                break
            arr = own_mc.get(str(mid))
            if not arr or int(arr[star - 1]) <= 0:
                continue
            est_mc = mcard_expected_price(db, mid, star, state)
            mult = rng.uniform(lo_m, hi_m)
            ai_macro_sell = float(((state.get("aiMacro") or {}).get("sellUrgency", 1.0)))
            shop_bias_s = str((npc.get("aiDir") or {}).get("shopBias", "")).lower()
            bias_mul = 0.86 if shop_bias_s == "dump" else (1.12 if shop_bias_s == "hoard" else 1.0)
            if npc["tier"] in ("casual", "regular"):
                mult *= float((state.get("dailyEvent") or {}).get("sellUrgency", 1.0)) * ai_macro_sell * bias_mul
            else:
                mult *= (0.5 + 0.5 * ai_macro_sell) * bias_mul
            unit_p = max(1_000, int(round(est_mc * mult / 5.0) * 5))
            arr[star - 1] = int(arr[star - 1]) - 1
            if sum(arr) <= 0:
                own_mc.pop(str(mid), None)
            seq = state["nextSeq"]
            state["nextSeq"] += 1
            shop.append({
                "id": f"w_{seq}",
                "mcard": mid,
                "star": star,
                "n": 1,
                "price": unit_p,
                "tick": tick_id,
            })

    # 擺攤上架結束後：對背包內仍嚴重超標的實戰藥水與復活卷軸依統一賣系統邏輯回收溢出部分（保留正常上架流通）
    for pid_ov, cap_ov in CONSUMABLE_OVERFLOW_CAPS.items():
        pkey_ov = f"{pid_ov}:0:"
        have_ov = int(bag.get(pkey_ov, 0) or 0)
        if have_ov <= cap_ov:
            continue
        sell_ov = have_ov - cap_ov
        bag[pkey_ov] = cap_ov
        ov_cash = _system_sell_unit_price(db, pid_ov, 0, market) * sell_ov
        npc["gold"] = min(TIER_GOLD_CAP[npc["tier"]], int(npc.get("gold", 0)) + ov_cash)
        _onm = (db.items.get(pid_ov) or {}).get("name", f"#{pid_ov}")
        junk_sold.append((_onm, sell_ov))
        junk_gold += ov_cash

    if new_events is not None:
        if junk_sold:
            _jtot = sum(q for _, q in junk_sold)
            _jnames = "、".join(f"{nm}×{q}" for nm, q in junk_sold[:2])
            _jmore = f"等{len(junk_sold)}樣" if len(junk_sold) > 2 else ""
            new_events.append(f"🏪【系統回收】雜物「{_jnames}{_jmore}」共{_jtot}件賣商店 (+{junk_gold:,}金)")
        if discarded_items:
            _dtot = sum(q for _, q in discarded_items)
            _dnames = "、".join(f"{nm}×{q}" for nm, q in discarded_items[:2])
            _dmore = f"等{len(discarded_items)}樣" if len(discarded_items) > 2 else ""
            new_events.append(f"🗑️【清倉丟棄】清理「{_dnames}{_dmore}」共{_dtot}件")


def run_npc_market_clearing(
    npcs: list[dict[str, Any]],
    db: GameDatabase,
    market: dict[str, int],
    rng: random.Random,
    ticker: list[str],
    state: dict[str, Any] | None = None,
) -> None:
    """NPC 之間彼此在各自商店買貨（奸商掃低價貨、肝帝補衝裝捲/升級裝、預設 10% 手續費銷毀防通膨）"""
    ev = (state or {}).get("dailyEvent") or {}
    ai_macro = (state or {}).get("aiMacro") or {}
    tax_rate = float(ev.get("taxRate", 0.10))
    base_scalper_max = float(ev.get("scalperBuyMax", 0.80))
    if isinstance(ai_macro.get("scalperBuyMax"), (int, float)):
        base_scalper_max = max(0.50, min(0.98, float(ai_macro["scalperBuyMax"])))
    scalper_buy_max = base_scalper_max
    # 蒐集所有賣單
    all_listings: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for seller in npcs:
        for lst in seller.get("shop", []):
            all_listings.append((seller, lst))
    if not all_listings:
        return

    rng.shuffle(npcs)
    sold_ids: set[str] = set()
    collectible_gear_ids = {iid_g for g in db.coll_groups if g.get("grant") for iid_g in g.get("ids", ())}

    def _record_market_trade(
        buyer: dict[str, Any],
        seller: dict[str, Any],
        iid_t: int,
        nm_t: str,
        ench_t: int,
        qty_t: int,
        price_t: int,
        ratio_t: float,
        aff_name: str | None = None,
        wx_tag_t: str | None = None,
        aff_mul_t: float | None = None,
        mcard_id: int | None = None,
        mcard_star: int | None = None,
    ) -> None:
        _record_npc_trade(
            state, buyer, seller, iid_t, nm_t, ench_t, qty_t, price_t, ratio_t,
            tax_rate=tax_rate, aff_name=aff_name, wx_tag_t=wx_tag_t,
            aff_mul_t=aff_mul_t, mcard_id=mcard_id, mcard_star=mcard_star,
        )

    def _can_buy_coll_gear(
        buyer: dict[str, Any],
        iid_c: int,
        ench_c: int,
        cost_c: int,
        ratio_c: float,
        wx_c: Any,
        seen_set: set[int],
    ) -> bool:
        if iid_c not in collectible_gear_ids or iid_c in seen_set or ench_c > 2 or ratio_c > 1.25:
            return False
        if isinstance(wx_c, dict) and (wx_c.get("q") or int(wx_c.get("r", 0) or 0) >= 2):
            return False
        t_c = buyer["tier"]
        g_c = int(buyer.get("gold", 0))
        if t_c == "whale":
            return cost_c <= 1_500_000 and g_c >= cost_c + 3_000_000
        if t_c == "regular":
            return cost_c <= 600_000 and g_c >= cost_c + 1_000_000
        if t_c == "scalper":
            return cost_c <= 400_000 and g_c >= cost_c + 10_000_000
        return cost_c <= 150_000 and g_c >= cost_c + 300_000

    for buyer in npcs[:35]:  # 每輪約半數活躍買家逛街
        tier = buyer["tier"]
        tol = TIER_BUY_TOL[tier]
        gold_floor_b = 500_000 if tier == "scalper" else 50_000
        tick_now_mkt = int((state or {}).get("tick", 0))
        w_surge_mkt, a_surge_mkt = _active_scroll_surges(state, tick_now_mkt)
        # 若商人貨架已經近滿 (13+ 格)，暫停低價囤貨但富商仍可買自用升級裝
        scalper_arbitrage_ok = not (tier == "scalper" and len(buyer.get("shop", [])) >= 13)
        # 買家每次看 24~32 件（商人看 32~44 件），提供更活躍的逛街成交量
        view_n = rng.randint(32, 44) if tier == "scalper" else rng.randint(24, 32)
        max_buys = 3 if tier == "whale" else 2 if tier in ("regular", "scalper") else 1
        bought_here = 0
        sample = rng.sample(all_listings, min(view_n, len(all_listings)))
        for seller, lst in sample:
            if seller["id"] == buyer["id"] or lst["id"] in sold_ids:
                continue
            lst_n = max(1, int(lst.get("n", 1)))
            cost = int(lst["price"])
            is_etc_split = ("mcard" not in lst) and lst_n > 1 and (db.items.get(int(lst.get("item", 0)), {}).get("kind") == "etc")
            unit_cost_l = max(1, cost // lst_n) if is_etc_split else cost
            if buyer["gold"] < unit_cost_l + gold_floor_b:
                continue

            if "mcard" in lst:
                mid = int(lst["mcard"])
                star = max(1, min(3, int(lst.get("star", 1))))
                qty_mc = max(1, int(lst.get("n", 1)))
                est = mcard_expected_price(db, mid, star, state) * qty_mc
                ratio = cost / max(1, est)
                want = False
                if tier == "scalper" and scalper_arbitrage_ok and ratio <= scalper_buy_max and star >= 2:
                    want = True
                elif tier in ("whale", "regular", "scalper"):
                    eff_tol = 1.15 if tier == "scalper" else tol
                    if ratio <= eff_tol:
                        if _npc_mcard_wants_upgrade(buyer, db, mid, star):
                            want = True
                        elif tier in ("whale", "regular") and star == 2:
                            own_b = ((buyer.get("mcards") or {}).get("own") or {}).get(str(mid), [0, 0, 0])
                            if int(own_b[1]) == 1:
                                want = True
                elif tier == "casual" and star >= 2 and ratio <= 0.90 and cost <= max(500_000, buyer["gold"] // 3):
                    if _npc_mcard_wants_upgrade(buyer, db, mid, star):
                        want = rng.random() < 0.35

                if want:
                    own_b = buyer.setdefault("mcards", {"own": {}, "sock": {}}).setdefault("own", {})
                    arr_b = own_b.setdefault(str(mid), [0, 0, 0])
                    arr_b[star - 1] = int(arr_b[star - 1]) + qty_mc
                    sold_ids.add(lst["id"])
                    seller["shop"] = [x for x in seller["shop"] if x["id"] != lst["id"]]
                    disp_mc, _ = _listing_display(db, lst)
                    _record_market_trade(
                        buyer, seller, mid, disp_mc, 0, qty_mc, cost, ratio,
                        mcard_id=mid, mcard_star=star,
                    )
                    if cost >= 400_000:
                        ticker.append(f"🃏【怪卡成交】「{buyer['name']}」向「{seller['name']}」買下【{disp_mc}】({cost:,}金)！")
                    bought_here += 1
                    if bought_here >= max_buys:
                        break
                continue

            iid = lst["item"]
            if _is_useless_etc_item(db, int(iid)):
                continue
            ench = lst.get("ench", 0)
            aff_mult_l = _listing_aff_mult(lst)
            est = max(1, int(calc_live_price(db, iid, ench, market, state or {}) * aff_mult_l)) * max(1, lst.get("n", 1))
            ratio = cost / max(1, est)

            want = False
            if tier == "scalper" and scalper_arbitrage_ok and ratio <= scalper_buy_max:
                it_sc = db.items.get(iid, {})
                if it_sc.get("type") in ("material", "gem", "scroll", "spellbook", "potion") or est >= 30_000:
                    want = True
            elif tier in ("whale", "regular", "scalper"):
                it = db.items.get(iid, {})
                eff_tol = 1.15 if tier == "scalper" else tol
                if ratio <= eff_tol:
                    if it.get("kind") in ("weapon", "armor") and db.can_equip(buyer["cls"], iid):
                        slot = "weapon" if it["kind"] == "weapon" else it.get("slot", "armor")
                        if slot == "shield" and "weapon" in buyer["eq"] and db.items.get(buyer["eq"]["weapon"]["id"], {}).get("type") in TWO_HAND_WEAPONS:
                            slot = ""
                        if not slot:
                            cur = None
                            cur_s = 1e9
                        elif slot == "ring":
                            r1, r2 = buyer["eq"].get("ring1"), buyer["eq"].get("ring2")
                            s1 = (db.item_potential_score(buyer["cls"], r1["id"], r1.get("ench", 0)) + (2.5 if r1.get("aff") else 0.0) + wx_power_bonus(r1.get("wx"))) if r1 else -1.0
                            s2 = (db.item_potential_score(buyer["cls"], r2["id"], r2.get("ench", 0)) + (2.5 if r2.get("aff") else 0.0) + wx_power_bonus(r2.get("wx"))) if r2 else -1.0
                            cur = r1 if s1 <= s2 else r2
                            cur_s = min(s1, s2)
                        else:
                            cur = buyer["eq"].get(slot)
                            cur_s = (db.item_potential_score(buyer["cls"], cur["id"], cur.get("ench", 0)) + (2.5 if cur.get("aff") else 0.0) + wx_power_bonus(cur.get("wx"))) if cur else -1.0
                        lst_wx = lst.get("wx")
                        wx_b = (3.5 if (isinstance(lst_wx, dict) and lst_wx.get("q")) else wx_power_bonus(lst_wx))
                        cand_s = db.item_potential_score(buyer["cls"], iid, ench) + (2.5 if lst.get("aff") else 0.0) + wx_b
                        if cur is None and iid in (20281, 20288):
                            cand_s = max(cand_s, 3.0)
                        if slot and cand_s > cur_s + (0.5 if cur is None else 2.0):
                            want = True
                    elif (tier in ("whale", "regular") and it.get("type") in ("material", "gem", "scroll", "spellbook", "potion")) or (tier == "scalper" and it.get("type") == "scroll"):
                        p_buy = 0.55 if tier == "whale" else (0.40 if tier == "regular" else 0.35)
                        if (w_surge_mkt and iid in (SCROLL_WEAPON_NORMAL, SCROLL_WEAPON_BLESSED)) or (a_surge_mkt and iid in (SCROLL_ARMOR_NORMAL, SCROLL_ARMOR_BLESSED)):
                            p_buy = 0.85 if tier in ("whale", "regular") else 0.72
                        want = rng.random() < p_buy
            elif tier == "casual":
                is_surge_scr = (w_surge_mkt and iid in (SCROLL_WEAPON_NORMAL, SCROLL_WEAPON_BLESSED)) or (a_surge_mkt and iid in (SCROLL_ARMOR_NORMAL, SCROLL_ARMOR_BLESSED))
                chk_cost = unit_cost_l if is_etc_split else cost
                if is_surge_scr and ratio <= 0.92 and chk_cost <= max(500_000, buyer["gold"] // 4):
                    want = rng.random() < 0.65
                elif ratio <= 0.85 and chk_cost <= max(500_000, buyer["gold"] // 5):
                    want = rng.random() < 0.25

            if not want:
                it_col = db.items.get(iid, {})
                if it_col.get("kind") in ("weapon", "armor"):
                    buyer_seen = set(buyer.get("collSeen") or [])
                    if _can_buy_coll_gear(buyer, iid, ench, cost, ratio, lst.get("wx"), buyer_seen) and rng.random() < 0.85:
                        want = True

            if want:
                if is_etc_split:
                    max_afford = max(0, (buyer["gold"] - gold_floor_b) // max(1, unit_cost_l))
                    if max_afford <= 0:
                        continue
                    if unit_cost_l > 1_000_000:
                        take_cap = rng.randint(1, 2)
                    elif unit_cost_l >= 300_000:
                        take_cap = rng.randint(1, 3)
                    elif unit_cost_l >= 50_000:
                        take_cap = rng.randint(1, 6)
                    else:
                        take_cap = lst_n
                    if tier == "casual":
                        cas_cap = max(1, max(500_000, buyer["gold"] // 4) // max(1, unit_cost_l))
                        take_cap = min(take_cap, cas_cap)
                    take_n = min(lst_n, max_afford, take_cap)
                    if take_n <= 0:
                        continue
                else:
                    take_n = lst_n

                self_bag_add(buyer, iid, ench, take_n, lst.get("aff"), lst.get("wx"))
                if take_n >= lst_n:
                    sub_cost = cost
                    sold_ids.add(lst["id"])
                    seller["shop"] = [x for x in seller["shop"] if x["id"] != lst["id"]]
                else:
                    sub_cost = unit_cost_l * take_n
                    lst["n"] = lst_n - take_n
                    lst["price"] = max(1, cost - sub_cost)
                wx_tag_t = _wx_short_tag(lst.get("wx"))
                nm_t = db.items.get(iid, {}).get("name", f"#{iid}")
                aff_obj = lst.get("aff")
                _record_market_trade(
                    buyer, seller, iid, nm_t, ench, take_n, sub_cost, ratio,
                    aff_name=aff_obj.get("name") if isinstance(aff_obj, dict) else None,
                    wx_tag_t=wx_tag_t,
                    aff_mul_t=round(aff_mult_l, 2) if aff_mult_l != 1.0 else None,
                )
                # 寫入大額成交快報
                if sub_cost >= 400_000:
                    disp = f"+{ench} {nm_t}" if ench > 0 else nm_t
                    if take_n > 1:
                        disp = f"{disp}×{take_n}"
                    if wx_tag_t:
                        disp = f"{disp}·{wx_tag_t}"
                    ticker.append(f"💰【市集成交】「{buyer['name']}」向「{seller['name']}」買下【{disp}】({sub_cost:,}金)！")
                bought_here += 1
                if bought_here >= max_buys:
                    break

    # 第二波：實戰冒險者針對「多瓶輔助藥水 / 治療藥水 / 復活捲」向其他 NPC 商店精準掃貨補齊
    pot_buyers = [n for n in npcs if n["tier"] != "scalper" or n["gold"] >= 8_000_000]
    rng.shuffle(pot_buyers)
    buff_shop_index: dict[int, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    watch_ids = {40010, 40011, 40012, 40013, 40018, 40015, 40014, 40016, 40068, 40089}
    for seller in npcs:
        for lst in seller.get("shop", []):
            if "mcard" in lst or lst["id"] in sold_ids:
                continue
            iid_l = int(lst.get("item", 0))
            if iid_l in watch_ids and int(lst.get("n", 0)) > 0:
                buff_shop_index.setdefault(iid_l, []).append((seller, lst))

    for buyer in pot_buyers[:45]:
        tier_b = buyer["tier"]
        bag_b = buyer.setdefault("bag", {})
        targets_b = _npc_target_buff_stocks(buyer, diff_idx=2 if tier_b in ("whale", "regular") else 1)
        need_map: dict[int, int] = {}
        for pid, tgt_n in targets_b.items():
            have_n = int(bag_b.get(f"{pid}:0:", 0) or 0)
            if have_n < min(BUFF_POTION_MAX_CARRY, tgt_n):
                need_map[pid] = min(BUFF_POTION_MAX_CARRY, tgt_n) - have_n
        # 若有缺復活捲也一併納入採買
        if int(bag_b.get("40089:0:", 0) or 0) < 2 and buyer["gold"] >= 200_000:
            need_map[40089] = 2 - int(bag_b.get("40089:0:", 0) or 0)

        if not need_map:
            continue
        buys_p = 0
        gold_floor = 500_000 if tier_b == "scalper" else 20_000
        for pid, want_n in need_map.items():
            cands = buff_shop_index.get(pid)
            if not cands or want_n <= 0:
                continue
            ref_p = _vendor_pot_price(db, pid) if pid in BUFF_VENDOR_FALLBACK else calc_live_price(db, pid, 0, market, state or {})
            max_unit = int(ref_p * (0.96 if pid in BUFF_VENDOR_FALLBACK else 1.15))
            # 依單價由低到高挑便宜的攤位買
            cands_sorted = sorted(
                cands,
                key=lambda x: x[1]["price"] / max(1, int(x[1].get("n", 1))),
            )
            for seller, lst in cands_sorted:
                if want_n <= 0 or seller["id"] == buyer["id"] or lst["id"] in sold_ids:
                    continue
                lst_n = int(lst.get("n", 1))
                if lst_n <= 0:
                    continue
                unit_p = max(1, lst["price"] // lst_n)
                if unit_p > max_unit:
                    continue
                take_n = min(want_n, lst_n)
                sub_cost = unit_p * take_n if take_n < lst_n else int(lst["price"])
                if buyer["gold"] < sub_cost + gold_floor:
                    continue
                self_bag_add(buyer, pid, 0, take_n, None)
                if take_n >= lst_n:
                    sold_ids.add(lst["id"])
                    seller["shop"] = [x for x in seller["shop"] if x["id"] != lst["id"]]
                else:
                    lst["n"] = lst_n - take_n
                    lst["price"] = max(1, int(lst["price"]) - sub_cost)
                nm_t = db.items.get(pid, {}).get("name", f"#{pid}")
                _record_market_trade(
                    buyer, seller, pid, nm_t, 0, take_n, sub_cost, unit_p / max(1, ref_p),
                )
                want_n -= take_n
                buys_p += 1
                if buys_p >= 3:
                    break
            if buys_p >= 3:
                break

    # 第三波：冒險者順手補齊缺漏的低階「道具圖鑑」裝備（每輪最多買 2 件，且不重複買已收錄裝備）
    coll_listings: list[tuple[dict[str, Any], dict[str, Any], int, int, int, float]] = []
    for seller in npcs:
        for lst in seller.get("shop", []):
            if "mcard" in lst or lst["id"] in sold_ids:
                continue
            iid_c = int(lst.get("item", 0))
            ench_c = int(lst.get("ench", 0))
            if iid_c not in collectible_gear_ids or ench_c > 2 or int(lst.get("n", 1)) != 1:
                continue
            cost_c = int(lst.get("price", 0))
            if cost_c > 1_500_000:
                continue
            est_c = max(1, int(calc_live_price(db, iid_c, ench_c, market, state or {}) * _listing_aff_mult(lst)))
            ratio_c = cost_c / est_c
            if ratio_c <= 1.25:
                coll_listings.append((seller, lst, iid_c, ench_c, cost_c, ratio_c))
    if coll_listings:
        coll_listings.sort(key=lambda x: x[4])  # 先看便宜的低階裝
        coll_buyers = [n for n in npcs if int(n.get("gold", 0)) >= 350_000]
        rng.shuffle(coll_buyers)
        for buyer in coll_buyers[:28]:
            seen_b = set(buyer.get("collSeen") or [])
            # 統計已經接近湊齊的類別優先補買
            near_complete_ids: set[int] = set()
            for g in db.coll_groups:
                if not g.get("grant"):
                    continue
                miss = g["ids"] - seen_b
                if 0 < len(miss) <= 4:
                    near_complete_ids.update(miss)
            c_buys = 0
            # 先掃幾乎湊齊的類別，再掃一般缺漏低價裝
            ordered_cands = sorted(
                coll_listings,
                key=lambda x: (0 if x[2] in near_complete_ids else 1, x[4]),
            )
            for seller, lst, iid_c, ench_c, cost_c, ratio_c in ordered_cands:
                if seller["id"] == buyer["id"] or lst["id"] in sold_ids:
                    continue
                if not _can_buy_coll_gear(buyer, iid_c, ench_c, cost_c, ratio_c, lst.get("wx"), seen_b):
                    continue
                self_bag_add(buyer, iid_c, ench_c, 1, lst.get("aff"), lst.get("wx"))
                seen_b.add(iid_c)
                sold_ids.add(lst["id"])
                seller["shop"] = [x for x in seller["shop"] if x["id"] != lst["id"]]
                nm_c = db.items.get(iid_c, {}).get("name", f"#{iid_c}")
                aff_c = lst.get("aff")
                _record_market_trade(
                    buyer, seller, iid_c, nm_c, ench_c, 1, cost_c, ratio_c,
                    aff_name=aff_c.get("name") if isinstance(aff_c, dict) else None,
                    wx_tag_t=_wx_short_tag(lst.get("wx")),
                )
                c_buys += 1
                if c_buys >= 2:
                    break

    if state is not None and state.get("tradeLog"):
        cutoff_t = int(state.get("tick", 0)) - 66
        state["tradeLog"] = [tr for tr in state["tradeLog"] if tr.get("t", 0) > cutoff_t]


def update_market_prices(
    npcs: list[dict[str, Any]],
    db: GameDatabase,
    market: dict[str, int],
    state: dict[str, Any] | None = None,
) -> None:
    """結合真實成交均價 (VWAP)、滯銷壓力、與 AI 基準倍率動態校準物價，打破 0.60x~1.45x 死鎖"""
    supply: dict[str, int] = {}
    for npc in npcs:
        for lst in npc.get("shop", []):
            if "mcard" in lst:
                continue
            mk = f"{lst['item']}_{lst.get('ench', 0)}"
            supply[mk] = supply.get(mk, 0) + 1

    st = state or {}
    tick_now = int(st.get("tick", 0))
    trade_sum: dict[str, int] = {}
    trade_qty: dict[str, int] = {}
    for tr in st.get("tradeLog") or []:
        if "mcard" in tr or int(tr.get("t", 0)) < tick_now - 24:
            continue
        mk_t = f"{int(tr.get('id', 0))}_{int(tr.get('e', 0))}"
        q_t = max(1, int(tr.get("n", 1)))
        aff_m = max(1.0, float(tr.get("affMul") or (1.18 if tr.get("aff") else 1.0)))
        trade_sum[mk_t] = trade_sum.get(mk_t, 0) + int(round(int(tr.get("p", 0)) / aff_m))
        trade_qty[mk_t] = trade_qty.get(mk_t, 0) + q_t
    trade_vwap = {mk: trade_sum[mk] / trade_qty[mk] for mk in trade_sum if trade_qty[mk] > 0}

    unsold_press = st.get("unsoldPress") or {}
    base_scales = st.get("marketBaseScale") if isinstance(st.get("marketBaseScale"), dict) else {}
    purged_now = st.get("purgedShopIds") or {}

    supply_by_iid: dict[int, int] = {}
    for mk_s, cnt_s in supply.items():
        iid_s0 = int(mk_s.split("_")[0])
        supply_by_iid[iid_s0] = supply_by_iid.get(iid_s0, 0) + cnt_s
    press_by_iid: dict[int, int] = {}
    for uk_p, uv_p in unsold_press.items():
        if str(uk_p).startswith("mc_"):
            continue
        iid_p0 = int(str(uk_p).split("_")[0])
        press_by_iid[iid_p0] = press_by_iid.get(iid_p0, 0) + int(uv_p)

    # 已被壓低倍率 (< 1.0) 但貨架已賣光歸零且無流拍壓力的非停產道具，每 tick 自動往 1.00 回正並同步拉回市價（避免低倍率缺貨隱形死鎖）
    for k_sc in list(base_scales.keys()):
        try:
            iid_sc = int(k_sc)
            v_sc = float(base_scales[k_sc])
        except Exception:
            continue
        if v_sc < 1.0 and str(iid_sc) not in purged_now and supply_by_iid.get(iid_sc, 0) == 0 and press_by_iid.get(iid_sc, 0) == 0:
            nxt_sc = round(min(1.0, v_sc + 0.08), 2)
            if nxt_sc >= 0.98:
                del base_scales[k_sc]
                nxt_sc = 1.0
            else:
                base_scales[k_sc] = nxt_sc
            mk0_sc = f"{iid_sc}_0"
            if mk0_sc in market and iid_sc in db.market_base:
                tgt_p = max(20, int(round((db.market_base[iid_sc] * nxt_sc) / 5.0) * 5))
                if market[mk0_sc] < tgt_p:
                    market[mk0_sc] = max(20, int(round((market[mk0_sc] * 0.8 + tgt_p * 0.2) / 5.0) * 5))

    adv = [n["gold"] for n in npcs if n["tier"] != "scalper"]
    avg_gold = sum(adv) / max(1, len(adv))
    damp = 0.992 if avg_gold > 40_000_000 else 1.003 if avg_gold < 3_000_000 else 1.0

    by_iid: dict[int, list[tuple[int, str]]] = {}
    ordered_mk = sorted(market.items(), key=lambda kv: (int(kv[0].split("_")[0]), int(kv[0].split("_")[1])))
    for mk, cur_p in ordered_mk:
        iid_s, ench_s = mk.split("_")
        iid, ench = int(iid_s), int(ench_s)
        cnt = supply.get(mk, 0)
        press = int(unsold_press.get(mk, 0))
        t_c = trade_qty.get(mk, 0)
        base_p = db.market_base.get(iid, 100)
        it_m = db.items.get(iid, {})
        kind_m = it_m.get("kind", "armor")
        safe_m = max(0, int(it_m.get("safe", 6 if kind_m == "weapon" else 4)))
        live_0 = market.get(f"{iid}_0", base_p) if ench > 0 else base_p
        init_p = _expected_ench_price(db, iid, ench, base_override=live_0, market=market) if ench > 0 else base_p
        ai_sc = max(0.25, min(3.5, float(base_scales.get(str(iid), 1.0))))
        eff_init = max(20, int(init_p * ai_sc))
        if cnt >= 8 or press >= 5:
            adj = 0.945
        elif cnt >= 5 or press >= 3:
            adj = 0.972
        elif cnt == 0 and press == 0 and cur_p < eff_init:
            adj = 1.08
        elif cnt == 0 and t_c >= 1:
            adj = 1.015
        elif cnt <= 2 and t_c >= 3 and press == 0 and cur_p < eff_init:
            adj = 1.035
        elif cnt == 0:
            adj = 1.006
        else:
            adj = 1.0
        new_p = int(cur_p * adj * damp)
        recover_mode = press == 0 and cur_p < eff_init and (cnt == 0 or (cnt <= 2 and t_c >= 3))
        if mk in trade_vwap:
            # 真實成交均價回饋 (EMA 30%)；缺貨回溫期間不讓歷史低價成交把市價往下拽回地板
            vwap_p = int(new_p * 0.70 + trade_vwap[mk] * 0.30)
            new_p = max(new_p, vwap_p) if recover_mode else vwap_p
        if ench > 0 and kind_m in ("weapon", "armor") and ench <= safe_m:
            # 安定內強化裝緊跟當前 +0 市價與捲軸成本，禁止無貨空漲推爆高階估價
            lo = max(20, int(eff_init * 0.90))
            hi = max(lo + 5, int(eff_init * 1.12))
        else:
            lo_mult = 0.25 if (cnt >= 5 or press >= 3 or ai_sc < 1.0) else 0.35
            hi_mult = 2.50 if ench == 0 else 3.20
            lo = max(20, int(eff_init * lo_mult))
            hi = max(lo * 3, int(eff_init * hi_mult))
        if iid in db.shop_anchor and it_m.get("kind") == "etc" and ench == 0:
            hi = min(hi, int(db.shop_anchor[iid] * 0.92))
            lo = min(lo, max(10, int(db.shop_anchor[iid] * 0.55)))
        market[mk] = max(lo, min(hi, int(round(new_p / 5.0) * 5)))
        by_iid.setdefault(iid, []).append((ench, mk))

    # 衰減舊流拍壓力計數
    if isinstance(st.get("unsoldPress"), dict):
        for uk in list(st["unsoldPress"].keys()):
            nv = int(st["unsoldPress"][uk] * 0.8)
            if nv <= 0:
                del st["unsoldPress"][uk]
            else:
                st["unsoldPress"][uk] = nv

    # 高強化單調保護：維持同道具高一階價格嚴格遞增（低戰力/低品質裝備不硬拉 1.25× 避免抵銷折減）
    for iid, entries in by_iid.items():
        if len(entries) < 2:
            continue
        entries.sort(key=lambda x: x[0])
        it_mono = db.items.get(iid, {})
        q_mono = _item_ench_quality_weight(db, iid, it_mono, float(market.get(f"{iid}_0", db.market_base.get(iid, 1000)))) if it_mono.get("kind") in ("weapon", "armor") else 1.0
        step_mono = min(1.25, 1.06 + 0.19 * q_mono)
        prev_e, prev_mk = entries[0]
        for ench, mk in entries[1:]:
            min_p = int(round((market[prev_mk] * (step_mono ** (ench - prev_e))) / 5.0) * 5)
            if market[mk] < min_p:
                market[mk] = min_p
            prev_e, prev_mk = ench, mk


GEMINI_FREE_MODEL = "gemini-3.8-flash"
GEMINI_FREE_FALLBACK_MODELS = ("gemini-3.6-flash", "gemini-3.5-flash-lite")


def _read_dotenv_value(env_path: Path, key_name: str) -> str:
    if not env_path.exists():
        return ""
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key_name and v.strip():
                return v.strip().strip('"').strip("'")
    except Exception:
        return ""
    return ""


def _resolve_gemini_api_keys() -> list[tuple[str, str]]:
    """依序回傳 [(tier, key)]：支援 GEMINI_TIER_MODE=auto|free|paid（預設 auto：先 Free 再 Paid 備援）。"""
    tier_mode = (os.environ.get("GEMINI_TIER_MODE") or "auto").strip().lower()
    if tier_mode not in ("auto", "free", "paid"):
        tier_mode = "auto"
    sim_dir = Path(__file__).resolve().parent
    raw_cands = [
        ("free", (os.environ.get("GEMINI_API_KEY") or "").strip()),
        ("free", _read_dotenv_value(sim_dir / ".env", "GEMINI_API_KEY")),
        ("paid", (os.environ.get("GEMINI_API_KEY_PAID") or "").strip()),
        ("paid", _read_dotenv_value(sim_dir / ".env", "GEMINI_API_KEY_PAID")),
        ("paid", _read_dotenv_value(sim_dir.parent / "ai_player" / ".env", "GEMINI_API_KEY_PAID")),
        ("paid", _read_dotenv_value(sim_dir.parent / "ai_player" / ".env", "GEMINI_API_KEY")),
    ]
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for tier, val in raw_cands:
        if tier_mode == "free" and tier != "free":
            continue
        if tier_mode == "paid" and tier != "paid":
            continue
        if val and val not in seen:
            seen.add(val)
            out.append((tier, val))
    return out


def run_gemini_director(state: dict[str, Any], db: GameDatabase, rng: random.Random) -> None:
    """70-NPC 戰後批次總監：優先 Free Tier (gemini-3.8-flash)，失效自動改用 Paid Key 備援，全失敗才退回 0-Token 預設規則。"""
    tick_now = int(state.get("tick", 0))
    director_model = (os.environ.get("GEMINI_DIRECTOR_MODEL") or GEMINI_FREE_MODEL).strip()
    key_cands = _resolve_gemini_api_keys()
    if not key_cands:
        state["lastAi"] = {"tick": tick_now, "model": director_model, "tier": "none", "error": "no_key"}
        print("[AI 總監] 未設定 GEMINI_API_KEY / GEMINI_API_KEY_PAID，使用 0-Token 預設規則。")
        return

    npcs: list[dict[str, Any]] = state.get("npcs") or []
    if not npcs:
        return

    # 彙總全服生態供需統計（交給 gemini-3.8-flash 做全服製作權重、市場調節與賭場熱度判斷）
    shop_cnt = {"weapon": 0, "armor": 0, "mcard": 0, "scroll": 0, "etc": 0}
    total_upg_lv = 0
    for npc in npcs:
        total_upg_lv += sum(ensure_npc_upg(npc).values())
        for lst in npc.get("shop") or []:
            if "mcard" in lst:
                shop_cnt["mcard"] += 1
            else:
                it_s = db.items.get(int(lst.get("item", 0)), {})
                kd = it_s.get("kind", "etc")
                if kd in ("weapon", "armor"):
                    shop_cnt[kd] += 1
                elif it_s.get("type") == "scroll":
                    shop_cnt["scroll"] += 1
                else:
                    shop_cnt["etc"] += 1
    avg_gold = sum(int(n.get("gold", 0)) for n in npcs) // max(1, len(npcs))
    recent_trades = len([t for t in (state.get("tradeLog") or []) if int(t.get("t", 0)) >= int(state.get("tick", 0)) - 1])
    cur_macro = state.get("aiMacro") or {
        "craftBias": {"mid": 1.0, "weapon": 1.0, "armor": 1.0},
        "midBatchMax": 12,
        "matExchangeBias": {},
        "sellUrgency": 1.0, "scalperBuyMax": 0.80, "gambleMood": 1.0, "upgMood": 1.0,
        "enchantMood": 1.0, "boxMood": 1.0,
        "tierDiffUnlock": {"whale": "none", "regular": "none", "casual": "none", "scalper": "none"},
    }
    macro_summary = (
        f"全服統計：掛單[武{shop_cnt['weapon']}/防{shop_cnt['armor']}/卡{shop_cnt['mcard']}/捲{shop_cnt['scroll']}/料{shop_cnt['etc']}] "
        f"| 近場成交={recent_trades}筆 | 人均金幣={avg_gold:,} | 全服基礎能力累計={total_upg_lv}級 "
        f"| 現行倍率={json.dumps(cur_macro, ensure_ascii=False)}"
    )

    # 彙總商品滯銷 Top 10 與熱銷 Top 10，供 AI 總監校準物價基準倍率 & 下架刪除過剩基礎裝
    # 注意：sup_by_iid 記掛單格數、sup_qty_by_iid 記實際貨架總件數；tr_cnt_iid 排除雲端玩家向 NPC 兜售（st=="cloud"），避免大量拋售誤導成搶購熱銷
    sup_by_iid: dict[int, int] = {}
    sup_qty_by_iid: dict[int, int] = {}
    for npc in npcs:
        for lst in npc.get("shop") or []:
            if "mcard" in lst:
                continue
            iid_s = int(lst.get("item", 0))
            sup_by_iid[iid_s] = sup_by_iid.get(iid_s, 0) + 1
            sup_qty_by_iid[iid_s] = sup_qty_by_iid.get(iid_s, 0) + max(1, int(lst.get("n", 1)))
    tr_cnt_iid: dict[int, int] = {}
    tr_sum_iid: dict[int, int] = {}
    cloud_in_iid: dict[int, int] = {}
    tick_now = int(state.get("tick", 0))
    for tr in state.get("tradeLog") or []:
        if "mcard" in tr or int(tr.get("t", 0)) < tick_now - 24:
            continue
        iid_t = int(tr.get("id", 0))
        q_t = max(1, int(tr.get("n", 1)))
        if tr.get("st") == "cloud":
            # 雲端玩家向 NPC 兜售：屬於供給流入而非 NPC 買氣，分開統計避免膨脹熱銷排行
            cloud_in_iid[iid_t] = cloud_in_iid.get(iid_t, 0) + q_t
            continue
        tr_cnt_iid[iid_t] = tr_cnt_iid.get(iid_t, 0) + q_t
        tr_sum_iid[iid_t] = tr_sum_iid.get(iid_t, 0) + int(tr.get("p", 0))
    press_by_iid: dict[int, int] = {}
    for uk, uv in (state.get("unsoldPress") or {}).items():
        if str(uk).startswith("mc_"):
            continue
        iid_u = int(str(uk).split("_")[0])
        press_by_iid[iid_u] = press_by_iid.get(iid_u, 0) + int(uv)
    market_now = state.get("market") or {}
    scales_now = state.get("marketBaseScale") or {}

    _sanitize_purged_shop_ids(state, db)
    purged_now = state.get("purgedShopIds") or {}
    purged_until_now = state.get("purgedShopUntil") or {}

    all_tracked = set(sup_by_iid.keys()) | set(tr_cnt_iid.keys()) | set(press_by_iid.keys())
    # 統計全服背包存量（關鍵素材 + 配方原料 + 熱門／滯銷追踨品項），讓 LLM 同時看到貨架＋背包真實水位
    bag_by_iid: dict[int, int] = {}
    track_bag_ids = EXCHANGE_MAT_SET | set(db.recipe_inputs) | all_tracked
    for npc_b in npcs:
        for bk, q_b in (npc_b.get("bag") or {}).items():
            bi_b, _, _, _ = bag_key_parse(bk)
            if bi_b in track_bag_ids:
                bag_by_iid[bi_b] = bag_by_iid.get(bi_b, 0) + int(q_b)

    # 架上數量 == 0（含已停產）的品項不進滯銷前 10，避免幽靈滯銷一直佔據 LLM 版面造成重複壓價／重複清場
    stale_pool = [iid for iid in all_tracked if sup_by_iid.get(iid, 0) > 0 and str(iid) not in purged_now]
    stale_cands = sorted(
        stale_pool,
        key=lambda iid: (sup_qty_by_iid.get(iid, 0) + sup_by_iid.get(iid, 0) + press_by_iid.get(iid, 0) - tr_cnt_iid.get(iid, 0) * 3, sup_qty_by_iid.get(iid, 0)),
        reverse=True,
    )[:10]
    hot_cands = sorted(
        all_tracked,
        key=lambda iid: (tr_cnt_iid.get(iid, 0) * 3 - sup_qty_by_iid.get(iid, 0) - bag_by_iid.get(iid, 0) // 4, tr_cnt_iid.get(iid, 0)),
        reverse=True,
    )[:10]
    discounted_zero_cands: list[int] = []
    for k_sc, v_sc in scales_now.items():
        try:
            iid_dz = int(k_sc)
            sc_dz = float(v_sc)
        except Exception:
            continue
        if sc_dz < 0.70 and str(iid_dz) not in purged_now and sup_by_iid.get(iid_dz, 0) == 0 and press_by_iid.get(iid_dz, 0) == 0:
            discounted_zero_cands.append(iid_dz)
    discounted_zero_cands.sort(
        key=lambda iid: (iid in (SCROLL_ARMOR_BLESSED, SCROLL_WEAPON_BLESSED), db.market_base.get(iid, 0)),
        reverse=True,
    )
    discounted_zero_cands = discounted_zero_cands[:8]

    def _fmt_item_stat(iid: int) -> str:
        nm = (db.items.get(iid) or {}).get("name", f"#{iid}")
        kd = (db.items.get(iid) or {}).get("kind", "etc")
        p_now = market_now.get(f"{iid}_0", db.market_base.get(iid, 0))
        avg_tr = (tr_sum_iid[iid] // tr_cnt_iid[iid]) if tr_cnt_iid.get(iid, 0) > 0 else 0
        sc_now = float(scales_now.get(str(iid), 1.0))
        q_s = sup_qty_by_iid.get(iid, 0)
        sl_s = sup_by_iid.get(iid, 0)
        sup_txt = f"{q_s}({sl_s}格)" if q_s != sl_s else str(q_s)
        bg_s = bag_by_iid.get(iid, 0)
        bg_txt = f"/背{bg_s}" if (kd == "etc" or bg_s >= 10) else ""
        cl_s = cloud_in_iid.get(iid, 0)
        cl_txt = f"/雲賣{cl_s}" if cl_s > 0 else ""
        return f"{iid}:{nm}({kd[0]}/架{sup_txt}{bg_txt}/滯{press_by_iid.get(iid,0)}/成{tr_cnt_iid.get(iid,0)}{cl_txt}/價{p_now:,}/均{avg_tr:,}/倍{sc_now:.2f})"

    rookie_cnt = sum(1 for n in npcs if int(n.get("lv", 1)) <= 18)
    retired_cnt = int(state.get("retiredCount", 0) or 0)
    purged_desc_list: list[str] = []
    for pk, pv in purged_now.items():
        try:
            pi = int(pk)
            pnm = (db.items.get(pi) or {}).get("name", f"#{pk}")
            rem_t = max(1, int(purged_until_now.get(pk, tick_now + PURGE_DURATION_TICKS)) - tick_now)
            purged_desc_list.append(f"{pi}:{pnm}(≤+{int(pv)},餘{rem_t}t)")
        except Exception:
            purged_desc_list.append(f"{pk}(≤+{pv})")
    # 彙總關鍵 11 項素材兌換配方供需（僅傳這 11 項素材與原料總量，不傳全部 112 張裝備配方省 Token）
    mat_bias_now = cur_macro.get("matExchangeBias") or {}
    ex_lines: list[str] = []
    for mid_out in EXCHANGE_MAT_IDS:
        recs_m = db.recipes_by_out.get(mid_out) or []
        if not recs_m:
            continue
        rm = recs_m[0]
        onm = (db.items.get(mid_out) or {}).get("name", f"#{mid_out}")
        in_txt = "+".join(
            f"{cnt}×{iid_in}:{(db.items.get(iid_in) or {}).get('name', iid_in)}(背{bag_by_iid.get(iid_in, 0)}/架{sup_qty_by_iid.get(iid_in, 0)})"
            for iid_in, cnt in rm["inputs"]
        )
        mw_cur = float(mat_bias_now.get(str(mid_out), 1.0))
        ex_lines.append(f"{mid_out}:{onm}(背{bag_by_iid.get(mid_out, 0)}/架{sup_qty_by_iid.get(mid_out, 0)},w={mw_cur:.2f})<-[{in_txt}]")
    # 統計農料與特殊模式人數、急缺素材預警（供 LLM 第一眼決策）
    farm_cnt: dict[str, int] = {"elf_mat": 0, "leather": 0, "gold": 0, "push": 0, "safe": 0}
    for npc_f in npcs:
        fm_f = str((npc_f.get("aiDir") or {}).get("farmMode") or "normal").lower()
        if fm_f in farm_cnt:
            farm_cnt[fm_f] += 1

    urgent_items: list[str] = []
    # 核心精靈素材與關鍵中間料庫存警戒線：(iid, 名稱, 低標總量)
    core_mat_checks = tuple((iid, nm, mn) for iid, nm, mn, _, _ in ELF_MAT_LIMITS) + (
        (40495, "米索莉線", 40),
        (40494, "純粹的米索莉塊", 30),
        (40507, "安特的樹枝", 60),
        (LEATHER_ID, "皮革", LEATHER_SHORT_MIN),
    )
    for chk_id, chk_nm, chk_min in core_mat_checks:
        tot_have = bag_by_iid.get(chk_id, 0) + sup_qty_by_iid.get(chk_id, 0)
        if tot_have < chk_min:
            urgent_items.append(f"{chk_id}:{chk_nm}(背{bag_by_iid.get(chk_id, 0)}/架{sup_qty_by_iid.get(chk_id, 0)}<{chk_min})")
    saturated_items: list[str] = []
    sat_mat_checks = tuple((iid, nm, sat) for iid, nm, _, _, sat in ELF_MAT_LIMITS) + (
        (40495, "米索莉線", 600),
        (40494, "純粹的米索莉塊", 300),
        (40496, "粗糙的米索莉塊", 2000),
        (40519, "潘的鬃毛", 2000),
        (LEATHER_ID, "皮革", LEATHER_SAT_MAX),
    )
    for sat_id, sat_nm, sat_max in sat_mat_checks:
        tot_sat = bag_by_iid.get(sat_id, 0) + sup_qty_by_iid.get(sat_id, 0)
        if tot_sat >= sat_max:
            saturated_items.append(f"{sat_id}:{sat_nm}(背{bag_by_iid.get(sat_id, 0)}/架{sup_qty_by_iid.get(sat_id, 0)}>={sat_max})")
    elf_totals_dir = {
        iid: bag_by_iid.get(iid, 0) + sup_qty_by_iid.get(iid, 0)
        for iid, _, _, _, _ in ELF_MAT_LIMITS
    }
    elf_short = _update_elf_farm_active(state, elf_totals_dir)
    leather_total_dir = bag_by_iid.get(LEATHER_ID, 0) + sup_qty_by_iid.get(LEATHER_ID, 0)
    leather_short_dir = _update_leather_farm_active(state, leather_total_dir)
    scarce_equip_zero = [
        f"{sid}:{(db.items.get(sid) or {}).get('name', sid)}"
        for sid in sorted(PRIORITY_SCARCE_EQUIP_IDS)
        if sup_by_iid.get(sid, 0) == 0
    ]
    alert_parts: list[str] = []
    if urgent_items:
        alert_parts.append("素材急缺: " + "、".join(urgent_items))
    if elf_short and farm_cnt["elf_mat"] < 3:
        alert_parts.append(f"目前農精靈料(elf_mat)僅{farm_cnt['elf_mat']}人，建議從【穩定組】挑2~4位非商人(嚴禁選 scalper)且戰力足夠者設farmMode:\"elf_mat\"")
    if leather_short_dir and farm_cnt["leather"] < 3:
        alert_parts.append(f"目前農皮革(leather)僅{farm_cnt['leather']}人，建議從【穩定組】挑2~4位非商人(嚴禁選 scalper)設farmMode:\"leather\"")
    if scarce_equip_zero:
        alert_parts.append("核心裝架上缺貨: " + "、".join(scarce_equip_zero[:6]))
    urgent_banner = ("⚠️【急缺預警】" + " ｜ ".join(alert_parts) + "\n") if alert_parts else ""
    if saturated_items:
        urgent_banner += (
            "🟢【庫存過剩降溫】以下素材全服總量(背+架)已遠超合理水位，請將對應 matExchangeBias 調回 0.10~1.00（勿維持 8.0）、"
            "priceAdjust 調回 ≤1.00（勿繼續漲價），且勿再指派新的農料（並取消多餘的 elf_mat / leather）："
            + "、".join(saturated_items) + "\n"
        )

    dp_now = state.get("dropPauseUntil") or {}
    paused_desc_list = []
    for dpk, dpv in sorted(dp_now.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
        try:
            dpi = int(dpk)
            dpu = int(dpv)
            if tick_now < dpu:
                dpnm = (db.items.get(dpi) or {}).get("name", f"#{dpk}")
                paused_desc_list.append(f"{dpi}:{dpnm}(餘{dpu - tick_now}t)")
        except Exception:
            continue

    market_diag = (
        urgent_banner +
        f"農圖模式人數：elf_mat={farm_cnt['elf_mat']} / leather={farm_cnt['leather']} / gold={farm_cnt['gold']} / push={farm_cnt['push']} / safe={farm_cnt['safe']}\n"
        "滯銷Top10: " + (", ".join(_fmt_item_stat(i) for i in stale_cands) or "無") + "\n"
        "熱銷Top10: " + (", ".join(_fmt_item_stat(i) for i in hot_cands) or "無") + "\n"
        + ("缺貨壓價待回正(系統每tick回溫): " + ", ".join(_fmt_item_stat(i) for i in discounted_zero_cands) + "\n" if discounted_zero_cands else "")
        + f"素材兌換供需(現行midBatchMax={int(cur_macro.get('midBatchMax', 12))}): " + " | ".join(ex_lines) +
        f"\n新手(≤Lv18): {rookie_cnt}位 / 累計傳承退坑: {retired_cnt}次 | 已停產裝備(可藉unpurgeIds復出): " +
        (", ".join(purged_desc_list) if purged_desc_list else "無") +
        "\n已暫停掉落素材(36t去庫存): " + (", ".join(paused_desc_list) if paused_desc_list else "無")
    )

    def _summarize_npc_combat_diag(clog_arr: list[dict[str, Any]]) -> tuple[str, bool, int]:
        """回傳 (精準戰鬥摘要字串, 是否需要異常關注, 連敗數)。"""
        if not clog_arr:
            return "尚未出戰", False, 0
        recent = clog_arr[-6:]
        wins = sum(1 for c in recent if c.get("win"))
        losses = len(recent) - wins
        streak = 0
        for c in reversed(recent):
            if c.get("win"):
                break
            streak += 1
        last_c = recent[-1]
        hb_arr = last_c.get("hurtBy") or []
        top_hb = ""
        if hb_arr and isinstance(hb_arr[0], dict):
            top_hb = f"{hb_arr[0].get('name', '')}({hb_arr[0].get('pct', 0)}%)"
        last_win = bool(last_c.get("win"))
        wr_txt = f"近{len(recent)}場{wins}勝{losses}敗" + (f"(連敗{streak})" if streak >= 2 else "")
        if last_win:
            fail_diag = ""
        else:
            stop_s = str(last_c.get("stop") or "")
            sec_v = int(last_c.get("sec") or 0)
            pots_u = int(last_c.get("pots") or 0)
            pots_c = int(last_c.get("potsCap") or 0)
            if "超時" in stop_s:
                reason_tag = "因[超時/輸出不足]"
            elif pots_c > 0 and pots_u >= int(pots_c * 0.85):
                reason_tag = f"因[乾水耗盡{pots_u}/{pots_c}]"
            elif 0 < sec_v < 150:
                reason_tag = f"因[暴斃{sec_v}s/{stop_s}]"
            else:
                reason_tag = f"因[{stop_s or '擊倒'}]"
            fail_diag = f" {reason_tag}" + (f" 主傷:{top_hb}" if top_hb else "")
        need_attn = (not last_win) or (streak >= 1) or (len(recent) >= 3 and wins * 2 < len(recent))
        seg_s = str(last_c.get("seg") or "")
        map_s = str(last_c.get("map") or "")
        loc_s = f"{seg_s}@{map_s}" if (map_s and map_s != seg_s) else seg_s
        res_txt = f"{loc_s}[{last_c.get('diff', '')}] {'勝' if last_win else '敗'}{fail_diag} ({wr_txt},dps={last_c.get('dps', 0)})"
        return res_txt, need_attn, streak

    focus_lines: list[tuple[int, str]] = []
    stable_lines: list[tuple[int, str]] = []
    npc_by_id: dict[str, dict[str, Any]] = {}
    for npc in npcs:
        nid = str(npc["id"])
        npc_by_id[nid] = npc
        t_sum = tal_summary(npc)
        br_str = "/".join(f"{k}{v}" for k, v in t_sum["br"].items() if v > 0) or "無"
        upg_sum = sum(ensure_npc_upg(npc).values())
        upg_core_ready = npc_upg_core_ready(npc)
        upg_flag = ""
        if upg_core_ready:
            upg_flag = "/已解鎖" if (npc.get("aiDir") or {}).get("upgUnlockOff") else "/核心滿可解鎖"
        dolls = ensure_npc_dolls(npc)
        bag_now = npc.get("bag") or {}
        rev_cnt = int(bag_now.get("40089:0:", 0))
        coin_cnt = int(bag_now.get(f"{SCROLL_GOLD_COIN}:0:", 0))
        dq_obj = ensure_npc_dq(npc, tick_now, rng)
        dq_done = sum(1 for q in dq_obj.get("list") or [] if q.get("got"))
        clog = npc.get("combatLog") or []
        res_txt, combat_attn, loss_streak = _summarize_npc_combat_diag(clog)
        ad_npc = npc.get("aiDir") or {}
        ctrl_tags: list[str] = []
        du_val = _normalize_diff_unlock(ad_npc.get("diffUnlock"))
        if du_val in ("hard", "nightmare"):
            ctrl_tags.append("解惡" if du_val == "nightmare" else "解困")
        elif du_val == "lock":
            ctrl_tags.append("鎖難")
        if isinstance(ad_npc.get("diffBias"), int) and ad_npc["diffBias"] != 0:
            ctrl_tags.append(f"難{ad_npc['diffBias']:+d}")
        if ad_npc.get("mode"):
            kd_s = str(int(ad_npc["kiteDist"])) if isinstance(ad_npc.get("kiteDist"), (int, float)) else ""
            ctrl_tags.append(f"{ad_npc['mode'][:5]}{kd_s}")
        if ad_npc.get("aiLevel"):
            ctrl_tags.append(f"AI{int(ad_npc['aiLevel'])}")
        if ad_npc.get("buildPreset"):
            ctrl_tags.append(f"流:{AI_PRESET_ZH.get(str(ad_npc['buildPreset']), str(ad_npc['buildPreset']))}")
        if ad_npc.get("potTier") or ad_npc.get("pots") or ad_npc.get("autoPotPct"):
            pt_lbl = {"red": "紅", "orange": "橙", "white": "白", "auto": "自"}.get(str(ad_npc.get("potTier") or "auto"), "自")
            pn_lbl = str(int(ad_npc["pots"])) if isinstance(ad_npc.get("pots"), (int, float)) else ""
            pp_lbl = f"@{int(ad_npc['autoPotPct'])}%" if isinstance(ad_npc.get("autoPotPct"), (int, float)) else ""
            ctrl_tags.append(f"水:{pt_lbl}{pn_lbl}{pp_lbl}")
        if ad_npc.get("shopBias") and ad_npc["shopBias"] != "normal":
            ctrl_tags.append(str(ad_npc["shopBias"]))
        if ad_npc.get("gamble"):
            ctrl_tags.append(f"賭{ad_npc['gamble']}")
        if ad_npc.get("useDoll"):
            ctrl_tags.append(f"娃{ad_npc['useDoll']}")
        if ad_npc.get("upgFocus"):
            ctrl_tags.append(f"鍛{ad_npc['upgFocus']}")
        if ad_npc.get("upgAllow") is False:
            ctrl_tags.append("停鍛")
        if ad_npc.get("farmMode") and ad_npc["farmMode"] != "normal":
            ctrl_tags.append(f"農{ad_npc['farmMode']}")
        if ad_npc.get("avoidSeg") and int(ad_npc.get("avoidUntil", 0) or 0) > tick_now:
            ctrl_tags.append(f"避{str(ad_npc['avoidSeg'])[:4]}")
        ctrl_txt = "|控[" + "/".join(ctrl_tags) + "]" if ctrl_tags else ""

        no_wpn = "weapon" not in (npc.get("eq") or {})
        low_gold = int(npc.get("gold", 0)) < 150_000
        can_unlock_upg = upg_core_ready and not bool(ad_npc.get("upgUnlockOff"))
        has_special_farm = str(ad_npc.get("farmMode") or "normal") not in ("normal", "")
        is_abnormal = combat_attn or no_wpn or low_gold or can_unlock_upg or has_special_farm
        if is_abnormal:
            prio_s = loss_streak * 10 + (8 if no_wpn else 0) + (6 if low_gold else 0) + (4 if combat_attn else 0) + (2 if can_unlock_upg else 0)
            focus_lines.append((
                prio_s,
                f"{nid}|{npc['name']}|{npc['cls']}/{npc['tier']}/Lv{npc['lv']}|金{npc['gold']:,}(基{upg_sum}{upg_flag}/幣{coin_cnt}/任{dq_done}/4)"
                f"|賦{t_sum['used']}/{t_sum['total']}({br_str})路{''.join((npc.get('tal') or {}).get('route', [])[:3])}"
                f"|娃{len(dolls['own'])}/符{dolls['tok']}|復{rev_cnt}|賣{len(npc.get('shop') or [])}{ctrl_txt}|{res_txt}"
            ))
        else:
            if clog:
                lc_s = clog[-1]
                lc_seg = str(lc_s.get("seg") or "")
                lc_map = str(lc_s.get("map") or "")
                lc_loc = f"{lc_seg}@{lc_map}" if (lc_map and lc_map != lc_seg) else lc_seg
                last_seg_s = f"{lc_loc}[{lc_s.get('diff', '')}]"
            else:
                last_seg_s = "待出戰"
            coll_s = len(npc.get("collSeen") or [])
            stable_lines.append((
                int(npc.get("lv", 1)),
                f"{nid}|{npc['name']}|{npc['cls']}/{npc['tier']}/Lv{npc['lv']}|金{npc['gold'] // 10000}萬|圖{coll_s}{ctrl_txt}|{last_seg_s}"
            ))

    focus_lines.sort(key=lambda x: x[0], reverse=True)
    stable_lines.sort(key=lambda x: x[0], reverse=True)

    scarce_protect_txt = ",".join(str(x) for x in sorted(PRIORITY_SCARCE_EQUIP_IDS))
    system_instruction_txt = (
        "你是《天堂倖存者》70位NPC與全服經濟的幕後總監。請嚴格依據數據輸出純JSON，決定下小時全服權重、物價、清場與「真正需要調整」的NPC指令。\n"
        "【核心鐵則（務必遵守，禁猜測或幻覺）】\n"
        "1. 僅調整數據確實反映異常或供需失衡的項目：orders 最多 40 人，只挑選「常死/卡關/超時/破產/核心滿可解鎖/需農特定素材」且確實需改設定的 NPC；對照現行控[...]狀態，沒變動的欄位一律省略不填（嚴禁重複輸出相同設定、嚴禁 title 填 NPC 本名）。\n"
        "2. 職業走位 mode 硬性配對（嚴禁跨界）：elf/mage/ill 僅可用 herd_kite 或 orbit_kite（嚴禁 snipe_ranged/chase）；knight 用 orbit_kite|snipe_ranged|chase；dk 用 chase|snipe_ranged；darkelf 用 snipe_ranged|chase；royal 用 herd_kite|chase。\n"
        "3. buildPreset 流派：bal均衡 / swd劍氣吸血(騎龍) / crt暴擊攻速(妖黑) / tnk坦度減傷(王) / mag法術範圍(法幻)；aiLevel=2(偶閃)~5(極限神走位)；藥水 pots(25~100)、potTier(auto/red/orange/white)、autoPotPct(70~90)。\n"
        "4. upgFocus 專精：atk=近戰(royal/knight/darkelf/dk), spd=遠距(僅elf), int=魔攻(僅mage/ill), mp=護盾(mage/ill核心,其餘預設禁), mag=幸運拾取, hp=體力, mv=移速；僅戰報出現「核心滿可解鎖」時設 upgUnlockOff:true；常卡死可 talReset:true 改走 S 流。\n"
        "5. 素材與農圖調控：模擬器已支援「遞迴展開製作＋高批量上架」，不需因粉末分散而硬拉高 craftBias.mid，應先對照(背+架)真實總庫存調整 matExchangeBias(0.01~8.0，過剩即降回0.1~1.0)；熱銷欄「成」已排除雲端玩家大量兜售(雲賣)以免誤判。出現「🟢【庫存過剩降溫】」時嚴禁繼續哄抬該素材價格或維持8.0倍兌換，應降溫並取消多餘的 elf_mat/leather；僅在「⚠️【急缺預警】」缺元素石/精靈粉末/羽翼時，從【穩定組】挑2~4位非商人(嚴禁選 scalper)且戰力足夠者設 farmMode:\"elf_mat\"；缺皮革(40405)時則設 farmMode:\"leather\"（商人專心衝高金幣與轉賣，嚴禁指派農素材）。\n"
        f"6. 市場校準與下架：priceAdjust(最多25件,0.10~5.0)勿對已壓到底(倍0.10~0.25)且無新成交品項重複降價，若見「缺貨壓價待回正」請調回 1.0；purgeItems(最多12件,maxEnch 0~5)嚴禁停產 etc/材料/吸血裝/傳奇裝/核心剛需裝[{scarce_protect_txt}]，也嚴禁重複填入「已停產裝備」內 ID；新手(≤Lv18)增加或貨源不足時填入 unpurgeIds 復出。\n"
        "7. 最後才生成 news：依本小時真實戰報與市場現況，撰寫剛好 5 條不同角度、具奇岩廣場老玩家口吻的生動快報（不可編造未發生的道具或戰績；內文只寫角色名稱，嚴禁寫出 npc_XX 或內部編號）。"
    )
    prompt = (
        f"=== 第 {tick_now} 小時全服決策摘要（重點置前） ===\n"
        f"{urgent_banner}"
        f"{macro_summary}\n"
        f"【異常／調控優先候選（{len(focus_lines)}位，按嚴重度排序，建議優先處理）】\n"
        + ("\n".join(x[1] for x in focus_lines) if focus_lines else "（目前無戰敗／破產／卡關異常成員）")
        + "\n=== 市場供需與原料行情 ===\n"
        + f"{market_diag}\n"
        + f"=== 穩定運作名單（{len(stable_lines)}位精簡摘要，僅供缺料抽調非商人(禁選 scalper)設 farmMode:\"elf_mat\"/\"leather\" 或解鎖難度用） ===\n"
        + ("\n".join(x[1] for x in stable_lines) if stable_lines else "（無）")
        + "\n=== 輸出提醒 ===\n"
        "請先完成 macro、priceAdjust、purgeItems、unpurgeIds、orders 的精準調控，最後再於 news 欄位附上剛好 5 條老玩家口吻的奇岩廣場快報。"
    )

    director_schema = {
        "type": "object",
        "properties": {
            "macro": {
                "type": "object",
                "properties": {
                    "craftBias": {
                        "type": "object",
                        "properties": {
                            "mid": {"type": "number"},
                            "weapon": {"type": "number"},
                            "armor": {"type": "number"},
                        },
                        "required": ["mid", "weapon", "armor"],
                    },
                    "midBatchMax": {"type": "integer"},
                    "matExchangeBias": {
                        "type": "object",
                        "properties": {
                            str(mid_k): {"type": "number"}
                            for mid_k in EXCHANGE_MAT_IDS
                        },
                    },
                    "tierDiffUnlock": {
                        "type": "object",
                        "properties": {
                            tk: {"type": "string", "enum": ["none", "hard", "nightmare"]}
                            for tk in ("casual", "scalper", "regular", "whale")
                        },
                        "required": ["casual", "scalper", "regular", "whale"],
                    },
                    "sellUrgency": {"type": "number"},
                    "scalperBuyMax": {"type": "number"},
                    "gambleMood": {"type": "number"},
                    "upgMood": {"type": "number"},
                    "enchantMood": {"type": "number"},
                    "boxMood": {"type": "number"},
                },
                "required": ["craftBias", "midBatchMax", "sellUrgency", "scalperBuyMax", "gambleMood", "upgMood"],
            },
            "priceAdjust": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "scale": {"type": "number"},
                        "reason": {"type": "string"},
                    },
                    "required": ["id", "scale", "reason"],
                },
            },
            "purgeItems": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "maxEnch": {"type": "integer"},
                        "reason": {"type": "string"},
                    },
                    "required": ["id", "maxEnch", "reason"],
                },
            },
            "unpurgeIds": {
                "type": "array",
                "items": {"type": "integer"},
            },
            "orders": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "talRoute": {"type": "array", "items": {"type": "string"}},
                        "talReset": {"type": "boolean"},
                        "useDoll": {"type": "string", "enum": ["push", "always", "save"]},
                        "diffBias": {"type": "integer"},
                        "diffUnlock": {"type": "string", "enum": ["none", "hard", "nightmare", "lock"]},
                        "farmMode": {"type": "string", "enum": ["normal", "push", "safe", "gold", "elf_mat", "leather"]},
                        "avoidLastFail": {"type": "boolean"},
                        "mode": {"type": "string", "enum": ["herd_kite", "orbit_kite", "chase", "snipe_ranged"]},
                        "kiteDist": {"type": "integer"},
                        "aiLevel": {"type": "integer"},
                        "buildPreset": {"type": "string", "enum": ["bal", "swd", "crt", "tnk", "mag"]},
                        "pots": {"type": "integer"},
                        "potTier": {"type": "string", "enum": ["auto", "red", "orange", "white"]},
                        "autoPotPct": {"type": "integer"},
                        "shopBias": {"type": "string", "enum": ["dump", "hoard", "normal"]},
                        "gamble": {"type": "string", "enum": ["skip", "play", "high"]},
                        "upgFocus": {"type": "string", "enum": ["hp", "mp", "atk", "spd", "int", "mag", "mv"]},
                        "upgAllow": {"type": "boolean"},
                        "upgUnlockOff": {"type": "boolean"},
                        "title": {"type": "string"},
                        "note": {"type": "string"},
                    },
                    "required": ["id"],
                },
            },
            "news": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["macro", "orders", "news"],
    }

    try:
        import urllib.error

        gen_cfg_base = {
            "temperature": 0.15,
            "maxOutputTokens": 8192,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingLevel": "low"},
        }
        payload_schema = {
            "systemInstruction": {"parts": [{"text": system_instruction_txt}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": dict(gen_cfg_base, responseSchema=director_schema),
        }
        payload_noschema = {
            "systemInstruction": {"parts": [{"text": system_instruction_txt}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": dict(gen_cfg_base),
        }
        body_schema = json.dumps(payload_schema, ensure_ascii=False).encode("utf-8")
        body_noschema = json.dumps(payload_noschema, ensure_ascii=False).encode("utf-8")
        use_schema = True
        data: dict[str, Any] = {}
        parsed: Any = None
        last_err: Exception | None = None
        used_tier = key_cands[0][0]
        used_model = director_model
        free_note = "ok" if any(t == "free" for t, _ in key_cands) else "未設定 GEMINI_API_KEY"
        free_errs: list[str] = []

        # 主模型 gemini-3.8-flash 拉高逾時至 120s 並允許暫時性錯誤重試 1 次，仍不行再依序降階備援
        attempt_plan: list[tuple[str, str, str, int]] = []
        for cand_tier, cand_key in key_cands:
            if cand_tier == "free":
                free_models = [director_model] + [m for m in GEMINI_FREE_FALLBACK_MODELS if m != director_model]
                for fm in free_models:
                    attempt_plan.append((cand_tier, fm, cand_key, 2 if fm == director_model else 1))
            else:
                attempt_plan.append((cand_tier, director_model, cand_key, 2))

        for a_idx, (cand_tier, cand_model, cand_key, max_tries) in enumerate(attempt_plan):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand_model}:generateContent"
            last_err = None
            schema_retried = False
            _attempt = 0
            while _attempt < max_tries:
                try:
                    req = urllib.request.Request(
                        url,
                        data=(body_schema if use_schema else body_noschema),
                        headers={"Content-Type": "application/json", "x-goog-api-key": cand_key},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    txt = data["candidates"][0]["content"]["parts"][0]["text"]
                    m = re.search(r"\{.*\}", txt, re.S)
                    parsed = json.loads(m.group(0) if m else txt)
                    if isinstance(parsed, dict):
                        used_tier = cand_tier
                        used_model = cand_model
                        break
                    _attempt += 1
                except urllib.error.HTTPError as exc_http:
                    err_body = ""
                    try:
                        err_body = exc_http.read().decode("utf-8", errors="ignore")[:180]
                    except Exception:
                        pass
                    last_err = RuntimeError(f"HTTP {exc_http.code}: {err_body}")
                    parsed = None
                    if exc_http.code == 400 and use_schema and not schema_retried and any(k in err_body.lower() for k in ("schema", "state", "constraint")):
                        use_schema = False
                        schema_retried = True
                        print(f"[AI 總監 @tick={tick_now}] {cand_model} responseSchema 超出狀態限制，自動改用純 JSON 模式重試！")
                        continue
                    if exc_http.code in (400, 401, 403, 404, 429):
                        break
                    if exc_http.code in (500, 502, 503, 504) and _attempt + 1 < max_tries:
                        import time as _t_mod

                        _t_mod.sleep(3 * (_attempt + 1))
                    _attempt += 1
                except Exception as exc_try:
                    last_err = exc_try
                    parsed = None
                    if _attempt + 1 < max_tries:
                        import time as _t_mod

                        _t_mod.sleep(3 * (_attempt + 1))
                    _attempt += 1
            if isinstance(parsed, dict):
                if cand_tier == "free" and cand_model != director_model:
                    reason_tag = free_errs[0] if free_errs else "fallback"
                    free_note = f"free 改用 {cand_model} 成功 ({reason_tag})"[:160]
                break
            if cand_tier == "free":
                free_errs.append(f"{cand_model}:{str(last_err)[:60]}")
                free_note = "free key 失效: " + " | ".join(free_errs)[:140]
            if a_idx + 1 < len(attempt_plan):
                nxt_tier, nxt_model, _, _ = attempt_plan[a_idx + 1]
                print(f"[AI 總監 @tick={tick_now}] {cand_tier}/{cand_model} 失效 ({last_err})，改試 {nxt_tier}/{nxt_model}！")

        if not isinstance(parsed, dict):
            fr = ((data.get("candidates") or [{}])[0]).get("finishReason", "?") if isinstance(data, dict) else "?"
            raise RuntimeError(f"finishReason={fr}; {last_err}")

        um = data.get("usageMetadata") or {}
        ai_tk_start = len(state.setdefault("ticker", []))

        macro_in = parsed.get("macro")
        if isinstance(macro_in, dict):
            macro_out = state.setdefault("aiMacro", {"craftBias": {"mid": 1.0, "weapon": 1.0, "armor": 1.0}, "midBatchMax": 12, "matExchangeBias": {}, "sellUrgency": 1.0, "scalperBuyMax": 0.80, "gambleMood": 1.0, "upgMood": 1.0})
            cb_in = macro_in.get("craftBias")
            if isinstance(cb_in, dict):
                cb_out = macro_out.setdefault("craftBias", {"mid": 1.0, "weapon": 1.0, "armor": 1.0})
                for ck in ("mid", "weapon", "armor"):
                    if isinstance(cb_in.get(ck), (int, float)):
                        cb_out[ck] = round(max(0.01, min(5.0, float(cb_in[ck]))), 2)
            if isinstance(macro_in.get("midBatchMax"), (int, float)):
                macro_out["midBatchMax"] = max(1, min(200, int(round(float(macro_in["midBatchMax"])))))
            mat_ex_in = macro_in.get("matExchangeBias") or parsed.get("matExchangeBias")
            if isinstance(mat_ex_in, dict):
                mb_out = macro_out.setdefault("matExchangeBias", {})
                for mk_id, mv_w in mat_ex_in.items():
                    try:
                        iid_m = int(mk_id)
                        if iid_m in EXCHANGE_MAT_SET and isinstance(mv_w, (int, float)):
                            mb_out[str(iid_m)] = round(max(0.01, min(8.0, float(mv_w))), 2)
                    except Exception:
                        continue
            if isinstance(macro_in.get("sellUrgency"), (int, float)):
                macro_out["sellUrgency"] = round(max(0.50, min(1.50, float(macro_in["sellUrgency"]))), 2)
            if isinstance(macro_in.get("scalperBuyMax"), (int, float)):
                macro_out["scalperBuyMax"] = round(max(0.50, min(0.98, float(macro_in["scalperBuyMax"]))), 2)
            if isinstance(macro_in.get("gambleMood"), (int, float)):
                macro_out["gambleMood"] = round(max(0.01, min(3.0, float(macro_in["gambleMood"]))), 2)
            if isinstance(macro_in.get("upgMood"), (int, float)):
                macro_out["upgMood"] = round(max(0.0, min(3.0, float(macro_in["upgMood"]))), 2)
            if isinstance(macro_in.get("enchantMood"), (int, float)):
                macro_out["enchantMood"] = round(max(0.01, min(3.0, float(macro_in["enchantMood"]))), 2)
            if isinstance(macro_in.get("boxMood"), (int, float)):
                macro_out["boxMood"] = round(max(0.01, min(3.0, float(macro_in["boxMood"]))), 2)
            tdu_in = macro_in.get("tierDiffUnlock")
            if isinstance(tdu_in, dict):
                tdu_out = macro_out.setdefault("tierDiffUnlock", {"whale": "none", "regular": "none", "casual": "none", "scalper": "none"})
                tier_zh = {"whale": "課長", "regular": "一般玩家", "casual": "休閒新手", "scalper": "奇岩商人"}
                unlocked_msgs: list[str] = []
                for tk in ("whale", "regular", "casual", "scalper"):
                    if tk in tdu_in:
                        nv = _normalize_diff_unlock(tdu_in.get(tk))
                        if nv == "lock":
                            nv = "none"
                        old_v = _normalize_diff_unlock(tdu_out.get(tk))
                        tdu_out[tk] = nv
                        if nv in ("hard", "nightmare") and _DIFF_UNLOCK_RANK.get(nv, 0) > _DIFF_UNLOCK_RANK.get(old_v, 0):
                            unlocked_msgs.append(f"{tier_zh[tk]}→{'惡夢' if nv == 'nightmare' else '困難'}")
                if unlocked_msgs:
                    state.setdefault("ticker", []).append(
                        f"🔓【難度解鎖】AI 總監放寬中後期性格刷圖限制：{'、'.join(unlocked_msgs)}！"
                    )

        # 校準物價基準倍率 (打破 0.60x~1.45x 死鎖)
        adj_cnt = 0
        adj_logs: list[dict[str, Any]] = []
        base_scales = state.setdefault("marketBaseScale", {})
        for pa in (parsed.get("priceAdjust") or [])[:25]:
            if not isinstance(pa, dict):
                continue
            try:
                iid_p = int(pa.get("id", 0))
                sc_p = round(max(0.10, min(5.0, float(pa.get("scale", 1.0)))), 2)
            except Exception:
                continue
            if iid_p not in db.items or iid_p in db.no_sell:
                continue
            base_scales[str(iid_p)] = sc_p
            mk0 = f"{iid_p}_0"
            if mk0 in market_now and iid_p in db.market_base:
                target_p = max(20, int(round((db.market_base[iid_p] * sc_p) / 5.0) * 5))
                market_now[mk0] = max(20, int(round((market_now[mk0] * 0.5 + target_p * 0.5) / 5.0) * 5))
            adj_cnt += 1
            adj_logs.append({
                "id": iid_p,
                "name": db.items[iid_p].get("name", f"#{iid_p}"),
                "scale": sc_p,
                "reason": str(pa.get("reason") or "")[:28],
            })

        # 解除禁上架商品
        purged_map = state.setdefault("purgedShopIds", {})
        purged_until = state.setdefault("purgedShopUntil", {})
        unpurge_logs: list[dict[str, Any]] = []
        for up_id in (parsed.get("unpurgeIds") or []):
            try:
                uid_i = int(up_id)
            except Exception:
                continue
            key_u = str(uid_i)
            if key_u in purged_map:
                purged_map.pop(key_u, None)
                purged_until.pop(key_u, None)
                unpurge_logs.append({"id": uid_i, "name": (db.items.get(uid_i) or {}).get("name", f"#{uid_i}")})
        if unpurge_logs:
            re_names = "、".join(u["name"] for u in unpurge_logs[:5])
            state.setdefault("ticker", []).append(
                f"🔔【總監復刻】市場需求回溫，「{re_names}」即日起解除停產，重開上架與打造！"
            )

        # AI 總監下架刪除後期過剩基礎武防（嚴禁刪除傳奇武器/捲軸/素材原料/倖存幣/復活卷/神話詞綴/+4以上高強化品），停產持續 12 tick 自動解除
        protected_ids = {
            SCROLL_ARMOR_NORMAL, SCROLL_WEAPON_NORMAL, SCROLL_ARMOR_BLESSED, SCROLL_WEAPON_BLESSED,
            SCROLL_ARMOR_PERFECT, SCROLL_WEAPON_PERFECT, SCROLL_GOLD_COIN, 40089, 40010, 40013, 40014, 40068, 40016,
            40737, 41244, 49099, 49500,
        }
        purged_cnt = 0
        purge_logs: list[dict[str, Any]] = []
        for pg in (parsed.get("purgeItems") or [])[:12]:
            if not isinstance(pg, dict):
                continue
            try:
                iid_del = int(pg.get("id", 0))
                max_e = max(0, min(5, int(pg.get("maxEnch", 0))))
            except Exception:
                continue
            it_del = db.items.get(iid_del)
            if (
                not it_del
                or iid_del in protected_ids
                or iid_del in db.recipe_inputs
                or iid_del in PRIORITY_SCARCE_EQUIP_IDS
                or str(iid_del) in purged_map
                or it_del.get("kind") not in ("weapon", "armor")
                or it_del.get("lg")
                or it_del.get("type") in ("scroll", "coin")
                or _is_lifesteal_gear(db, iid_del)
            ):
                continue
            purged_map[str(iid_del)] = max_e
            purged_until[str(iid_del)] = int(tick_now) + PURGE_DURATION_TICKS
            removed_listings = 0
            for npc in npcs:
                shop_l = npc.get("shop") or []
                new_shop = []
                removed_npc = 0
                for lst in shop_l:
                    if "mcard" not in lst and int(lst.get("item", 0)) == iid_del and int(lst.get("ench", 0)) <= max_e and not lst.get("wx") and not _is_lifesteal_gear(db, iid_del, lst.get("wx")):
                        _rn = int(lst.get("n", 1))
                        removed_listings += _rn
                        removed_npc += _rn
                        continue
                    new_shop.append(lst)
                if len(new_shop) != len(shop_l):
                    npc["shop"] = new_shop
                bag_l = npc.get("bag") or {}
                for bk in list(bag_l.keys()):
                    bi, be, _, bwx = bag_key_parse(bk)
                    if bi == iid_del and be <= max_e and not bwx and not _is_lifesteal_gear(db, bi, bwx):
                        removed_npc += max(1, int(bag_l.get(bk, 1) or 1))
                        del bag_l[bk]
                if removed_npc > 0:
                    _alog = npc.setdefault("actLog", [])
                    _alog.append({"t": tick_now, "msg": f"🗑️【總監清場】下架／清理「{it_del['name']}」(≤+{max_e}) 共 {removed_npc} 件"[:120]})
                    _cut = tick_now - 66
                    npc["actLog"] = [x for x in _alog if int(x.get("t", 0)) >= _cut][-66:]
            purged_cnt += 1
            purge_logs.append({
                "id": iid_del,
                "name": it_del.get("name", f"#{iid_del}"),
                "maxEnch": max_e,
                "removed": removed_listings,
                "reason": str(pg.get("reason") or "")[:28],
            })
            if removed_listings > 0:
                state.setdefault("ticker", []).append(
                    f"🧹【總監清場】「{it_del['name']}」(≤+{max_e}) 市場嚴重過剩，已下架清理 {removed_listings} 件並暫停製作！"
                )

        applied = 0
        order_logs: list[dict[str, Any]] = []
        for od in (parsed.get("orders") or [])[:40]:
            if not isinstance(od, dict):
                continue
            npc = npc_by_id.get(str(od.get("id", "")))
            if not npc:
                continue
            ai_dir = npc.setdefault("aiDir", {})
            act_parts: list[str] = []
            tr = od.get("talRoute")
            if isinstance(tr, list):
                valid_br = [b for b in dict.fromkeys(str(x).upper() for x in tr) if b in ("S", "A", "G", "T", "C")]
                if valid_br:
                    tal = ensure_npc_tal(npc, rng)
                    for b in ("C", "S", "A", "G", "T"):
                        if b not in valid_br:
                            valid_br.append(b)
                    tal["route"] = valid_br
                    reset_done = False
                    if od.get("talReset") is True:
                        used_pts = tal_summary(npc)["used"]
                        if used_pts > 0:
                            tal["n"] = {}
                            reset_done = True
                            state.setdefault("ticker", []).append(
                                f"🔄【天賦洗點】「{npc['name']}」免費重置天賦路線，改走 {''.join(valid_br[:2])} 流！"
                            )
                    allocate_npc_talents(npc, rng)
                    act_parts.append(f"路線{''.join(valid_br[:3])}" + ("(洗點)" if reset_done else ""))
            if od.get("title"):
                clean_title = str(od["title"]).strip()[:10]
                if clean_title and clean_title != str(npc.get("name") or "").strip():
                    ai_dir["title"] = clean_title
                    act_parts.append(f"封號:{clean_title}")
            ud = str(od.get("useDoll", "")).lower()
            if ud in ("always", "push", "save"):
                ai_dir["useDoll"] = ud
                act_parts.append(f"娃娃:{ud}")
            if od.get("diffBias") in (-1, 0, 1, 2):
                ai_dir["diffBias"] = int(od["diffBias"])
                act_parts.append(f"難度{ai_dir['diffBias']:+d}")
            if "diffUnlock" in od:
                du_n = _normalize_diff_unlock(od.get("diffUnlock"))
                ai_dir["diffUnlock"] = du_n
                if du_n in ("hard", "nightmare"):
                    act_parts.append(f"解鎖{'惡夢' if du_n == 'nightmare' else '困難'}")
                elif du_n == "lock":
                    act_parts.append("維持性格難度")
            if od.get("mode") in ("herd_kite", "orbit_kite", "chase", "snipe_ranged"):
                fixed_m = _clamp_npc_mode_for_cls(npc.get("cls", "knight"), od.get("mode"))
                if fixed_m:
                    ai_dir["mode"] = fixed_m
                    kd_val = f"/{max(100, min(250, int(od['kiteDist'])))}" if isinstance(od.get("kiteDist"), (int, float)) else ""
                    act_parts.append(f"走位:{ai_dir['mode']}{kd_val}")
            if isinstance(od.get("kiteDist"), (int, float)):
                ai_dir["kiteDist"] = max(100, min(250, int(od["kiteDist"])))
            if isinstance(od.get("aiLevel"), (int, float)):
                ai_lv_v = max(2, min(5, int(round(float(od["aiLevel"])))))
                ai_dir["aiLevel"] = ai_lv_v
                act_parts.append(f"AI等級:Lv.{ai_lv_v}")
            bp_v = _normalize_preset_id(od.get("buildPreset"))
            if bp_v:
                ai_dir["buildPreset"] = bp_v
                act_parts.append(f"流派:{AI_PRESET_ZH.get(bp_v, bp_v)}")
            if isinstance(od.get("pots"), (int, float)):
                pots_v = max(25, min(100, int(round(float(od["pots"])))))
                ai_dir["pots"] = pots_v
                act_parts.append(f"帶水:{pots_v}")
            pt_v = _normalize_pot_tier(od.get("potTier"))
            if pt_v:
                ai_dir["potTier"] = pt_v
                act_parts.append(f"水種:{pt_v}")
            if isinstance(od.get("autoPotPct"), (int, float)):
                ap_v = max(70, min(90, int(round(float(od["autoPotPct"])))))
                ai_dir["autoPotPct"] = ap_v
                act_parts.append(f"喝水:{ap_v}%")
            sb = str(od.get("shopBias", "")).lower()
            if sb in ("dump", "hoard", "normal"):
                ai_dir["shopBias"] = sb
                act_parts.append(f"商店:{sb}")
            gb = str(od.get("gamble", "")).lower()
            if gb in ("skip", "play", "high"):
                ai_dir["gamble"] = gb
                act_parts.append(f"賭骰:{gb}")
            spec_u = _upg_class_spec(npc.get("cls", "knight"))
            core_ok = npc_upg_core_ready(npc)
            if isinstance(od.get("upgUnlockOff"), bool):
                if od["upgUnlockOff"] and core_ok:
                    ai_dir["upgUnlockOff"] = True
                    act_parts.append("解禁次要屬性")
                elif not od["upgUnlockOff"]:
                    ai_dir["upgUnlockOff"] = False
            uf = str(od.get("upgFocus", "")).lower()
            if uf in UPG_KEYS:
                unlocked_u = bool(ai_dir.get("upgUnlockOff") and core_ok)
                if not unlocked_u and uf in spec_u["locked"]:
                    uf = spec_u["main"]
                elif npc.get("cls") in ("mage", "ill") and uf == "mag" and int((npc.get("upg") or {}).get("int", 0)) < UPG_MAX:
                    uf = "int"
                ai_dir["upgFocus"] = uf
                act_parts.append(f"鍛鍊:{uf}")
            if isinstance(od.get("upgAllow"), bool):
                ai_dir["upgAllow"] = od["upgAllow"]
                if not od["upgAllow"]:
                    act_parts.append("暫停鍛鍊")
            fm_val = str(od.get("farmMode", "")).strip().lower()
            if fm_val in _FARM_MODES:
                if npc.get("tier") == "scalper" and fm_val in ("elf_mat", "leather"):
                    if ai_dir.get("farmMode") in ("elf_mat", "leather"):
                        ai_dir.pop("farmMode", None)
                else:
                    ai_dir["farmMode"] = fm_val
                    act_parts.append(f"農圖:{_FARM_MODE_ZH.get(fm_val, fm_val)}")
            if isinstance(od.get("avoidLastFail"), bool):
                if od["avoidLastFail"]:
                    fail_seg = ""
                    for r_cl in reversed(npc.get("combatLog") or []):
                        if not r_cl.get("win") and r_cl.get("seg"):
                            fail_seg = str(r_cl["seg"])
                            break
                    if fail_seg:
                        ai_dir["avoidSeg"] = fail_seg
                        ai_dir["avoidUntil"] = tick_now + 12
                        act_parts.append(f"避圖:{fail_seg}")
                else:
                    ai_dir.pop("avoidSeg", None)
                    ai_dir.pop("avoidUntil", None)
            if od.get("note"):
                ai_dir["note"] = str(od["note"])[:24]
            applied += 1
            order_logs.append({
                "id": str(npc["id"]),
                "name": npc.get("name", ""),
                "cls": npc.get("cls", ""),
                "tier": npc.get("tier", ""),
                "lv": int(npc.get("lv", 1)),
                "acts": act_parts,
                "note": str(od.get("note") or "")[:36],
            })

        news = parsed.get("news")
        news_list: list[str] = []
        ticker_ai = state.setdefault("ticker", [])
        if isinstance(news, list):
            for x in news[:5]:
                clean_n = re.sub(r"[(\[（【]?\s*npc_\d+\s*[)\]）】]?", "", str(x), flags=re.I).strip()
                if clean_n:
                    news_list.append(clean_n)
            for line in reversed(news_list):
                ticker_ai.append(f"🗞️【奇岩日報】{line}")
        _prefix_ticker_tick(ticker_ai, ai_tk_start, tick_now)
        state["ticker"] = _trim_ticker_per_cat(ticker_ai, 20)

        ai_hist = state.setdefault("aiHistory", [])
        ai_hist.append({
            "t": tick_now,
            "model": used_model,
            "tier": used_tier,
            "freeNote": free_note,
            "inTok": um.get("promptTokenCount"),
            "outTok": um.get("candidatesTokenCount"),
            "macro": state.get("aiMacro"),
            "news": news_list,
            "priceAdj": adj_logs,
            "purged": purge_logs,
            "unpurged": unpurge_logs,
            "orders": order_logs,
        })
        if len(ai_hist) > 24:
            state["aiHistory"] = ai_hist[-24:]

        state["lastAi"] = {
            "tick": tick_now,
            "model": used_model,
            "tier": used_tier,
            "freeNote": free_note,
            "applied": applied,
            "priceAdj": adj_cnt,
            "purged": purged_cnt,
            "inTok": um.get("promptTokenCount"),
            "outTok": um.get("candidatesTokenCount"),
        }
        tier_lbl = "Free" if used_tier == "free" else "Paid備援"
        print(
            f"[AI 總監 @tick={tick_now}] {used_model} ({tier_lbl}) 批次決策完成：調整 {applied} 位冒險者 / 校準 {adj_cnt} 項物價 / 清場 {purged_cnt} 項"
            f" | tokens in={um.get('promptTokenCount', '?')} out={um.get('candidatesTokenCount', '?')}"
        )
    except Exception as e:
        ai_hist = state.setdefault("aiHistory", [])
        ai_hist.append({"t": tick_now, "model": director_model, "tier": "fallback_0tok", "error": str(e)[:160], "orders": [], "priceAdj": [], "purged": []})
        if len(ai_hist) > 24:
            state["aiHistory"] = ai_hist[-24:]
        state["lastAi"] = {"tick": tick_now, "model": director_model, "tier": "fallback_0tok", "error": str(e)[:160]}
        print(f"[AI 總監 @tick={tick_now}] {director_model} 呼叫略過，退回 0-Token 預設規則 ({e})")


def build_public_world(state: dict[str, Any], db: GameDatabase, use_ai: bool = False) -> dict[str, Any]:
    npcs_pub: list[dict[str, Any]] = []
    vil_cnt = 0
    bat_cnt = 0
    lvs: list[int] = []
    market: dict[str, int] = state.get("market", {})

    for npc in state["npcs"]:
        st = npc.get("state", "village")
        if st == "village":
            vil_cnt += 1
        else:
            bat_cnt += 1
        lvs.append(npc["lv"])

        hp_g, mp_g = npc_base_hp_mp(npc["cls"], npc["lv"], npc["stats"])
        eq_list = []
        for slot, item in npc["eq"].items():
            entry: dict[str, Any] = {"id": item["id"], "n": 1, "ench": item.get("ench", 0), "eq": slot}
            if item.get("aff"):
                entry["aff"] = item["aff"]
            if item.get("wx"):
                entry["wx"] = item["wx"]
            eq_list.append(entry)
        w_eq = npc["eq"].get("weapon") or {"id": db.startw.get(npc["cls"], 172), "ench": 0}

        shop_pub = []
        for lst in npc.get("shop", []):
            if "mcard" in lst:
                shop_pub.append({
                    "id": lst["id"],
                    "mcard": int(lst["mcard"]),
                    "star": int(lst.get("star", 1)),
                    "n": lst.get("n", 1),
                    "price": lst["price"],
                })
                continue
            s_entry: dict[str, Any] = {
                "id": lst["id"],
                "item": lst["item"],
                "ench": lst.get("ench", 0),
                "n": lst.get("n", 1),
                "price": lst["price"],
            }
            if lst.get("aff"):
                s_entry["aff"] = lst["aff"]
            if lst.get("wx"):
                s_entry["wx"] = lst["wx"]
            shop_pub.append(s_entry)

        msock_pub: dict[str, list[dict[str, int]]] = {}
        raw_sock = (npc.get("mcards") or {}).get("sock") or {}
        for sk_slot, sk_list in raw_sock.items():
            if sk_slot in npc["eq"] and sk_slot in db.msock_slots and sk_list:
                msock_pub[sk_slot] = [{"m": int(c["m"]), "s": int(c["s"])} for c in sk_list[: db.msock_slots[sk_slot]]]
        mc_sum = npc_mcard_summary(npc)

        npc_def = calc_npc_def_stats(npc, db)
        npc_pub_row: dict[str, Any] = {
            "id": npc["id"],
            "name": npc["name"],
            "cls": npc["cls"],
            "sex": npc["sex"],
            "tier": npc["tier"],
            "lv": npc["lv"],
            "ac": npc_def["ac"],
            "mr": npc_def["mr"],
            "dr": npc_def["dr"],
            "hpG": hp_g,
            "mpG": mp_g,
            "gold": npc["gold"],
            "lawful": int(npc.get("lawful", 0)),
            "stats": npc["stats"],
            "eq": eq_list,
            "weapon": {"id": w_eq["id"], "n": 1, "ench": w_eq.get("ench", 0), "eq": "weapon"},
            "state": st,
            "talk": npc.get("talk", ""),
            "shout": npc.get("shout"),
            "shop": shop_pub,
        }
        if msock_pub:
            npc_pub_row["msock"] = msock_pub
        if mc_sum.get("t", 0) > 0:
            npc_pub_row["mcSum"] = mc_sum
        t_sum = tal_summary(npc)
        if t_sum["total"] > 0 or t_sum["used"] > 0:
            tal_pub: dict[str, Any] = {"u": t_sum["used"], "t": t_sum["total"], "br": t_sum["br"]}
            ai_note = str((npc.get("aiDir") or {}).get("note") or "").strip()
            if ai_note:
                tal_pub["note"] = ai_note
            npc_pub_row["tal"] = tal_pub
        d_obj = ensure_npc_dolls(npc)
        if d_obj["own"] or d_obj["tok"] > 0:
            sel_id = d_obj.get("sel") or (d_obj["own"][0] if d_obj["own"] else "")
            sel_nm = (db.dolls.get(sel_id) or {}).get("name", "") if sel_id else ""
            npc_pub_row["doll"] = {"c": len(d_obj["own"]), "tok": d_obj["tok"], "nm": sel_nm}
        rev_c = int((npc.get("bag") or {}).get("40089:0:", 0))
        if rev_c > 0:
            npc_pub_row["rev"] = rev_c
        upg_d = ensure_npc_upg(npc)
        if sum(upg_d.values()) > 0:
            npc_pub_row["upg"] = upg_d
        coll_sum = npc_coll_summary(npc, db)
        if coll_sum.get("s", 0) > 0:
            npc_pub_row["coll"] = coll_sum
        cb_d = npc.get("cardCodex") if isinstance(npc.get("cardCodex"), dict) else None
        if cb_d and cb_d.get("bonus", 0) > 0:
            npc_pub_row["cardCodex"] = cb_d
        coin_c = int((npc.get("bag") or {}).get(f"{SCROLL_GOLD_COIN}:0:", 0))
        if coin_c > 0:
            npc_pub_row["coin"] = coin_c
        dq_now = ensure_npc_dq(npc, int(state.get("tick", 0)), random.Random(0))
        npc_pub_row["dqDone"] = sum(1 for q in dq_now.get("list") or [] if q.get("got"))
        ai_title = str((npc.get("aiDir") or {}).get("title") or "").strip()
        if ai_title:
            npc_pub_row["aiTitle"] = ai_title
        if npc.get("whaleRetire"):
            npc_pub_row["whaleRetire"] = True
        npcs_pub.append(npc_pub_row)

    # 輸出全服部分關鍵物價行情給前端「向 NPC 兜售」查價用（已套用當日事件 × 股市 × 天氣倍率）
    # +0 統一用 str(iid)（與 sim_world.js 查價相容且避免同時輸出 "40014" 與 "40014_0" 造成行情表重複）
    price_map: dict[str, int] = {}
    for iid in db.items:
        price_map[str(iid)] = calc_live_price(db, iid, 0, market, state)
    for mk, mv in market.items():
        # 例如 "180_7" 或 "40014_0"
        parts_mk = mk.split("_")
        iid_mk = int(parts_mk[0])
        ench_mk = int(parts_mk[1]) if len(parts_mk) > 1 else 0
        val_mk = max(15, int(round(mv * item_event_mult(db, state, iid_mk) / 5.0) * 5))
        out_k = str(iid_mk) if ench_mk == 0 else mk
        price_map[out_k] = val_mk

    item_qual_map: dict[str, list[float]] = {}
    for iid_q, it_q in db.items.items():
        if it_q.get("kind") not in ("weapon", "armor"):
            continue
        b0_q = float(market.get(f"{iid_q}_0", db.market_base.get(iid_q, 1000)))
        pwr0_q = round(float(db.item_base_power0.get(iid_q, 0.0)), 1)
        qual_q = round(_item_ench_quality_weight(db, iid_q, it_q, b0_q), 2)
        item_qual_map[str(iid_q)] = [pwr0_q, qual_q]

    now_iso = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds")
    world = {
        "version": f"sim_{state['tick']:05d}",
        "tick": state["tick"],
        "ticksPerHour": int(state.get("ticksPerHour") or 4),
        "updatedAt": now_iso,
        "stats": {
            "totalNpcs": len(npcs_pub),
            "onlineVillage": vil_cnt,
            "onlineBattle": bat_cnt,
            "avgLv": round(sum(lvs) / max(1, len(lvs)), 1),
            "retiredCount": state.get("retiredCount", 0),
            "retiredByTier": {t: int((state.get("retiredByTier") or {}).get(t, 0)) for t in TIER_COUNTS},
            "totalListings": sum(len(n["shop"]) for n in npcs_pub),
        },
        "dailyEvent": state.get("dailyEvent"),
        "aiMacro": state.get("aiMacro"),
        "aiDirector": state.get("lastAi"),
        "scrollSurgeUntil": state.get("scrollSurgeUntil") or {},
        "dropPauseUntil": state.get("dropPauseUntil") or {},
        "aiLog": (state.get("aiHistory") or [])[-20:],
        "marketRef": price_map,
        "itemQual": item_qual_map,
        "npcs": npcs_pub,
        "ticker": list(reversed(_trim_ticker_per_cat(state.get("ticker") or [], 20))),
    }
    return world


def main() -> None:
    parser = argparse.ArgumentParser(description="70 NPC 模擬器：生成本機/GitHub Actions world_state.json")
    base_dir = Path(__file__).resolve().parent.parent
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent / "data", help="70 NPC 模擬器資料來源目錄")
    parser.add_argument("--state-file", type=Path, default=Path(__file__).resolve().parent / "npc_state.json", help="私有模擬狀態保存檔")
    parser.add_argument("--ticks", type=int, default=1, help="每次執行推進幾個虛擬小時 (預設 1)")
    parser.add_argument("--days", type=float, default=0, help="推進天數（會覆蓋 --ticks，如 --days 7）")
    parser.add_argument("--reset", action="store_true", help="重置世界並重跑開服狀態")
    parser.add_argument("--warmup-ticks", type=int, default=1000, help="重置時的暖機虛擬小時數（設 0 則 70 人全員自 tick=0 Lv.1 起步）")
    parser.add_argument("--seed", type=int, default=None, help="固定亂數種子方便測試重現")
    parser.add_argument("--retire-lv", type=int, default=50, help="滿級退坑門檻等級 (預設 50)")
    parser.add_argument("--keep-roster", action="store_true", help="搭配 --reset 使用：保留原 70 位角色名稱與職業，全員歸零 Lv.1")
    parser.add_argument("--offline", action="store_true", help="停用外部氣象/股市連線，純以內建亂數演算")
    parser.add_argument("--ai", action="store_true", help="有設定 API KEY 時啟用批次 AI 總監 (gemini-3.8-flash)")
    parser.add_argument("--llm-every", type=int, default=10, help="啟用 --ai 時每隔幾個 tick 介入 1 次 LLM 總監（預設 10；<=0 代表僅結束時 1 次）")
    parser.add_argument("--llm-ticks", type=str, default="", help="啟用 --ai 時指定要介入的步數/tick 清單（如 8,9,10；有設則覆蓋 --llm-every）")
    parser.add_argument("--ticks-per-hour", type=int, default=0, help="記錄外部排程每小時推進的虛擬小時數給前端顯示（>0 時更新 state['ticksPerHour']）")
    parser.add_argument("--workers", type=int, default=0, help="headless 並行瀏覽器數量（預設 0=自動依 CPU 核心數）")
    parser.add_argument(
        "--combat-mode",
        choices=["headless", "formula"],
        default="headless",
        help="戰局運算模式: headless=以真實 game.js 無頭實戰(做法A,預設), formula=純公式估算",
    )
    parser.add_argument(
        "--client-dir",
        type=Path,
        default=None,
        help="headless 模式使用的前端目錄（含 index.html 與 game.js；未指定時自動搜尋）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        nargs="*",
        default=[
            base_dir / "1_完整版" / "world_state.json",
        ],
        help="輸出 world_state.json 的目標路徑清單",
    )
    args = parser.parse_args()
    _t_all0 = time.perf_counter()
    perf: dict[str, Any] = {
        "init_sec": 0.0,
        "pool_boot_sec": 0.0,
        "combat_sec": 0.0,
        "tick_other_sec": 0.0,
        "llm_sec": 0.0,
        "save_sec": 0.0,
        "real_runs": 0,
        "cache_hits": 0,
        "llm_calls": 0,
    }
    setattr(args, "_perf", perf)

    _t_init0 = time.perf_counter()
    rng = random.Random(args.seed)
    db = GameDatabase(args.data_dir)

    state_file: Path = args.state_file
    state_file.parent.mkdir(parents=True, exist_ok=True)

    is_fresh = args.reset or not state_file.exists()
    if is_fresh:
        print(f"[初始化] 從 {args.data_dir} 載入 {len(db.items)} 件道具、{len(db.monsters)} 隻怪物、{len(db.stages)} 張地圖")
        if args.keep_roster and state_file.exists():
            prev_state = json.loads(state_file.read_text(encoding="utf-8"))
            used_keep: set[str] = set()
            all_rosters = [
                create_new_npc(
                    pn["id"],
                    pn["cls"],
                    pn["tier"],
                    used_keep,
                    db,
                    rng,
                    whale_retire=bool(pn.get("whaleRetire")),
                    fixed_name=pn.get("name"),
                    fixed_sex=pn.get("sex"),
                )
                for pn in prev_state.get("npcs", [])
            ]
            ensure_whale_retire_elites(all_rosters)
            print(f"[保留名單] 沿用原 {len(all_rosters)} 位角色名稱與職業重開服")
        else:
            all_rosters = make_npc_roster(db, rng)
        rng.shuffle(all_rosters)
        warmup_ticks = max(0, int(args.warmup_ticks))
        cohorts = [all_rosters[0:22], all_rosters[22:42], all_rosters[42:58], all_rosters[58:70]]
        state = {
            "tick": 0,
            "retiredCount": 0,
            "retiredByTier": {t: 0 for t in TIER_COUNTS},
            "nextSeq": 1000,
            "market": {},
            "ticker": [],
            "npcs": list(all_rosters) if warmup_ticks < 4 else list(cohorts[0]),
        }
        if warmup_ticks > 0:
            if warmup_ticks >= 4:
                c1_t = min(warmup_ticks - 1, max(1, round(warmup_ticks * 0.144)))
                c2_t = min(warmup_ticks - 1, max(c1_t + 1, round(warmup_ticks * 0.252)))
                c3_t = min(warmup_ticks - 1, max(c2_t + 1, round(warmup_ticks * 0.312)))
            else:
                c1_t = c2_t = c3_t = -1
            print(f"[暖機] 進行 {warmup_ticks} 小時開服生態預演（7 職業各 10 人，分批入服打造各等級梯度）...")
            for t in range(warmup_ticks):
                if t == c1_t:
                    state["npcs"].extend(cohorts[1])
                elif t == c2_t:
                    state["npcs"].extend(cohorts[2])
                elif t == c3_t:
                    state["npcs"].extend(cohorts[3])
                allow_live = (not args.offline) and (t >= max(0, warmup_ticks - 24))
                simulate_tick(state, db, rng, args, allow_live_event=allow_live, allow_retire=not args.keep_roster)
    else:
        state = json.loads(state_file.read_text(encoding="utf-8"))
        for _npc in state.get("npcs", []):
            ensure_npc_mcards(_npc, db, rng)
            ensure_npc_tal(_npc, rng)
            allocate_npc_talents(_npc, rng)
            ensure_npc_upg(_npc)
            sanitize_npc_upg_focus(_npc)
            ensure_npc_dolls(_npc)
            sanitize_npc_two_hand(_npc, db)
            sanitize_npc_ai_tactics(_npc)
        ensure_whale_retire_elites(state.get("npcs", []))
        _sanitize_purged_shop_ids(state, db)
        if not args.offline:
            try:
                from cloud_trades import apply_cloud_trades
                apply_cloud_trades(state, db, self_bag_add, TIER_GOLD_CAP, _wx_short_tag, _listing_display)
                state["ticker"] = _trim_ticker_per_cat(state.get("ticker") or [], 20)
            except Exception as _ct_err:
                print(f"[雲端市集] 同步失敗（不影響模擬）: {_ct_err}")
    perf["init_sec"] = round(time.perf_counter() - _t_init0, 3)

    llm_tick_set: set[int] = set()
    for _tok in str(getattr(args, "llm_ticks", "") or "").split(","):
        _tok = _tok.strip()
        if _tok.isdigit() and int(_tok) > 0:
            llm_tick_set.add(int(_tok))

    def _should_run_llm(step_idx: int) -> bool:
        if not args.ai:
            return False
        step_num = step_idx + 1
        if llm_tick_set:
            return step_num in llm_tick_set or int(state.get("tick", 0)) in llm_tick_set
        return args.llm_every > 0 and step_num % args.llm_every == 0

    run_ticks = int(round(args.days * 24)) if args.days > 0 else max(0, args.ticks)
    if getattr(args, "ticks_per_hour", 0) > 0:
        state["ticksPerHour"] = max(1, int(args.ticks_per_hour))
    else:
        state.setdefault("ticksPerHour", 4)
    if not is_fresh or args.days > 0 or args.warmup_ticks == 0:
        engine_ctx = None
        if run_ticks > 0 and args.combat_mode == "headless":
            sim_dir = Path(__file__).resolve().parent
            cand_dirs = [
                p for p in [args.client_dir, args.data_dir, sim_dir / "client", base_dir / "1_完整版"] if p is not None
            ]
            c_dir = next(
                (p for p in cand_dirs if (p / "headless.html").exists() or (p / "index.html").exists()),
                None,
            )
            if c_dir is None:
                raise FileNotFoundError(f"headless 模式找不到含 headless.html / index.html 的前端目錄（已搜尋：{cand_dirs}）")
            from headless_combat import HeadlessCombatPool

            engine_ctx = HeadlessCombatPool(c_dir, workers=args.workers)
            print(f"[模式] 做法 A：真實 game.js 無頭物理實戰（來源：{c_dir}，引擎={engine_ctx.engine_name}，並行數={engine_ctx.workers}）")
        elif run_ticks > 0:
            print("[模式] 傳統數學公式模擬 (formula)")

        if engine_ctx is not None:
            _t_boot0 = time.perf_counter()
            with engine_ctx as combat_engine:
                perf["pool_boot_sec"] = round(time.perf_counter() - _t_boot0, 3)
                for step_i in range(run_ticks):
                    t_tick0 = dt.datetime.now()
                    _cb_before = perf["combat_sec"]
                    is_today_window = (not args.offline) and (run_ticks <= 24 or step_i >= run_ticks - 24)
                    simulate_tick(state, db, rng, args, allow_live_event=is_today_window, combat_engine=combat_engine, allow_retire=not args.keep_roster)
                    tick_sec = (dt.datetime.now() - t_tick0).total_seconds()
                    perf["tick_other_sec"] += max(0.0, tick_sec - (perf["combat_sec"] - _cb_before))
                    print(f"[進度] tick {step_i + 1}/{run_ticks} (世界 tick={state['tick']}) | {tick_sec:.1f}s", flush=True)
                    if _should_run_llm(step_i):
                        _t_llm0 = time.perf_counter()
                        run_gemini_director(state, db, rng)
                        perf["llm_sec"] += time.perf_counter() - _t_llm0
                        perf["llm_calls"] += 1
                    if (step_i + 1) % 10 == 0 and step_i + 1 < run_ticks:
                        _t_ckpt0 = time.perf_counter()
                        state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
                        _ckpt_w = build_public_world(state, db, use_ai=args.ai)
                        _ckpt_j = json.dumps(_ckpt_w, ensure_ascii=False, separators=(",", ":"))
                        for _op in args.out:
                            _op.parent.mkdir(parents=True, exist_ok=True)
                            _op.write_text(_ckpt_j, encoding="utf-8")
                        perf["save_sec"] += time.perf_counter() - _t_ckpt0
        else:
            for step_i in range(run_ticks):
                _t_tk0 = time.perf_counter()
                # 只在當次模擬的最後 24 tick（即「今天」）抓取真實台北天氣與台美股，歷史大量預演不洗 API
                is_today_window = (not args.offline) and (run_ticks <= 24 or step_i >= run_ticks - 24)
                simulate_tick(state, db, rng, args, allow_live_event=is_today_window, allow_retire=not args.keep_roster)
                perf["tick_other_sec"] += time.perf_counter() - _t_tk0
                if _should_run_llm(step_i):
                    _t_llm0 = time.perf_counter()
                    run_gemini_director(state, db, rng)
                    perf["llm_sec"] += time.perf_counter() - _t_llm0
                    perf["llm_calls"] += 1
        if run_ticks == 0 and (not args.offline) and state.get("dailyEvent"):
            refresh_daily_event_signals(state)
        if args.ai and run_ticks > 0 and not llm_tick_set and (args.llm_every <= 0 or run_ticks < args.llm_every):
            _t_llm0 = time.perf_counter()
            run_gemini_director(state, db, rng)
            perf["llm_sec"] += time.perf_counter() - _t_llm0
            perf["llm_calls"] += 1

    _t_save0 = time.perf_counter()
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    world = build_public_world(state, db, use_ai=args.ai)
    world_json = json.dumps(world, ensure_ascii=False, separators=(",", ":"))
    for out_path in args.out:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(world_json, encoding="utf-8")

    if not args.offline and run_ticks > 0:
        try:
            from cloud_trades import record_world_tick
            record_world_tick(state, db, world)
        except Exception as _wt_err:
            print(f"[世界快照] 記錄失敗（不影響模擬）: {_wt_err}")
    perf["save_sec"] = round(perf["save_sec"] + (time.perf_counter() - _t_save0), 3)
    perf["combat_sec"] = round(perf["combat_sec"], 3)
    perf["tick_other_sec"] = round(perf["tick_other_sec"], 3)
    perf["llm_sec"] = round(perf["llm_sec"], 3)
    perf["total_sec"] = round(time.perf_counter() - _t_all0, 3)
    last_ai = state.get("lastAi") if isinstance(state.get("lastAi"), dict) else {}
    perf["llm_model"] = last_ai.get("model")
    perf["llm_tier"] = last_ai.get("tier")
    perf_out = os.environ.get("SIM_PERF_FILE", "").strip()
    if perf_out:
        try:
            Path(perf_out).write_text(json.dumps(perf, ensure_ascii=False), encoding="utf-8")
        except Exception as _pf_err:
            print(f"[耗時輸出] 寫入失敗（不影響模擬）: {_pf_err}")

    # 統計驗證摘要
    by_cls = {c: 0 for c in CLASSES}
    by_tier = {t: 0 for t in TIER_COUNTS}
    lvs = []
    for n in world["npcs"]:
        by_cls[n["cls"]] += 1
        by_tier[n["tier"]] += 1
        lvs.append(n["lv"])
    avg_gold = sum(n["gold"] for n in world["npcs"]) // len(world["npcs"])
    print(f"[完成] tick={world['tick']} | 總 NPC={len(world['npcs'])} | 等級 {min(lvs)}~{max(lvs)} (均 {world['stats']['avgLv']}) | 人均金幣 {avg_gold:,}")
    print(f"       耗時拆解：總計={perf['total_sec']:.1f}s (載入={perf['init_sec']:.1f}s | Node啟動={perf['pool_boot_sec']:.1f}s | 戰鬥實戰={perf['combat_sec']:.1f}s [{perf['real_runs']}實跑/{perf['cache_hits']}快取] | 經濟/市場={perf['tick_other_sec']:.1f}s | LLM={perf['llm_sec']:.1f}s | 存檔={perf['save_sec']:.1f}s)")
    print(f"       職業分布={by_cls}")
    print(f"       生態分布={by_tier}")
    print(f"       個人商店架上總貨件={world['stats']['totalListings']} | 累計滿級退坑替換={world['stats']['retiredCount']} 人")
    for out_path in args.out:
        print(f"       輸出={out_path} ({out_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
