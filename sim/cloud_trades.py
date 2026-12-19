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


def _sb_req(
    base_url: str,
    service_key: str,
    path: str,
    method: str = "GET",
    body: Any = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    base = base_url.strip().rstrip("/")
    if base.endswith("/rest/v1"):
        base = base[: -len("/rest/v1")]
    url = f"{base}/rest/v1/{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=_sb_headers(service_key, extra_headers), method=method)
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

    rows: list[dict[str, Any]] = []
    last_pend_id = 0
    for _ in range(40):
        q_pend = "sim_trades?status=eq.pending&order=id.asc&limit=500"
        if last_pend_id > 0:
            q_pend += f"&id=gt.{last_pend_id}"
        status, page = _sb_req(sb_url, sb_key, q_pend, method="GET")
        if status == 404:
            print("[雲端市集] sim_trades 資料表尚未建立，略過同步。")
            return stats
        if status >= 400 or not isinstance(page, list):
            if not rows:
                print(f"[雲端市集] 讀取失敗 HTTP {status}: {str(page)[:200]}")
                return stats
            break
        if not page:
            break
        rows.extend(page)
        page_ids = [int(r["id"]) for r in page if isinstance(r, dict) and r.get("id") is not None]
        if len(page) < 500 or not page_ids or max(page_ids) <= last_pend_id:
            break
        last_pend_id = max(page_ids)

    def _prune_old_settled() -> None:
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        q_cut = urllib.parse.quote(cutoff_iso, safe="")
        # 1. 先清除超過 7 天的未成立/略過紀錄
        _sb_req(
            sb_url,
            sb_key,
            f"sim_trades?status=eq.skipped&created_at=lt.{q_cut}",
            method="DELETE",
        )
        # 2. 將超過 7 天的已成交紀錄分批彙總進 sim_market_daily 再刪除明細
        last_old_id = 0
        pruned_total = 0
        for _ in range(20):
            q_old = f"sim_trades?status=eq.applied&created_at=lt.{q_cut}&order=id.asc&limit=500"
            if last_old_id > 0:
                q_old += f"&id=gt.{last_old_id}"
            old_st, old_rows = _sb_req(sb_url, sb_key, q_old, method="GET")
            if old_st >= 400 or not isinstance(old_rows, list) or not old_rows:
                break

            buckets: dict[tuple[str, str, str, int], dict[str, Any]] = {}
            days: set[str] = set()
            settled_ids: list[int] = []
            for r in old_rows:
                rid = r.get("id")
                if rid is None:
                    continue
                settled_ids.append(int(rid))
                day_str = str(r.get("created_at") or cutoff_iso)[:10]
                days.add(day_str)
                direction = str(r.get("direction") or "buy_from_npc")
                mc_id = r.get("mcard_id")
                mc_star = r.get("mcard_star")
                iid = r.get("item_id")
                ench = int(r.get("ench") or 0)
                item_key = f"mcard:{mc_id}:{int(mc_star or 1)}" if mc_id else f"item:{int(iid or 0)}"
                bkey = (day_str, direction, item_key, ench)
                qty = max(1, int(r.get("qty") or 1))
                price = max(0, int(r.get("price") or 0))
                ref_p = r.get("ref_price")
                ref_val = int(ref_p) if isinstance(ref_p, (int, float)) and ref_p > 0 else 0

                b = buckets.get(bkey)
                if b is None:
                    b = {
                        "day": day_str,
                        "direction": direction,
                        "item_key": item_key,
                        "item_id": int(iid) if iid is not None else None,
                        "mcard_id": str(mc_id) if mc_id else None,
                        "mcard_star": int(mc_star) if mc_star is not None else None,
                        "ench": ench,
                        "item_kind": r.get("item_kind"),
                        "tx_count": 0,
                        "total_qty": 0,
                        "total_gold": 0,
                        "min_price": price if price > 0 else None,
                        "max_price": price if price > 0 else None,
                        "_ref_sum": 0,
                        "_ref_cnt": 0,
                    }
                    buckets[bkey] = b
                b["tx_count"] += 1
                b["total_qty"] += qty
                b["total_gold"] += price
                if price > 0:
                    b["min_price"] = price if b["min_price"] is None else min(b["min_price"], price)
                    b["max_price"] = price if b["max_price"] is None else max(b["max_price"], price)
                if ref_val > 0:
                    b["_ref_sum"] += ref_val
                    b["_ref_cnt"] += 1

            if not settled_ids or not buckets:
                break

            days_q = ",".join(sorted(days))
            ex_st, ex_rows = _sb_req(
                sb_url,
                sb_key,
                f"sim_market_daily?day=in.({days_q})&limit=1000",
                method="GET",
            )
            if ex_st == 404:
                print("[雲端市集] sim_market_daily 資料表尚未建立，保留已成交舊紀錄待建立後彙總。")
                return
            if ex_st >= 400:
                break

            existing_map: dict[tuple[str, str, str, int], dict[str, Any]] = {}
            if isinstance(ex_rows, list):
                for er in ex_rows:
                    ek = (
                        str(er.get("day") or "")[:10],
                        str(er.get("direction") or ""),
                        str(er.get("item_key") or ""),
                        int(er.get("ench") or 0),
                    )
                    existing_map[ek] = er

            now_iso = datetime.now(timezone.utc).isoformat()
            upsert_rows: list[dict[str, Any]] = []
            for bkey, b in buckets.items():
                ex = existing_map.get(bkey)
                tx_n = b["tx_count"]
                qty_n = b["total_qty"]
                gold_n = b["total_gold"]
                min_p = b["min_price"]
                max_p = b["max_price"]
                ref_sum = b["_ref_sum"]
                ref_cnt = b["_ref_cnt"]
                if ex:
                    ex_tx = int(ex.get("tx_count") or 0)
                    tx_n += ex_tx
                    qty_n += int(ex.get("total_qty") or 0)
                    gold_n += int(ex.get("total_gold") or 0)
                    ex_min = ex.get("min_price")
                    ex_max = ex.get("max_price")
                    if ex_min is not None:
                        min_p = int(ex_min) if min_p is None else min(min_p, int(ex_min))
                    if ex_max is not None:
                        max_p = int(ex_max) if max_p is None else max(max_p, int(ex_max))
                    ex_ref = ex.get("avg_ref_price")
                    if ex_ref is not None and ex_tx > 0:
                        ref_sum += int(ex_ref) * ex_tx
                        ref_cnt += ex_tx
                avg_ref = round(ref_sum / ref_cnt) if ref_cnt > 0 else None
                upsert_rows.append({
                    "day": b["day"],
                    "direction": b["direction"],
                    "item_key": b["item_key"],
                    "item_id": b["item_id"],
                    "mcard_id": b["mcard_id"],
                    "mcard_star": b["mcard_star"],
                    "ench": b["ench"],
                    "item_kind": b["item_kind"],
                    "tx_count": tx_n,
                    "total_qty": qty_n,
                    "total_gold": gold_n,
                    "min_price": min_p,
                    "max_price": max_p,
                    "avg_ref_price": avg_ref,
                    "updated_at": now_iso,
                })

            up_st, up_res = _sb_req(
                sb_url,
                sb_key,
                "sim_market_daily?on_conflict=day,direction,item_key,ench",
                method="POST",
                body=upsert_rows,
                extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )
            if up_st >= 400:
                print(f"[雲端市集] sim_market_daily 彙總寫入失敗 HTTP {up_st}: {str(up_res)[:160]}")
                return

            for chunk_start in range(0, len(settled_ids), 200):
                chunk = settled_ids[chunk_start:chunk_start + 200]
                ids_q = ",".join(str(i) for i in chunk)
                del_status, _ = _sb_req(
                    sb_url,
                    sb_key,
                    f"sim_trades?id=in.({ids_q})",
                    method="DELETE",
                )
                if del_status in (200, 204):
                    pruned_total += len(chunk)

            max_batch_id = max(settled_ids)
            if len(old_rows) < 500 or max_batch_id <= last_old_id:
                break
            last_old_id = max_batch_id

        if pruned_total > 0:
            print(f"[雲端市集] 已彙總 {pruned_total} 筆超過 7 天成交紀錄至 sim_market_daily 並清理明細")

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


def record_world_tick(state: dict[str, Any], db: Any, world: dict[str, Any]) -> bool:
    """Push one compact 70-NPC world snapshot row into Supabase sim_world_ticks."""
    sb_url = (os.environ.get("SUPABASE_URL") or "").strip()
    sb_key = (os.environ.get("SUPABASE_SERVICE_KEY") or "").strip()
    if not sb_url or not sb_key:
        return False
    npcs = state.get("npcs") or []
    shop_cnt = {"weapon": 0, "armor": 0, "mcard": 0, "scroll": 0, "etc": 0}
    for npc in npcs:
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

    st = world.get("stats") or {}
    avg_gold = sum(int(n.get("gold", 0)) for n in npcs) // max(1, len(npcs))
    row = {
        "tick": int(world.get("tick") or state.get("tick") or 0),
        "world_ver": world.get("version"),
        "avg_lv": st.get("avgLv"),
        "avg_gold": avg_gold,
        "total_listings": int(st.get("totalListings") or 0),
        "online_village": int(st.get("onlineVillage") or 0),
        "online_battle": int(st.get("onlineBattle") or 0),
        "retired_count": int(st.get("retiredCount") or 0),
        "shop_counts": shop_cnt,
        "daily_event": world.get("dailyEvent"),
        "ai_macro": world.get("aiMacro"),
        "ai_director": world.get("aiDirector"),
        "market_sample": {
            "market": state.get("market") or {},
            "scales": state.get("marketBaseScale") or {},
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    status, resp = _sb_req(
        sb_url,
        sb_key,
        "sim_world_ticks?on_conflict=tick",
        method="POST",
        body=row,
        extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
    )
    if status == 404:
        print("[世界快照] sim_world_ticks 資料表尚未建立，略過記錄。")
        return False
    if status >= 400:
        print(f"[世界快照] 寫入失敗 HTTP {status}: {str(resp)[:160]}")
        return False
    print(f"[世界快照] 已寫入 tick={row['tick']} 至 Supabase sim_world_ticks")
    return True
