"""卡片目錄：決定要追蹤哪些卡，並把同一張卡的日版、繁中版、美版對應起來。
結果存在 scraper/data/catalog.json，之後每次只補新卡。
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime

import config
from net import Client, HttpError
from sources import snkrdunk, tcgdex

log = logging.getLogger("catalog")


def empty() -> dict:
    return {"sets": {}, "en_sets": {}, "cards": {}}


def _days_between(a: str, b: str) -> int:
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def _num(local_id: str) -> int | None:
    try:
        return int(local_id)
    except (TypeError, ValueError):
        return None


def _norm(name: str) -> str:
    return re.sub(r"[\s'’\-\.]", "", (name or "").lower())


def printed_number(local_id: str, official: int) -> str:
    return f"{int(local_id):03d}/{official:03d}"


# ---------- 美版系列索引 ----------

def refresh_en_sets(c: Client, cat: dict) -> None:
    today = date.today().isoformat()
    for s in tcgdex.list_sets(c, "en"):
        sid = s["id"]
        if not re.match(r"^(sv|me)\d", sid):
            continue
        cached = cat["en_sets"].get(sid)
        if cached and cached.get("release") and _days_between(cached["release"], today) > 120:
            continue  # 發售超過 4 個月的系列不會再變動
        d = tcgdex.get_set(c, "en", sid)
        if not d or not d.get("releaseDate"):
            continue
        cat["en_sets"][sid] = {
            "name": d["name"],
            "release": d["releaseDate"],
            "official": d["cardCount"]["official"],
            "cards": [[x["localId"], x["name"], x.get("image"), x["id"]] for x in d.get("cards", [])],
        }


def _en_candidates(cat: dict, en_name: str, jp_set: str, jp_release: str) -> list[dict]:
    allowed = config.EN_SET_OVERRIDES.get(jp_set)
    lo, hi = config.EN_RELEASE_WINDOW_DAYS
    out = []
    for sid, s in cat["en_sets"].items():
        if allowed is not None and sid not in allowed:
            continue
        if allowed is None and not (lo <= _days_between(jp_release, s["release"]) <= hi):
            continue
        for local_id, name, image, cid in s["cards"]:
            n = _num(local_id)
            if n is None or n <= s["official"] or _norm(name) != _norm(en_name):
                continue
            out.append({"id": cid, "set": sid, "setName": s["name"], "no": printed_number(local_id, s["official"]),
                        "image": image, "release": s["release"]})
    return out


def _verify_en(c: Client, cand: dict, en_name: str, jp_set: str, jp_local: str) -> bool:
    """用 SNKRDUNK 英文版商品上的日版卡號確認對應是否正確。"""
    try:
        for aid in snkrdunk.search_apparel_ids(c, f"{en_name} {cand['no']}", limit=4):
            ap = snkrdunk.get_apparel(c, aid)
            if snkrdunk.language_of(ap) == "en" and snkrdunk.product_number_matches(ap, jp_set, jp_local):
                return True
    except HttpError as e:
        log.warning("確認美版對應失敗 %s：%s", cand["id"], e)
    return False


def map_en(c: Client, cat: dict, e: dict) -> None:
    ov = config.CARD_OVERRIDES.get(e["id"], {})
    if "en" in ov:
        cid = ov["en"]
        if cid is None:
            e["en"] = None
            return
        for sid, s in cat["en_sets"].items():
            for local_id, name, image, card_id in s["cards"]:
                if card_id == cid:
                    e["en"] = {"id": cid, "set": sid, "setName": s["name"], "name": name,
                               "no": printed_number(local_id, s["official"]),
                               "image": tcgdex.image_url(image), "verified": True}
                    return
    if not e.get("en_name"):
        e["en"] = None
        return
    cands = _en_candidates(cat, e["en_name"], e["set"], e["release"])
    chosen, verified = None, False
    for cand in cands[:3]:
        if _verify_en(c, cand, e["en_name"], e["set"], e["localId"]):
            chosen, verified = cand, True
            break
    if not chosen and len(cands) == 1:
        chosen = cands[0]
    e["en"] = None if not chosen else {
        "id": chosen["id"], "set": chosen["set"], "setName": chosen["setName"], "name": e["en_name"],
        "no": chosen["no"], "image": tcgdex.image_url(chosen["image"]), "verified": verified,
    }


# ---------- 日版 / 繁中版 ----------

def _map_snkrdunk(c: Client, set_id: str, local_id: str, number: str) -> dict:
    found: dict = {}
    for aid in snkrdunk.search_apparel_ids(c, f"{set_id} {number}"):
        ap = snkrdunk.get_apparel(c, aid)
        if not snkrdunk.product_number_matches(ap, set_id, local_id):
            continue
        lang = snkrdunk.language_of(ap)
        if lang in ("jp", "cn") and lang not in found:
            found[lang] = ap
        if "jp" in found and "cn" in found:
            break
    return found


# ---------- 繁中卡名 ----------
# TCGdex 的繁中資料常常缺少秘稀卡（例如 SV8 只有 1～106 號），但同一隻寶可夢的普卡名稱一樣，
# 所以用「同系列、同編號的日文名 → 繁中名」建一本對照表，再拿秘稀卡的日文名去查。

_TW_DICT_PATTERN = r"^(SV|S|M)\d"


def refresh_tw_names(c: Client, cat: dict) -> dict:
    names = cat.setdefault("tw_names", {})
    seen = cat.setdefault("tw_names_sets", {})
    for s in tcgdex.list_sets(c, "zh-tw"):
        sid = s["id"]
        total = (s.get("cardCount") or {}).get("total")
        if not re.match(_TW_DICT_PATTERN, sid) or seen.get(sid) == total:
            continue
        tw = tcgdex.get_set(c, "zh-tw", sid)
        ja = tcgdex.get_set(c, "ja", sid)
        if tw and ja:
            jp_by_no = {x["localId"]: x.get("name") for x in ja.get("cards", [])}
            for x in tw.get("cards", []):
                jp = jp_by_no.get(x["localId"])
                if jp and x.get("name"):
                    names.setdefault(jp, x["name"])
        seen[sid] = total
    return names


def _derive_tw(jp: str | None, names: dict) -> str | None:
    if not jp:
        return None
    if names.get(jp):
        return names[jp]
    # 超級進化：メガルカリオex → 超級路卡利歐ex、メガリザードンXex → 超級噴火龍X ex
    m = re.fullmatch(r"メガ(.+?)([XY])?ex", jp)
    if m:
        base = names.get(m.group(1)) or names.get(m.group(1) + "ex", "").removesuffix("ex") or None
        if base:
            return f"超級{base}{m.group(2)} ex" if m.group(2) else f"超級{base}ex"
    return None


def fill_tw_names(c: Client, cat: dict) -> int:
    """補上缺少的繁中卡名，回傳補了幾張。"""
    names = refresh_tw_names(c, cat)
    filled = 0
    for e in cat["cards"].values():
        if e["name"].get("tw"):
            continue
        tw = _derive_tw(e["name"].get("jp"), names)
        if tw:
            e["name"]["tw"] = tw
            filled += 1
    return filled


def build(c: Client, cat: dict, max_new: int) -> int:
    """補齊目錄，回傳這次新增的卡片數。"""
    refresh_en_sets(c, cat)
    added = 0
    for s in tcgdex.list_sets(c, "ja"):
        sid = s["id"]
        if not re.match(config.JP_SET_PATTERN, sid):
            continue
        meta = cat["sets"].get(sid)
        if meta and (meta.get("done") or meta.get("skip")):
            continue
        d = tcgdex.get_set(c, "ja", sid)
        if not d or not d.get("releaseDate"):
            continue
        if d["releaseDate"] < config.MIN_RELEASE:
            cat["sets"][sid] = {"skip": True, "release": d["releaseDate"]}
            continue
        tw = tcgdex.get_set(c, "zh-tw", sid)
        official = d["cardCount"]["official"]
        cat["sets"][sid] = meta = {
            "name": {"jp": d["name"], "tw": tw["name"] if tw else None},
            "release": d["releaseDate"], "official": official, "done": False,
        }
        tw_cards = {x["localId"]: x for x in (tw or {}).get("cards", [])}
        for card in d.get("cards", []):
            cid, local_id = card["id"], card["localId"]
            n = _num(local_id)
            if n is None or (config.ONLY_SECRET_RARES and n <= official) or cid in cat["cards"]:
                continue
            if added >= max_new:
                return added
            number = printed_number(local_id, official)
            try:
                snk = _map_snkrdunk(c, sid, local_id, number)
            except HttpError as e:
                log.warning("SNKRDUNK 查詢失敗 %s：%s", cid, e)
                continue
            jp_ap = snk.get("jp")
            en_name, rarity = snkrdunk.parse_name(jp_ap) if jp_ap else (None, None)
            twc = tw_cards.get(local_id)
            e = {
                "id": cid, "set": sid, "localId": local_id, "no": number, "release": d["releaseDate"],
                "rarity": rarity, "en_name": en_name,
                "name": {"jp": card.get("name"), "tw": twc.get("name") if twc else None},
                "image": {"jp": tcgdex.image_url(card.get("image")) or snkrdunk.image_of(jp_ap),
                          "tw": tcgdex.image_url(twc.get("image")) if twc and twc.get("image") else None},
                "snk": {k: {"aid": v["id"], "pid": v["productCatalogId"]} for k, v in snk.items()},
                "added": datetime.now().strftime("%Y-%m-%d"),
            }
            map_en(c, cat, e)
            cat["cards"][cid] = e
            added += 1
            log.info("新增 %s %s %s（美版：%s）", cid, e["name"]["jp"], rarity or "?",
                     e["en"]["id"] if e.get("en") else "無")
        meta["done"] = True
    return added


def retry_missing_en(c: Client, cat: dict, limit: int = 60) -> None:
    """美版比日版晚出，之前沒對應到的卡定期再試一次。"""
    todo = [e for e in cat["cards"].values() if e.get("en") is None and e.get("en_name")]
    todo.sort(key=lambda e: e.get("en_checked", ""))
    for e in todo[:limit]:
        map_en(c, cat, e)
        e["en_checked"] = date.today().isoformat()
