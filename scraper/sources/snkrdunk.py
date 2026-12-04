"""SNKRDUNK（スニダン）：日版卡的實際成交價與每日行情。
只使用 robots.txt 允許的公開頁面與商品頁本身呼叫的資料介面。
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta, timezone

from net import Client

BASE = "https://snkrdunk.com"
JST = timezone(timedelta(hours=9))

CONDITION = {
    "raw": ("trading_card_single_nearly_unused", "A"),
    "psa10": ("trading_card_single_psa10", "PSA10"),
    "psa9": ("trading_card_single_psa9", "PSA9"),
    "bgs95": ("trading_card_single_bgs95", "BGS9.5"),
}


def search_apparel_ids(c: Client, keywords: str, limit: int = 8) -> list[str]:
    html = c.get(f"{BASE}/search", params={"keywords": keywords}, kind="text")
    ids = list(dict.fromkeys(re.findall(r"/apparels/(\d+)", html)))
    return ids[:limit]


def get_apparel(c: Client, apparel_id: str) -> dict:
    return c.get(f"{BASE}/v1/apparels/{apparel_id}")


def language_of(ap: dict) -> str:
    """判斷商品是哪個語言版本：jp / en / cn / other。"""
    name = ap.get("name") or ""
    local = ap.get("localizedName") or ""
    if "[CN]" in name or "中国語版" in local:
        return "cn"
    if re.search(r"\[(?:[A-Z0-9]+ )?EN\b", name) or "英語版" in local or "[EN]" in name:
        return "en"
    if re.search(r"\[(ID|KR|TH)\]", name) or re.search(r"【(インドネシア|韓国|タイ)語版】", local):
        return "other"
    if "語版】" in local:
        return "other"
    return "jp"


def parse_name(ap: dict) -> tuple[str | None, str | None]:
    """從 'Umbreon ex SAR [SV8a 217/187](...)' 取出英文卡名與稀有度。"""
    m = re.match(r"\s*(.+?)\s+([A-Z]{1,4})\s*\[", ap.get("name") or "")
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2)


def image_of(ap: dict | None) -> str | None:
    """SNKRDUNK 商品圖（TCGdex 還沒有卡圖時的備用）。"""
    return ((ap or {}).get("primaryMedia") or {}).get("imageUrl")


def product_number_matches(ap: dict, set_id: str, local_id: str) -> bool:
    pn = (ap.get("productNumber") or "").lower()
    m = re.match(r"pkmn-tcg-(.+)-(\d+)$", pn)
    if not m:
        return False
    return m.group(1) == set_id.lower() and int(m.group(2)) == int(local_id)


def grade_history(c: Client, product_id: int, grade: str) -> dict:
    """回傳 {price, n, stale, points:[[YYYY-MM-DD, price], ...]}；沒有資料時 price 為 None。"""
    code, label = CONDITION[grade]
    d = c.get(f"{BASE}/v3/products/{product_id}/trading-history",
              params={"range": "all", "condition_code": code})
    now = datetime.now(timezone.utc)
    recent = []
    for t in d.get("trades") or []:
        if t.get("title") != label or t.get("label") not in (None, "1枚"):
            continue
        try:
            sold = datetime.fromisoformat(t["soldAt"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if now - sold <= timedelta(days=30):
            recent.append(float(t["price"]))

    points: list[list] = []
    lines = ((d.get("chart") or {}).get("lines") or [])
    if lines:
        by_day: dict[str, float] = {}
        for p in lines[0].get("points") or []:
            if p.get("price") is None:
                continue
            day = datetime.fromtimestamp(p["timestamp"] / 1000, JST).strftime("%Y-%m-%d")
            by_day[day] = float(p["price"])
        points = [[k, v] for k, v in sorted(by_day.items())]

    if recent:
        return {"price": round(statistics.median(recent)), "n": len(recent), "stale": False, "points": points}
    if points:
        return {"price": round(points[-1][1]), "n": 0, "stale": True, "points": points}
    return {"price": None, "n": 0, "stale": True, "points": []}
