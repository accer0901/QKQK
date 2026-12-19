#!/usr/bin/env python3
"""Apply pending cloud-player <-> 70-NPC trades from Supabase into npc_state before sim ticks."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable


def _sb_headers(service_key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    key = service_key.strip()
    headers = {
        "apikey": key,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "l1s-sim-cloud-trades",
    }
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    if extra:
        headers.update(extra)
    return headers


def _sb_req(base_url: str, service_key: str, path: str, method: str = "GET", body: Any = None) -> tuple[int, Any]:
    base = base_url.strip().rstrip("/")
    if base.endswith("/rest/v1"):
        base = base[: -len("/rest/v1")]
    url = f"{base}/rest/v1/{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=_sb_headers(service_key), method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        return e.code, raw


def apply_cloud_trades(
    state: dict[str, Any],
    db: Any,
    self_bag_add: Callable[..., None],
    tier_gold_cap: dict[str, int],
    wx_short_tag: Callable[[Any], str | None],
    listing_display: Callable[[Any, dict[str, Any]], tuple[str, str]],
) -> dict[str, int]:
    """Fetch pending sim_trades from Supabase, settle them on state['npcs'], and mark processed."""
    sb_url = (os.environ.get("SUPABASE_URL") or "").strip()
    sb_key = (os.environ.get("SUPABASE_SERVICE_KEY") or "").strip()
    stats = {"fetched": 0, "applied": 0, "skipped": 0}
    if not sb_url or not sb_key:
        return stats

    status, rows = _sb_req(
        sb_url,
        sb_key,
        "sim_trades?status=eq.pending&order=created_at.asc&limit=500",
        method="GET",
    )
    if status == 404:
        print("[雲端市集] sim_trades 資料表尚未建立，略過同步。")
        return stats
    if status >= 400 or not isinstance(rows, list):
        print(f"[雲端市集] 讀取失敗 HTTP {status}: {str(rows)[:200]}")
        return stats

    def _prune_old_settled() -> None:
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        q_cut = urllib.parse.quote(cutoff_iso, safe="")
        del_status, _ = _sb_req(
            sb_url,
            sb_key,
            f"sim_trades?status=neq.pending&created_at=lt.{q_cut}",
            method="DELETE",
        )
        if del_status in (200, 204):
            print("[雲端市集] 已自動清理超過 7 天的已結算舊紀錄")

    if not rows:
        _prune_old_settled()
        return stats

    stats["fetched"] = len(rows)
    npcs = state.get("npcs") or []
    npc_map = {str(n["id"]): n for n in npcs if isinstance(n, dict) and n.get("id")}
    tick_now = int(state.get("tick", 0))
    ev = state.get("dailyEvent") or {}
    tax_rate = float(ev.get("taxRate", 0.10))
    ticker = state.setdefault("ticker", [])
    trade_log = state.setdefault("tradeLog", [])

    for tr in rows:
        tid = tr.get("id")
        direction = tr.get("direction")
        npc_id = str(tr.get("npc_id") or "")
        buyer_or_seller = str(tr.get("ai_char_name") or "雲端冒險者")[:32]
        npc = npc_map.get(npc_id)

        patch_status = "skipped"
        patch_note = None

        if direction == "buy_from_npc":
            listing_id = str(tr.get("listing_id") or "")
            shop = npc.get("shop") if npc else None
            found_idx = -1
            if isinstance(shop, list) and listing_id:
                for idx, lst in enumerate(shop):
                    if isinstance(lst, dict) and str(lst.get("id") or "") == listing_id:
                        found_idx = idx
                        break
            if npc is not None and found_idx >= 0:
                lst = shop.pop(found_idx)
                cost = max(1, int(tr.get("price") or lst.get("price") or 1))
                net_get = int(cost * (1.0 - tax_rate))
                tax_paid = max(0, cost - net_get)
                cap = int(tier_gold_cap.get(npc.get("tier", "regular"), 50_000_000))
                npc["gold"] = min(cap, int(npc.get("gold", 0)) + net_get)

                disp, _ = listing_display(db, lst)
                if "mcard" in lst:
                    mid = int(lst["mcard"])
                    star = int(lst.get("star", 1))
                    trade_log.append({
                        "t": tick_now,
                        "bId": "cloud_ai",
                        "b": buyer_or_seller,
                        "bt": "cloud",
                        "sId": npc["id"],
                        "s": npc["name"],
                        "st": npc["tier"],
                        "id": mid,
                        "mcard": mid,
                        "star": star,
                        "nm": disp,
                        "e": 0,
                        "n": int(lst.get("n", 1)),
                        "aff": None,
                        "p": cost,
                        "tax": tax_paid,
                        "r": 1.0,
                    })
                else:
                    iid = int(lst.get("item", 0))
                    ench = int(lst.get("ench", 0))
                    qty = max(1, int(lst.get("n", 1)))
                    aff_obj = lst.get("aff")
                    wx_tag = wx_short_tag(lst.get("wx"))
                    nm_t = db.items.get(iid, {}).get("name", f"#{iid}")
                    trade_log.append({
                        "t": tick_now,
                        "bId": "cloud_ai",
                        "b": buyer_or_seller,
                        "bt": "cloud",
                        "sId": npc["id"],
                        "s": npc["name"],
                        "st": npc["tier"],
                        "id": iid,
                        "nm": nm_t,
                        "e": ench,
                        "n": qty,
                        "aff": aff_obj.get("name") if isinstance(aff_obj, dict) else None,
                        "wx": wx_tag,
                        "p": cost,
                        "tax": tax_paid,
                        "r": 1.0,
                    })
                npc.setdefault("actLog", []).append({
                    "t": tick_now,
                    "msg": f"🤝【雲端售出】「{buyer_or_seller}」買走【{disp}】(+{net_get:,}金)",
                })
                if cost >= 50_000:
                    ticker.append(f"☁️【雲端市集】「{buyer_or_seller}」向「{npc['name']}」買下【{disp}】({cost:,}金)！")
                patch_status = "applied"
            else:
                patch_note = "npc_or_listing_not_found"

        elif direction == "sell_to_npc":
            iid = tr.get("item_id")
            if npc is not None and iid is not None and int(iid) > 0:
                iid_i = int(iid)
                ench = max(0, int(tr.get("ench") or 0))
                qty = max(1, int(tr.get("qty") or 1))
                offer = max(1, int(tr.get("price") or 1))
                paid = min(int(npc.get("gold", 0)), offer)
                npc["gold"] = max(0, int(npc.get("gold", 0)) - paid)
                aff = tr.get("aff") if isinstance(tr.get("aff"), dict) else None
                wx = tr.get("wx") if isinstance(tr.get("wx"), dict) else None
                self_bag_add(npc, iid_i, ench, qty, aff, wx)
                nm_t = db.items.get(iid_i, {}).get("name", f"#{iid_i}")
                disp = f"+{ench} {nm_t}" if ench > 0 else nm_t
                if qty > 1:
                    disp += f" ×{qty}"
                wx_tag = wx_short_tag(wx)
                trade_log.append({
                    "t": tick_now,
                    "bId": npc["id"],
                    "b": npc["name"],
                    "bt": npc["tier"],
                    "sId": "cloud_ai",
                    "s": buyer_or_seller,
                    "st": "cloud",
                    "id": iid_i,
                    "nm": nm_t,
                    "e": ench,
                    "n": qty,
                    "aff": aff.get("name") if isinstance(aff, dict) else None,
                    "wx": wx_tag,
                    "p": paid,
                    "tax": 0,
                    "r": 1.0,
                })
                npc.setdefault("actLog", []).append({
                    "t": tick_now,
                    "msg": f"🛍️【雲端收購】向「{buyer_or_seller}」收下【{disp}】(-{paid:,}金)",
                })
                if paid >= 80_000:
                    ticker.append(f"☁️【雲端收購】「{npc['name']}」向「{buyer_or_seller}」收下【{disp}】({paid:,}金)！")
                patch_status = "applied"
            else:
                patch_note = "npc_or_item_invalid"

        if patch_status == "applied":
            stats["applied"] += 1
        else:
            stats["skipped"] += 1

        if tid is not None:
            patch_body: dict[str, Any] = {"status": patch_status, "applied_tick": tick_now}
            if patch_note:
                patch_body["note"] = patch_note
            _sb_req(sb_url, sb_key, f"sim_trades?id=eq.{int(tid)}", method="PATCH", body=patch_body)

    if len(ticker) > 40:
        state["ticker"] = ticker[-40:]
    _prune_old_settled()
    print(f"[雲端市集] 待結算={stats['fetched']} | 成功套用={stats['applied']} | 略過={stats['skipped']}")
    return stats
