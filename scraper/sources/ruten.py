"""露天市集：繁中版卡價，以及美版 PSA 10 的刊登價。
露天沒有公開成交價，這裡取「符合條件的刊登價中位數」，並記錄樣本數。
"""
from __future__ import annotations

import re
import statistics

from net import Client

SEARCH = "https://rtapi.ruten.com.tw/api/search/v3/index.php/core/prod"
PROD = "https://rtapi.ruten.com.tw/api/prod/v2/index.php/prod"
HEADERS = {"Referer": "https://www.ruten.com.tw/", "Origin": "https://www.ruten.com.tw"}

# 這些字出現在標題就排除：整盒、卡包、福袋、代購、多張一起賣等
_JUNK = re.compile(r"異圖|錯版|錯印|有損|瑕疵|損傷|受損|折痕|賣場|勿下標|請先詢問|詢價|不賣|卡盒|整盒|補充包|卡包|原盒|福袋|任選|一套|套組|全套|收藏冊|卡套|卡磚|代購|預購|代標|空盒|仿|自製|復刻|Proxy|proxy|\d+\s*張|(?<![A-Za-z])[xX×]\s*[2-9](?!\d)")
_GRADED = re.compile(r"PSA|BGS|CGC|ARS|SGC|鑑定|評級|分卡", re.I)
_PSA10 = re.compile(r"PSA\s*-?\s*10|PSA10", re.I)
_PSA9 = re.compile(r"PSA\s*-?\s*9(?!\d)", re.I)
_ZH = re.compile(r"中文|繁中|中版|繁體|台版")
_NOT_TW = re.compile(r"日版|日文|日本|英文|英版|美版|韓版|韓文|簡中|簡體|簡体|Japanese|Korean|English|\bJP\b|\bEN\b", re.I)
_NOT_EN = re.compile(r"日版|日文|日本|中文|繁中|簡中|韓版|Japanese|Korean|Chinese|\bJP\b|\bJPN\b|\bKR\b", re.I)


def listings(c: Client, query: str, limit: int = 40) -> list[dict]:
    s = c.get(SEARCH, params={"q": query, "type": "direct", "sort": "rnk/dc", "offset": 1, "limit": limit},
              headers=HEADERS)
    ids = [r["Id"] for r in (s.get("Rows") or []) if r.get("Id")]
    if not ids:
        return []
    items = c.get(PROD, params={"id": ",".join(ids)}, headers=HEADERS)
    out = []
    for x in items or []:
        pr = x.get("PriceRange") or []
        if not pr or not pr[0]:
            continue
        # 價格區間代表多規格商品，取最低價容易失真，直接跳過
        if len(pr) > 1 and pr[-1] and pr[-1] > pr[0] * 1.05:
            continue
        # 99999、88888 這類佔位價格不是真的要賣
        if re.fullmatch(r"(\d)\1{3,}(\.0+)?", f"{pr[0]:g}"):
            continue
        out.append({
            "id": x.get("ProdId"),
            "name": x.get("ProdName") or "",
            "price": float(pr[0]),
            "currency": (x.get("Currency") or "TWD").upper(),
        })
    return out


def _has_number(name: str, number: str) -> bool:
    a, b = number.split("/")
    return re.search(rf"(?<!\d)0*{int(a)}\s*/\s*0*{int(b)}(?!\d)", name) is not None


MIN_SAMPLES = 2  # 刊登價只有 1 筆時太容易失真，不採用


def _robust_median(values: list[float]) -> tuple[float | None, int]:
    if len(values) < MIN_SAMPLES:
        return None, len(values)
    m = statistics.median(values)
    kept = [v for v in values if m / 3 <= v <= m * 3]
    if not kept:
        return None, 0
    return round(statistics.median(kept), 2), len(kept)


def _merged(c: Client, queries: list[str]) -> list[dict]:
    seen, out = set(), []
    for q in queries:
        for it in listings(c, q):
            if it["id"] not in seen:
                seen.add(it["id"])
                out.append(it)
    return out


def tw_prices(c: Client, tw_name: str, number: str) -> dict:
    """繁中版：裸卡與 PSA 10（台幣）。"""
    items = _merged(c, [f"{tw_name} {number}", f"{number} 中文"])
    raw, psa10 = [], []
    for it in items:
        n = it["name"]
        if it["currency"] != "TWD" or not _has_number(n, number) or _JUNK.search(n):
            continue
        if not _ZH.search(n) or _NOT_TW.search(n):
            continue
        if _PSA10.search(n):
            psa10.append(it["price"])
        elif not _GRADED.search(n):
            raw.append(it["price"])
    r, rn = _robust_median(raw)
    p, pn = _robust_median(psa10)
    return {"raw": r, "raw_n": rn, "psa10": p, "psa10_n": pn}


def en_psa10(c: Client, en_name: str, en_number: str, to_usd: dict[str, float]) -> dict:
    """美版 PSA 10：露天上的英文版鑑定卡刊登價，換算成美金。"""
    items = listings(c, f"{en_name} {en_number}")
    vals = []
    for it in items:
        n = it["name"]
        if not _has_number(n, en_number) or not _PSA10.search(n) or _NOT_EN.search(n) or _JUNK.search(n):
            continue
        rate = to_usd.get(it["currency"])
        if rate:
            vals.append(it["price"] * rate)
    p, pn = _robust_median(vals)
    return {"psa10": round(p, 2) if p else None, "psa10_n": pn}
