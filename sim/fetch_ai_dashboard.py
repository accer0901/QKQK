#!/usr/bin/env python3
"""Fetch sanitized AI character & run telemetry from Supabase into a static JSON file.

Security guarantee:
- Reads SUPABASE_URL and SUPABASE_SERVICE_KEY strictly from environment variables.
- Never writes credentials, raw account login IDs, passwords, item locks, tokens, or raw kv keys.
- Replaces account names with deterministic anonymous slot IDs (AI-01, AI-02, ...).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CLS_LABELS = {
    "elf": "妖精",
    "knight": "騎士",
    "royal": "王族",
    "mage": "法師",
    "darkelf": "黑暗妖精",
    "dk": "龍騎士",
    "ill": "幻術士",
}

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
_EXTRA_ARMORS: dict[int, dict[str, Any]] = {
    20017: {"kind": "armor", "ac": -4, "mdef": 0, "dr": 4, "add": {"dex": 2}},
    20074: {"kind": "armor", "ac": -2, "mdef": 15, "dr": 0, "add": {}},
    20107: {"kind": "armor", "ac": -7, "mdef": 0, "dr": 0, "add": {}},
    20110: {"kind": "armor", "ac": -5, "mdef": 4, "dr": 0, "add": {}},
    20128: {"kind": "armor", "ac": -8, "mdef": 0, "dr": 0, "add": {}},
    20313: {"kind": "armor", "ac": -1, "mdef": 0, "dr": 0, "add": {"dex": 3}},
}
_DADD_DEF: dict[int, dict[str, int]] = {
    26: {"dex": 5},
    151: {"ac": -5},
    168: {"ac": -7},
    68: {"dr": 3},
}
_DEF_DB_CACHE: tuple[dict[int, dict[str, Any]], dict[str, list[Any]]] | None = None


def _orig_lookup(tbl: list[list[tuple[int, int, int]]], cls_ord: int, val: int) -> int:
    for lo, hi, bonus in tbl[cls_ord] if 0 <= cls_ord < len(tbl) else []:
        if lo <= val <= hi:
            return bonus
    return 0


def _stat_mr(wis: int) -> int:
    if wis <= 14:
        return 0
    if wis <= 16:
        return 3
    if wis == 17:
        return 6
    if wis == 18:
        return 10
    if wis == 19:
        return 15
    if wis == 20:
        return 21
    if wis == 21:
        return 28
    if wis == 22:
        return 37
    if wis == 23:
        return 47
    if wis <= 29:
        return 50
    if wis <= 34:
        return 52
    if wis <= 39:
        return 55
    if wis <= 43:
        return 59
    if wis <= 46:
        return 62
    if wis <= 49:
        return 64
    return 65


def _stat_ac_dex(dex: int, lv: int) -> int:
    n = 8 if dex <= 9 else 7 if dex <= 12 else 6 if dex <= 15 else 5 if dex <= 17 else 4
    return (lv or 0) // n


def _load_def_db() -> tuple[dict[int, dict[str, Any]], dict[str, list[Any]]]:
    global _DEF_DB_CACHE
    if _DEF_DB_CACHE is not None:
        return _DEF_DB_CACHE
    items: dict[int, dict[str, Any]] = {k: dict(v) for k, v in _EXTRA_ARMORS.items()}
    dolls: dict[str, list[Any]] = {}
    data_dir = Path(__file__).resolve().parent / "data"
    dec = json.JSONDecoder()
    for fname in ("items.js", "items2.js", "items3.js"):
        p = data_dir / fname
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8", errors="ignore")
        idx = raw.find("{")
        if idx >= 0:
            try:
                obj, _ = dec.raw_decode(raw[idx:])
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if isinstance(v, dict):
                            items[int(k)] = v
            except Exception:
                pass
    craft_p = data_dir / "craftdb.js"
    if craft_p.exists():
        raw = craft_p.read_text(encoding="utf-8", errors="ignore")
        idx = raw.find("{")
        if idx >= 0:
            try:
                obj, _ = dec.raw_decode(raw[idx:])
                extra = obj.get("extraItems") if isinstance(obj, dict) else None
                if isinstance(extra, dict):
                    for k, v in extra.items():
                        if isinstance(v, dict):
                            items[int(k)] = v
            except Exception:
                pass
    for k, v in _EXTRA_ARMORS.items():
        items[k] = dict(v)
    doll_p = data_dir / "dolls.js"
    if doll_p.exists():
        raw = doll_p.read_text(encoding="utf-8", errors="ignore")
        idx = raw.find("[")
        if idx >= 0:
            try:
                arr, _ = dec.raw_decode(raw[idx:])
                if isinstance(arr, list):
                    for d in arr:
                        if isinstance(d, dict) and d.get("id") is not None:
                            dolls[str(d["id"])] = d.get("pw") if isinstance(d.get("pw"), list) else []
            except Exception:
                pass
    _DEF_DB_CACHE = (items, dolls)
    return _DEF_DB_CACHE


def calc_char_def_stats(
    cls: str,
    stats: dict[str, int],
    perm_lv: int,
    equipped: list[dict[str, Any]],
    doll_id: str | None = None,
    pots: dict[str, int] | None = None,
) -> dict[str, int]:
    """Mirror recalcActor(P) AC/MR/DR calculation from 1_完整版/game.js + stats.js."""
    items, dolls = _load_def_db()
    pt = pots if isinstance(pots, dict) else {}
    base_dex = int(stats.get("dex", 12))
    base_wis = int(stats.get("wis", 12))
    dex = base_dex + int(pt.get("dex") or 0)
    wis = base_wis + int(pt.get("wis") or 0)
    ac = 10
    mr = {"royal": 5, "knight": 0, "elf": 15, "mage": 25, "darkelf": 15, "dk": 5, "ill": 20}.get(cls, 0)  # 【特別版限定】各職業基底 MR
    dr = 0
    _MDEF_ENCH_PER = {20011: 1, 20110: 1, 330005: 1, 20056: 2, 20074: 2}  # 【特別版限定】抗魔裝強化加魔防
    for it in equipped:
        if not isinstance(it, dict) or it.get("id") is None:
            continue
        d = items.get(int(it["id"]))
        if not isinstance(d, dict):
            continue
        ench = int(it.get("ench") or 0)
        if d.get("kind") == "armor":
            ac += int(d.get("ac") or 0) - ench
            mr += int(d.get("mdef") or 0) + max(0, ench) * _MDEF_ENCH_PER.get(int(it["id"]), 0)
            dr += int(d.get("dr") or 0)
        add = d.get("add")
        if isinstance(add, dict):
            dex += int(add.get("dex") or 0)
            wis += int(add.get("wis") or 0)
    if doll_id and str(doll_id) in dolls:
        for row in dolls[str(doll_id)]:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                continue
            code, val = row[0], int(row[1] or 0)
            if code == "Doll_Ac":
                ac += val
            elif code == "Doll_Mr":
                mr += val
            elif code == "Doll_DmgDown":
                dr += val
            elif code == "Doll_Stat_Dex":
                dex += val
            elif code == "Doll_Stat_Wis":
                wis += val
            elif code == "Doll_Add_Skill" and val in _DADD_DEF:
                bonus = _DADD_DEF[val]
                ac += int(bonus.get("ac") or 0)
                dr += int(bonus.get("dr") or 0)
                dex += int(bonus.get("dex") or 0)
    cls_ord = _CLS_ORD.get(cls, 2)
    ac -= _orig_lookup(_ORIG_AC_TBL, cls_ord, base_dex)
    mr += _orig_lookup(_ORIG_MR_TBL, cls_ord, base_wis)
    mr += _stat_mr(wis)
    ac -= _stat_ac_dex(dex, int(perm_lv or 1))
    return {"ac": ac, "mr": mr, "dr": dr}


def sb_get(base_url: str, service_key: str, path: str) -> Any:
    base = base_url.strip().rstrip("/")
    if base.endswith("/rest/v1"):
        base = base[: -len("/rest/v1")]
    key = service_key.strip()
    url = f"{base}/rest/v1/{path}"
    headers = {
        "apikey": key,
        "Accept": "application/json",
        "User-Agent": "l1s-ai-dashboard-sync",
    }
    # 新版 sb_secret_ 金鑰不是 JWT，不可放在 Authorization: Bearer；僅舊版 service_role JWT 才需附帶
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(
        url,
        headers=headers,
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else []


def safe_json_loads(val: Any) -> Any:
    if isinstance(val, (dict, list)):
        return val
    if not isinstance(val, str) or not val.strip():
        return None
    try:
        return json.loads(val)
    except Exception:
        return None


def find_char_kv(kv: dict[str, Any], prefix: str, acct: str, char_name: str) -> Any:
    if not isinstance(kv, dict):
        return None
    exact = f"{prefix}@{acct}@{char_name}"
    if exact in kv:
        return safe_json_loads(kv[exact])
    mid = f"{prefix}@{acct}@"
    for k, v in kv.items():
        if isinstance(k, str) and k.startswith(mid):
            return safe_json_loads(v)
    return None


def sanitize_item_entry(it: Any) -> dict[str, Any] | None:
    if not isinstance(it, dict) or it.get("id") is None:
        return None
    out: dict[str, Any] = {
        "id": int(it["id"]),
        "n": int(it.get("n") or 1),
        "ench": int(it.get("ench") or 0),
    }
    if it.get("eq"):
        out["eq"] = str(it["eq"])[:24]
    if it.get("lk"):
        out["lk"] = 1
    aff_v = it.get("aff")
    if isinstance(aff_v, str) and aff_v.strip():
        out["aff"] = aff_v.strip()[:24]
    elif isinstance(aff_v, dict) and aff_v.get("k"):
        out["aff"] = str(aff_v["k"])[:24]
    if isinstance(it.get("wx"), dict):
        wx_clean: dict[str, Any] = {}
        for wk, wv in it["wx"].items():
            if not isinstance(wk, str) or len(wk) > 24:
                continue
            if isinstance(wv, (int, float, str)):
                wx_clean[wk] = wv
            elif wk == "a" and isinstance(wv, list):
                pairs_a = []
                for p in wv[:12]:
                    if isinstance(p, (list, tuple)) and len(p) >= 2 and isinstance(p[0], str) and isinstance(p[1], (int, float)):
                        pairs_a.append([p[0][:24], p[1]])
                if pairs_a:
                    wx_clean["a"] = pairs_a
            elif wk == "t" and isinstance(wv, list):
                pairs_t = []
                for p in wv[:12]:
                    if isinstance(p, (list, tuple)) and len(p) >= 2:
                        pairs_t.append([str(p[0])[:32], str(p[1])[:32]])
                if pairs_t:
                    wx_clean["t"] = pairs_t
        if wx_clean:
            out["wx"] = wx_clean
    return out


def sanitize_character(row: dict[str, Any], slot_id: str) -> dict[str, Any]:
    acct = str(row.get("account") or "")
    blob = row.get("save_blob") if isinstance(row.get("save_blob"), dict) else {}
    chars = blob.get("chars") if isinstance(blob.get("chars"), list) else []
    kv = blob.get("kv") if isinstance(blob.get("kv"), dict) else {}

    char_name = str(row.get("char_name") or "").strip()
    lead = None
    for c in chars:
        if isinstance(c, dict) and str(c.get("name") or "").strip() == char_name:
            lead = c
            break
    if lead is None and chars and isinstance(chars[0], dict):
        lead = chars[0]
        if not char_name:
            char_name = str(lead.get("name") or "").strip()

    cls = str(row.get("cls") or (lead.get("cls") if lead else "") or "elf").strip()
    stats = (lead.get("stats") if isinstance(lead, dict) and isinstance(lead.get("stats"), dict) else {})
    safe_stats = {
        k: int(stats[k])
        for k in ("str", "dex", "con", "wis", "cha", "int")
        if k in stats and isinstance(stats[k], (int, float))
    }

    save2 = find_char_kv(kv, "l1s_save2", acct, char_name)
    inv_raw = save2.get("inv") if isinstance(save2, dict) and isinstance(save2.get("inv"), list) else []
    equipped: list[dict[str, Any]] = []
    bag_preview: list[dict[str, Any]] = []
    gold_from_inv = 0
    for item in inv_raw:
        clean = sanitize_item_entry(item)
        if not clean:
            continue
        if clean["id"] == 40308:
            gold_from_inv += clean["n"]
            continue
        if clean.get("eq"):
            equipped.append(clean)
        elif len(bag_preview) < 80:
            bag_preview.append(clean)

    pl_data = find_char_kv(kv, "l1s_pl", acct, char_name)
    perm_exp = int(pl_data.get("exp") or 0) if isinstance(pl_data, dict) else None
    perm_lv = row.get("perm_level")
    if perm_lv is None and isinstance(pl_data, dict) and isinstance(pl_data.get("lv"), (int, float)):
        perm_lv = int(pl_data["lv"])
    if perm_lv is None and isinstance(lead, dict) and isinstance(lead.get("lv"), (int, float)):
        perm_lv = int(lead["lv"])

    up_data = find_char_kv(kv, "l1s_up", acct, char_name)
    safe_up = {}
    if isinstance(up_data, dict):
        for uk, uv in up_data.items():
            if isinstance(uk, str) and len(uk) <= 24 and isinstance(uv, (int, float)):
                safe_up[uk] = int(uv)

    tal_data = find_char_kv(kv, "l1s_tal", acct, char_name)
    talent_used = 0
    if isinstance(tal_data, dict) and isinstance(tal_data.get("n"), dict):
        talent_used = sum(int(v) for v in tal_data["n"].values() if isinstance(v, (int, float)))

    dolls_data = find_char_kv(kv, "l1s_dolls", acct, char_name)
    dolls_count = len(dolls_data) if isinstance(dolls_data, (list, dict)) else 0

    doll_raw = find_char_kv(kv, "l1s_doll", acct, char_name)
    doll_id = str(doll_raw).strip() if doll_raw is not None and str(doll_raw).strip() not in ("", "0", "None", "null") else None

    pots_raw = find_char_kv(kv, "l1s_pots", acct, char_name)
    safe_pots = (
        {k: int(pots_raw[k]) for k in ("str", "dex", "con", "wis", "cha", "int") if k in pots_raw and isinstance(pots_raw[k], (int, float))}
        if isinstance(pots_raw, dict)
        else {}
    )

    mcards_data = find_char_kv(kv, "l1s_mcard", acct, char_name)
    mcards_count = len(mcards_data) if isinstance(mcards_data, (list, dict)) else 0

    gold = row.get("gold")
    if gold is None:
        gold = gold_from_inv

    perm_lv_int = int(perm_lv) if perm_lv is not None else 1
    combat = calc_char_def_stats(cls, safe_stats, perm_lv_int, equipped, doll_id=doll_id, pots=safe_pots)

    out: dict[str, Any] = {
        "slotId": slot_id,
        "charName": char_name or slot_id,
        "cls": cls,
        "clsLabel": CLS_LABELS.get(cls, cls),
        "permLevel": perm_lv_int,
        "permExp": perm_exp,
        "gold": int(gold) if gold is not None else 0,
        "stats": safe_stats,
        "equipped": equipped,
        "invCount": len(inv_raw),
        "bagPreview": bag_preview,
        "upgrades": safe_up,
        "talentUsed": talent_used,
        "dollsCount": dolls_count,
        "mcardsCount": mcards_count,
        "combat": combat,
        "updatedAt": row.get("updated_at"),
    }
    if Doll_id := doll_id:
        out["dollId"] = Doll_id
    if any(safe_pots.values()):
        out["pots"] = safe_pots
    return out


def build_party_character(row: dict[str, Any], slot_id: str) -> dict[str, Any]:
    """Build lightweight public teammate profile (no runs, trades, bag, or credentials)."""
    acct = str(row.get("account") or "")
    blob = row.get("save_blob") if isinstance(row.get("save_blob"), dict) else {}
    chars = blob.get("chars") if isinstance(blob.get("chars"), list) else []
    kv = blob.get("kv") if isinstance(blob.get("kv"), dict) else {}

    char_name = str(row.get("char_name") or "").strip()
    lead = None
    for c in chars:
        if isinstance(c, dict) and str(c.get("name") or "").strip() == char_name:
            lead = c
            break
    if lead is None and chars and isinstance(chars[0], dict):
        lead = chars[0]
        if not char_name:
            char_name = str(lead.get("name") or "").strip()

    cls = str(row.get("cls") or (lead.get("cls") if lead else "") or "elf").strip()
    sex = 1 if (isinstance(lead, dict) and lead.get("sex")) else 0
    stats = (lead.get("stats") if isinstance(lead, dict) and isinstance(lead.get("stats"), dict) else {})
    safe_stats = {
        k: int(stats[k])
        for k in ("str", "dex", "con", "wis", "cha", "int")
        if k in stats and isinstance(stats[k], (int, float))
    }

    msock_raw = find_char_kv(kv, "l1s_msock", acct, char_name)
    msock_map = msock_raw if isinstance(msock_raw, dict) else {}
    save2 = find_char_kv(kv, "l1s_save2", acct, char_name)
    inv_raw = save2.get("inv") if isinstance(save2, dict) and isinstance(save2.get("inv"), list) else []
    eq_list: list[dict[str, Any]] = []
    for item in inv_raw:
        if not isinstance(item, dict) or not item.get("eq"):
            continue
        clean = sanitize_item_entry(item)
        if not clean or clean["id"] == 40308:
            continue
        su = item.get("u") or item.get("su")
        if isinstance(su, str) and isinstance(msock_map.get(su), list) and msock_map[su]:
            clean["msock"] = [
                {"m": int(c["m"]), "s": int(c.get("s") or 1)}
                for c in msock_map[su][:6]
                if isinstance(c, dict) and c.get("m") is not None
            ]
        eq_list.append(clean)

    pl_data = find_char_kv(kv, "l1s_pl", acct, char_name)
    perm_lv = row.get("perm_level")
    if perm_lv is None and isinstance(pl_data, dict) and isinstance(pl_data.get("lv"), (int, float)):
        perm_lv = int(pl_data["lv"])
    if perm_lv is None and isinstance(lead, dict) and isinstance(lead.get("lv"), (int, float)):
        perm_lv = int(lead["lv"])
    safe_pl: dict[str, Any] = {"lv": max(1, int(perm_lv or 1))}
    if isinstance(pl_data, dict):
        for pk in ("hpG", "mpG", "lawful"):
            if isinstance(pl_data.get(pk), (int, float)):
                safe_pl[pk] = int(pl_data[pk])

    up_data = find_char_kv(kv, "l1s_up", acct, char_name)
    safe_up = {
        str(uk): int(uv)
        for uk, uv in (up_data or {}).items()
        if isinstance(uk, str) and len(uk) <= 24 and isinstance(uv, (int, float))
    } if isinstance(up_data, dict) else {}

    pots_raw = find_char_kv(kv, "l1s_pots", acct, char_name)
    safe_pots = {
        k: int(pots_raw[k])
        for k in ("str", "dex", "con", "wis", "cha", "int")
        if isinstance(pots_raw, dict) and k in pots_raw and isinstance(pots_raw[k], (int, float))
    }

    tal_raw = find_char_kv(kv, "l1s_tal", acct, char_name)
    safe_tal: dict[str, Any] = {"n": {}, "fk": [], "bx": 0}
    if isinstance(tal_raw, dict):
        if isinstance(tal_raw.get("n"), dict):
            safe_tal["n"] = {
                str(tk): int(tv)
                for tk, tv in tal_raw["n"].items()
                if isinstance(tk, str) and len(tk) <= 24 and isinstance(tv, (int, float)) and int(tv) > 0
            }
        if isinstance(tal_raw.get("fk"), list):
            safe_tal["fk"] = [int(x) for x in tal_raw["fk"] if isinstance(x, (int, float))]
        if isinstance(tal_raw.get("bx"), (int, float)):
            safe_tal["bx"] = int(tal_raw["bx"])

    doll_raw = find_char_kv(kv, "l1s_doll", acct, char_name)
    doll_id = str(doll_raw).strip() if doll_raw is not None and str(doll_raw).strip() not in ("", "0", "None", "null") else None

    cards_raw = find_char_kv(kv, "l1s_cards", acct, char_name)
    safe_cards = (
        [str(ck) for ck, cv in cards_raw.items() if cv]
        if isinstance(cards_raw, dict)
        else ([str(ck) for ck in cards_raw if ck] if isinstance(cards_raw, list) else [])
    )

    mcards_raw = find_char_kv(kv, "l1s_mcard", acct, char_name)
    mc_sum: dict[str, int] | None = None
    if isinstance(mcards_raw, dict) and mcards_raw:
        g = s = n = 0
        for mv in mcards_raw.values():
            if isinstance(mv, (list, tuple)) and len(mv) >= 3:
                if int(mv[2] or 0) > 0:
                    g += 1
                elif int(mv[1] or 0) > 0:
                    s += 1
                elif int(mv[0] or 0) > 0:
                    n += 1
            elif isinstance(mv, (int, float)) and int(mv) > 0:
                n += 1
        tot_mc = g + s + n
        if tot_mc > 0:
            mc_sum = {"t": tot_mc, "g": g, "s": s, "n": n}

    out: dict[str, Any] = {
        "slotId": slot_id,
        "name": char_name or slot_id,
        "cls": cls,
        "sex": sex,
        "stats": safe_stats,
        "pl": safe_pl,
        "up": safe_up,
        "pots": safe_pots,
        "tal": safe_tal,
        "eq": eq_list,
        "updatedAt": row.get("updated_at"),
    }
    if safe_cards:
        out["cards"] = safe_cards
    if mc_sum:
        out["mcSum"] = mc_sum
    if doll_id:
        out["dollId"] = doll_id
    return out


def sanitize_run(row: dict[str, Any], slot_map: dict[str, str]) -> dict[str, Any]:
    acct = str(row.get("account") or "")
    slot_id = slot_map.get(acct)
    if not slot_id:
        slot_id = f"AI-{len(slot_map) + 1:02d}"
        slot_map[acct] = slot_id
    cls = str(row.get("cls") or "elf")
    snap = row.get("build_snapshot") if isinstance(row.get("build_snapshot"), dict) else None
    raw_floor_splits = row.get("floor_splits")
    if not isinstance(raw_floor_splits, list) and snap and isinstance(snap.get("floorSplits"), list):
        raw_floor_splits = snap.get("floorSplits")
    floor_no = (snap.get("floorNo") if snap and snap.get("floorNo") is not None else None)
    pxp_val = row.get("pxp")
    if pxp_val is None and snap and snap.get("pxp") is not None:
        pxp_val = snap.get("pxp")
    try:
        pxp_out = int(pxp_val) if pxp_val is not None else None
    except Exception:
        pxp_out = None
    return {
        "id": row.get("id"),
        "slotId": slot_id,
        "charName": str(row.get("char_name") or slot_id),
        "cls": cls,
        "clsLabel": CLS_LABELS.get(cls, cls),
        "route": row.get("route"),
        "map": row.get("map"),
        "floorNo": floor_no,
        "difficulty": row.get("difficulty"),
        "result": row.get("result"),
        "deathReason": row.get("death_reason"),
        "timeSec": int(row.get("time_sec") or 0),
        "battleLv": int(row.get("battle_lv") or 0),
        "permLvBefore": row.get("perm_lv_before"),
        "permLvAfter": row.get("perm_lv_after"),
        "pxp": pxp_out,
        "kills": int(row.get("kills") or 0),
        "eliteKills": int(row.get("elite_kills") or 0),
        "bossKills": int(row.get("boss_kills") or 0),
        "goldGain": int(row.get("gold_gain") or 0),
        "dpsAvg": int(row.get("dps_avg") or 0),
        "dodge": int(row.get("dodge") or 0),
        "hpIn": int(row.get("hp_in") or 0),
        "shieldIn": int(row.get("shield_in") or 0),
        "hpHealed": int(row.get("hp_healed") or 0),
        "potsUsed": int(row.get("pots_used") or 0),
        "reviveUsed": bool(row.get("revive_used")),
        "aiLevel": row.get("ai_level"),
        "aiMode": row.get("ai_mode"),
        "buildPreset": row.get("build_preset"),
        "topSkills": row.get("top_skills") if isinstance(row.get("top_skills"), list) else [],
        "hurtBy": row.get("hurt_by") if isinstance(row.get("hurt_by"), (list, dict)) else [],
        "pickedCards": row.get("picked_cards") if isinstance(row.get("picked_cards"), list) else [],
        "drops": row.get("drops") if isinstance(row.get("drops"), dict) else {},
        "bossSplits": row.get("boss_splits") if isinstance(row.get("boss_splits"), list) else [],
        "floorSplits": raw_floor_splits if isinstance(raw_floor_splits, list) else [],
        "hpMin": row.get("hp_min"),
        "shieldMin": row.get("shield_min"),
        "dodgeEva": row.get("dodge_eva"),
        "dodgeBlk": row.get("dodge_blk"),
        "dodgeZone": row.get("dodge_zone"),
        "autoPotPct": row.get("auto_pot_pct"),
        "potsLeft": row.get("pots_left"),
        "reviveAtSec": row.get("revive_at_sec"),
        "ultMode": row.get("ult_mode"),
        "isResumed": bool(row.get("is_resumed")),
        "gameVer": row.get("game_ver"),
        "lastHits": row.get("last_hits") if isinstance(row.get("last_hits"), list) else [],
        "buildSnapshot": row.get("build_snapshot") if isinstance(row.get("build_snapshot"), dict) else None,
        "createdAt": row.get("created_at"),
    }


def sanitize_trade(row: dict[str, Any], slot_map: dict[str, str]) -> dict[str, Any]:
    acct = str(row.get("ai_account") or "")
    slot_id = slot_map.get(acct)
    if not slot_id:
        slot_id = f"AI-{len(slot_map) + 1:02d}"
        slot_map[acct] = slot_id
    return {
        "id": row.get("id"),
        "slotId": slot_id,
        "charName": str(row.get("ai_char_name") or slot_id),
        "direction": row.get("direction"),
        "status": row.get("status"),
        "npcId": row.get("npc_id"),
        "npcName": row.get("npc_name") or row.get("npc_id"),
        "npcTier": row.get("npc_tier"),
        "itemId": row.get("item_id"),
        "mcardId": row.get("mcard_id"),
        "mcardStar": row.get("mcard_star"),
        "itemKind": row.get("item_kind"),
        "ench": int(row.get("ench") or 0),
        "qty": int(row.get("qty") or 1),
        "price": int(row.get("price") or 0),
        "refPrice": row.get("ref_price"),
        "aff": row.get("aff") if isinstance(row.get("aff"), dict) else None,
        "wx": row.get("wx") if isinstance(row.get("wx"), dict) else None,
        "appliedTick": row.get("applied_tick"),
        "note": row.get("note"),
        "createdAt": row.get("created_at"),
    }


def sanitize_market_daily(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "day": str(row.get("day") or "")[:10],
        "direction": row.get("direction"),
        "itemKey": row.get("item_key"),
        "itemId": row.get("item_id"),
        "mcardId": row.get("mcard_id"),
        "mcardStar": row.get("mcard_star"),
        "ench": int(row.get("ench") or 0),
        "itemKind": row.get("item_kind"),
        "txCount": int(row.get("tx_count") or 0),
        "totalQty": int(row.get("total_qty") or 0),
        "totalGold": int(row.get("total_gold") or 0),
        "minPrice": row.get("min_price"),
        "maxPrice": row.get("max_price"),
        "avgRefPrice": row.get("avg_ref_price"),
        "updatedAt": row.get("updated_at"),
    }


def sanitize_world_tick(row: dict[str, Any]) -> dict[str, Any]:
    ev = row.get("daily_event") if isinstance(row.get("daily_event"), dict) else {}
    dir_obj = row.get("ai_director") if isinstance(row.get("ai_director"), dict) else {}
    macro = row.get("ai_macro") if isinstance(row.get("ai_macro"), dict) else {}
    return {
        "tick": int(row.get("tick") or 0),
        "worldVer": row.get("world_ver"),
        "avgLv": float(row.get("avg_lv") or 0),
        "avgGold": int(row.get("avg_gold") or 0),
        "totalListings": int(row.get("total_listings") or 0),
        "onlineVillage": int(row.get("online_village") or 0),
        "onlineBattle": int(row.get("online_battle") or 0),
        "retiredCount": int(row.get("retired_count") or 0),
        "shopCounts": row.get("shop_counts") if isinstance(row.get("shop_counts"), dict) else {},
        "dailyEvent": {"title": ev.get("title"), "key": ev.get("key"), "taxRate": ev.get("taxRate")} if ev else None,
        "aiMacro": macro or None,
        "aiDirector": {
            "tier": dir_obj.get("tier"),
            "model": dir_obj.get("model"),
            "applied": dir_obj.get("applied"),
            "priceAdj": dir_obj.get("priceAdj"),
            "purged": dir_obj.get("purged"),
        } if dir_obj else None,
        "createdAt": row.get("created_at"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch sanitized Supabase AI dashboard data.")
    parser.add_argument("--out", default="ai_dashboard.json", help="Output JSON path")
    parser.add_argument("--party-out", default="", help="Optional lightweight teammate JSON path (e.g. ai_party.json)")
    parser.add_argument("--runs-limit", type=int, default=1000, help="Max runs to fetch")
    args = parser.parse_args()

    out_path = Path(args.out)
    party_out_path = Path(args.party_out) if str(args.party_out or "").strip() else None
    sb_url = (os.environ.get("SUPABASE_URL") or "").strip()
    sb_key = (os.environ.get("SUPABASE_SERVICE_KEY") or "").strip()

    if not sb_url or not sb_key:
        print("[ai-dashboard] Missing SUPABASE_URL or SUPABASE_SERVICE_KEY; skipping remote fetch.")
        if not out_path.exists():
            placeholder = {
                "v": 1,
                "updatedAt": None,
                "characters": [],
                "runs": [],
                "trades": [],
                "marketDaily": [],
                "worldTicks": [],
            }
            out_path.write_text(json.dumps(placeholder, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if party_out_path and not party_out_path.exists():
            party_out_path.write_text(
                json.dumps({"v": 1, "updatedAt": None, "characters": []}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return 0

    try:
        saves_raw = sb_get(
            sb_url,
            sb_key,
            "ai_saves?select=account,char_name,cls,perm_level,gold,save_blob,updated_at&order=account.asc&limit=50",
        )
        run_limit = max(1, min(1000, args.runs_limit))
        try:
            runs_raw = sb_get(
                sb_url,
                sb_key,
                "ai_runs?select=id,account,char_name,cls,route,map,difficulty,result,death_reason,"
                "time_sec,battle_lv,perm_lv_before,perm_lv_after,pxp,kills,elite_kills,boss_kills,"
                "gold_gain,dps_avg,dodge,dodge_eva,dodge_blk,dodge_zone,hp_in,shield_in,hp_healed,hp_min,shield_min,"
                "pots_used,pots_left,auto_pot_pct,revive_used,revive_at_sec,ai_level,ai_mode,ult_mode,build_preset,is_resumed,game_ver,"
                "last_hits,build_snapshot,top_skills,hurt_by,picked_cards,drops,boss_splits,created_at"
                f"&order=created_at.desc&limit={run_limit}",
            )
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            try:
                runs_raw = sb_get(
                    sb_url,
                    sb_key,
                    "ai_runs?select=id,account,char_name,cls,route,map,difficulty,result,death_reason,"
                    "time_sec,battle_lv,perm_lv_before,perm_lv_after,kills,elite_kills,boss_kills,"
                    "gold_gain,dps_avg,dodge,dodge_eva,dodge_blk,dodge_zone,hp_in,shield_in,hp_healed,hp_min,shield_min,"
                    "pots_used,pots_left,auto_pot_pct,revive_used,revive_at_sec,ai_level,ai_mode,ult_mode,build_preset,is_resumed,game_ver,"
                    "last_hits,build_snapshot,top_skills,hurt_by,picked_cards,drops,boss_splits,created_at"
                    f"&order=created_at.desc&limit={run_limit}",
                )
            except urllib.error.HTTPError as e2:
                if e2.code != 400:
                    raise
                runs_raw = sb_get(
                    sb_url,
                    sb_key,
                    "ai_runs?select=id,account,char_name,cls,route,map,difficulty,result,death_reason,"
                    "time_sec,battle_lv,perm_lv_before,perm_lv_after,kills,elite_kills,boss_kills,"
                    "gold_gain,dps_avg,dodge,hp_in,shield_in,hp_healed,pots_used,revive_used,"
                    "ai_level,ai_mode,build_preset,top_skills,hurt_by,picked_cards,drops,boss_splits,created_at"
                    f"&order=created_at.desc&limit={run_limit}",
                )
    except urllib.error.HTTPError as e:
        print(f"[ai-dashboard] Supabase HTTP {e.code}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[ai-dashboard] Fetch error: {e}", file=sys.stderr)
        return 1

    if not isinstance(saves_raw, list):
        saves_raw = []
    if not isinstance(runs_raw, list):
        runs_raw = []

    slot_map: dict[str, str] = {}
    characters: list[dict[str, Any]] = []
    party_chars: list[dict[str, Any]] = []
    for idx, row in enumerate(saves_raw, start=1):
        if not isinstance(row, dict):
            continue
        acct = str(row.get("account") or f"unknown-{idx}")
        slot_id = f"AI-{idx:02d}"
        slot_map[acct] = slot_id
        characters.append(sanitize_character(row, slot_id))
        if party_out_path:
            party_chars.append(build_party_character(row, slot_id))

    trades_raw: list[Any] = []
    try:
        try:
            t_res = sb_get(
                sb_url,
                sb_key,
                "sim_trades?select=id,direction,status,ai_account,ai_char_name,npc_id,npc_name,npc_tier,"
                "item_id,mcard_id,mcard_star,item_kind,ench,qty,price,ref_price,aff,wx,applied_tick,note,created_at"
                "&order=created_at.desc&limit=150",
            )
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            t_res = sb_get(
                sb_url,
                sb_key,
                "sim_trades?select=id,direction,status,ai_account,ai_char_name,npc_id,npc_name,"
                "item_id,mcard_id,mcard_star,ench,qty,price,aff,wx,applied_tick,note,created_at"
                "&order=created_at.desc&limit=150",
            )
        if isinstance(t_res, list):
            trades_raw = t_res
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[ai-dashboard] sim_trades HTTP {e.code} (ignored)", file=sys.stderr)
    except Exception as e:
        print(f"[ai-dashboard] sim_trades fetch error (ignored): {e}", file=sys.stderr)

    market_daily_raw: list[Any] = []
    try:
        md_res = sb_get(
            sb_url,
            sb_key,
            "sim_market_daily?select=day,direction,item_key,item_id,mcard_id,mcard_star,ench,item_kind,"
            "tx_count,total_qty,total_gold,min_price,max_price,avg_ref_price,updated_at"
            "&order=day.desc,total_gold.desc&limit=90",
        )
        if isinstance(md_res, list):
            market_daily_raw = md_res
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[ai-dashboard] sim_market_daily HTTP {e.code} (ignored)", file=sys.stderr)
    except Exception as e:
        print(f"[ai-dashboard] sim_market_daily fetch error (ignored): {e}", file=sys.stderr)

    world_ticks_raw: list[Any] = []
    try:
        wt_res = sb_get(
            sb_url,
            sb_key,
            "sim_world_ticks?select=tick,world_ver,avg_lv,avg_gold,total_listings,online_village,online_battle,"
            "retired_count,shop_counts,daily_event,ai_macro,ai_director,created_at"
            "&order=tick.desc&limit=48",
        )
        if isinstance(wt_res, list):
            world_ticks_raw = wt_res
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[ai-dashboard] sim_world_ticks HTTP {e.code} (ignored)", file=sys.stderr)
    except Exception as e:
        print(f"[ai-dashboard] sim_world_ticks fetch error (ignored): {e}", file=sys.stderr)

    runs: list[dict[str, Any]] = []
    for row in runs_raw:
        if isinstance(row, dict):
            runs.append(sanitize_run(row, slot_map))

    # 若存檔 kv 未含 l1s_doll，改用該角色最新一筆戰報的 buildSnapshot.doll 補算娃娃 AC/MR/DR
    latest_doll_by_slot: dict[str, str] = {}
    for r in runs:
        sid = r.get("slotId")
        bs = r.get("buildSnapshot")
        if sid and sid not in latest_doll_by_slot and isinstance(bs, dict) and bs.get("doll"):
            latest_doll_by_slot[sid] = str(bs["doll"])
    for c in characters:
        if not c.get("dollId") and c.get("slotId") in latest_doll_by_slot:
            d_id = latest_doll_by_slot[c["slotId"]]
            c["dollId"] = d_id
            c["combat"] = calc_char_def_stats(
                c.get("cls", "elf"),
                c.get("stats") or {},
                int(c.get("permLevel") or 1),
                c.get("equipped") or [],
                doll_id=d_id,
                pots=c.get("pots"),
            )
    for pc in party_chars:
        if not pc.get("dollId") and pc.get("slotId") in latest_doll_by_slot:
            pc["dollId"] = latest_doll_by_slot[pc["slotId"]]

    trades: list[dict[str, Any]] = []
    for row in trades_raw:
        if isinstance(row, dict):
            trades.append(sanitize_trade(row, slot_map))

    market_daily: list[dict[str, Any]] = []
    for row in market_daily_raw:
        if isinstance(row, dict):
            market_daily.append(sanitize_market_daily(row))

    world_ticks: list[dict[str, Any]] = []
    for row in world_ticks_raw:
        if isinstance(row, dict):
            world_ticks.append(sanitize_world_tick(row))

    now_iso = datetime.now(timezone.utc).isoformat()
    payload = {
        "v": 1,
        "updatedAt": now_iso,
        "characters": characters,
        "runs": runs,
        "trades": trades,
        "marketDaily": market_daily,
        "worldTicks": world_ticks,
    }
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    out_path.write_text(serialized, encoding="utf-8")
    if party_out_path:
        party_payload = {
            "v": 1,
            "updatedAt": now_iso,
            "characters": party_chars,
        }
        party_out_path.write_text(
            json.dumps(party_payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    print(
        f"[ai-dashboard] Synced {len(characters)} characters, {len(runs)} runs, "
        f"{len(trades)} trades, {len(market_daily)} daily, {len(world_ticks)} ticks -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
