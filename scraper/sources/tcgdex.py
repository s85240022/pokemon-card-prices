"""TCGdex 公開 API：卡片資料、繁中/日/英卡名、卡圖，以及美版 TCGplayer 市場價。
文件：https://tcgdex.dev/
"""
from __future__ import annotations

from net import Client, HttpError

BASE = "https://api.tcgdex.net/v2"


def list_sets(c: Client, lang: str) -> list[dict]:
    return c.get(f"{BASE}/{lang}/sets")


def get_set(c: Client, lang: str, set_id: str) -> dict | None:
    try:
        return c.get(f"{BASE}/{lang}/sets/{set_id}")
    except HttpError as e:
        if e.status == 404:
            return None
        raise


def get_card(c: Client, lang: str, card_id: str) -> dict | None:
    try:
        return c.get(f"{BASE}/{lang}/cards/{card_id}")
    except HttpError as e:
        if e.status == 404:
            return None
        raise


def image_url(base: str | None, quality: str = "low") -> str | None:
    """TCGdex 的 image 欄位只是前綴，要加上品質與副檔名。"""
    return f"{base}/{quality}.webp" if base else None


# TCGplayer 價格的版本優先順序（高稀有卡多半是 holofoil）
_VARIANT_ORDER = ["holofoil", "normal", "reverse-holofoil", "1st-edition-holofoil", "unlimited-holofoil"]


def tcgplayer_market(card: dict) -> float | None:
    """回傳美版裸卡的 TCGplayer 市場價（美金）。"""
    tp = ((card or {}).get("pricing") or {}).get("tcgplayer") or {}
    keys = [k for k in _VARIANT_ORDER if k in tp] + [k for k in tp if k not in _VARIANT_ORDER]
    for k in keys:
        v = tp.get(k)
        if isinstance(v, dict):
            price = v.get("marketPrice") or v.get("midPrice")
            if price:
                return float(price)
    return None
