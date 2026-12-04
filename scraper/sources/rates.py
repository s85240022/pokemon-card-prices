"""匯率：ExchangeRate-API 的免費公開端點（每日更新）。https://www.exchangerate-api.com/docs/free"""
from __future__ import annotations

from net import Client

URL = "https://open.er-api.com/v6/latest/USD"


def fetch(c: Client) -> dict:
    d = c.get(URL)
    r = d["rates"]
    twd, jpy = float(r["TWD"]), float(r["JPY"])
    return {
        "USD": round(twd, 4),            # 1 美金 = ? 台幣
        "JPY": round(twd / jpy, 5),      # 1 日圓 = ? 台幣
        # 換算成美金用（露天上的跨境商品幣別）
        "to_usd": {k: 1 / float(v) for k, v in r.items() if float(v) > 0},
    }
