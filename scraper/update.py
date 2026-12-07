"""每日更新：補卡片目錄 → 抓三個版本價格 → 寫出網頁用的 JSON。

用法：
  python scraper/update.py                 # 正式執行（設定在 config.py）
  python scraper/update.py --max-cards 5 --catalog-new 5   # 小量測試
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalog  # noqa: E402
import config  # noqa: E402
from net import Client, HttpError  # noqa: E402
from sources import rates, ruten, snkrdunk, tcgdex  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CATALOG_FILE = ROOT / "scraper" / "data" / "catalog.json"
STATE_FILE = ROOT / "scraper" / "data" / "state.json"
WEB_DATA = ROOT / "web" / "data"
TW_TZ = timezone(timedelta(hours=8))

log = logging.getLogger("update")

# 卡號分母（例如 /063）同時屬於好幾個系列時，只靠卡號搜尋會混到別的系列；main() 啟動時算出來
AMBIGUOUS_TOTALS: set[str] = set()


def read_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(p: Path, data, pretty: bool = False) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    if pretty:
        text = json.dumps(data, ensure_ascii=False, indent=1)
    else:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


# ---------- 歷史紀錄 ----------

def put_point(series: list, day: str, value) -> list:
    if value is None:
        return series
    series = [p for p in series if p[0] != day]
    series.append([day, value])
    series.sort(key=lambda p: p[0])
    cutoff = (date.fromisoformat(day) - timedelta(days=config.HISTORY_DAYS)).isoformat()
    return [p for p in series if p[0] >= cutoff]


def change(series: list, days: int) -> float | None:
    if len(series) < 2:
        return None
    last_day, last = series[-1]
    target = (date.fromisoformat(last_day) - timedelta(days=days)).isoformat()
    past = [v for d, v in series if d <= target]
    if not past or not past[-1]:
        return None
    return round((last - past[-1]) / past[-1], 4)


# ---------- 單張卡更新 ----------

def update_card(c: Client, e: dict, st: dict, fx: dict, weekly: bool, today: str) -> dict:
    hist_path = WEB_DATA / "history" / f"{e['id']}.json"
    h = read_json(hist_path, {"jp": {}, "tw": {}, "en": {}})
    p = st.setdefault("p", {"jp": {}, "tw": {}, "en": {}})
    n = st.setdefault("n", {"jp": {}, "tw": {}, "en": {}})
    errors = []

    # 日版：SNKRDUNK 成交
    jp = (e.get("snk") or {}).get("jp")
    if jp:
        grades = ["raw", "psa10"]
        if weekly or "psa9" not in p["jp"]:
            grades += ["psa9", "bgs95"]
        for g in grades:
            try:
                r = snkrdunk.grade_history(c, jp["pid"], g)
            except HttpError as ex:
                errors.append(f"snkrdunk {g}: {ex}")
                continue
            p["jp"][g], n["jp"][g] = r["price"], r["n"]
            if r["points"]:
                pts = r["points"][-config.HISTORY_DAYS:]
                h["jp"][g] = [[d, round(v)] for d, v in pts]

    # 繁中版：露天刊登價
    # 沒有繁中卡名時只用「卡號 中文」搜尋；同總數的系列有好幾個時，標題要含系列代號才算
    tw_name = e["name"].get("tw")
    total = e["no"].split("/")[1]
    # 繁中價合理上限：日版行情換成台幣的 5 倍；沒有日版行情時用固定上限
    jp_raw, jp_psa10 = p["jp"].get("raw"), p["jp"].get("psa10")
    max_raw = max(jp_raw * fx["JPY"] * 5, 500) if jp_raw else 200_000
    max_psa10 = max(jp_psa10 * fx["JPY"] * 5, 2000) if jp_psa10 else max_raw * 10
    try:
        r = ruten.tw_prices(c, tw_name, e["no"], set_code=e["set"],
                            require_set=not tw_name and total in AMBIGUOUS_TOTALS,
                            max_raw=max_raw, max_psa10=max_psa10)
        for g in ("raw", "psa10"):
            p["tw"][g], n["tw"][g] = r[g], r[f"{g}_n"]
            h["tw"][g] = put_point(h["tw"].get(g, []), today, r[g])
    except HttpError as ex:
        errors.append(f"ruten tw: {ex}")

    # 美版：TCGplayer 市場價（PSA 10 目前沒有免費可靠來源，先不抓）
    en = e.get("en")
    if en:
        try:
            card = tcgdex.get_card(c, "en", en["id"])
            v = tcgdex.tcgplayer_market(card)
            p["en"]["raw"], n["en"]["raw"] = v, (1 if v else 0)
            h["en"]["raw"] = put_point(h["en"].get("raw", []), today, v)
        except HttpError as ex:
            errors.append(f"tcgdex: {ex}")

    write_json(hist_path, h)
    st["updated"] = today
    st["chg7"] = {r: change(h[r].get("raw", []), 7) for r in ("jp", "tw", "en")}
    st["chg30"] = {r: change(h[r].get("raw", []), 30) for r in ("jp", "tw", "en")}
    if errors:
        st["errors"] = errors[-5:]
    else:
        st.pop("errors", None)
    return st


# ---------- 輸出網頁資料 ----------

def export(cat: dict, state: dict, fx: dict, stats: dict) -> None:
    out = []
    for cid, e in cat["cards"].items():
        st = state["cards"].get(cid)
        if not st:
            continue
        s = cat["sets"].get(e["set"], {})
        en = e.get("en")
        out.append({
            "id": cid, "set": e["set"], "no": e["no"], "rarity": e.get("rarity"), "release": e["release"],
            "name": {"tw": e["name"].get("tw"), "jp": e["name"].get("jp"), "en": e.get("en_name")},
            "setName": {"tw": (s.get("name") or {}).get("tw") or config.TW_SET_NAMES.get(e["set"]), "jp": (s.get("name") or {}).get("jp"),
                        "en": en["setName"] if en else None},
            "enNo": en["no"] if en else None,
            "enVerified": en.get("verified") if en else None,
            "img": {"tw": e["image"].get("tw"), "jp": e["image"].get("jp"), "en": en["image"] if en else None},
            "snk": (e.get("snk") or {}).get("jp", {}).get("aid"),
            "p": st.get("p"), "n": st.get("n"), "chg7": st.get("chg7"), "chg30": st.get("chg30"),
            "upd": st.get("updated"),
        })
    out.sort(key=lambda x: (x["release"], x["set"], x["no"]), reverse=True)
    write_json(WEB_DATA / "cards.json", out)
    write_json(WEB_DATA / "meta.json", {
        "updated": datetime.now(TW_TZ).isoformat(timespec="minutes"),
        "rates": {"JPY": fx["JPY"], "USD": fx["USD"]},
        "cards": len(out),
        "requests": stats,
    }, pretty=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-cards", type=int, default=config.MAX_CARDS_PER_RUN)
    ap.add_argument("--catalog-new", type=int, default=config.CATALOG_NEW_PER_RUN)
    ap.add_argument("--only", help="只更新指定卡號，例如 SV8a-217")
    ap.add_argument("--time-budget", type=int, default=270, help="最多執行幾分鐘（GitHub Actions 單次上限 6 小時）")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    started = time.monotonic()
    c = Client()
    today = datetime.now(TW_TZ).date().isoformat()
    weekly = datetime.now(TW_TZ).weekday() == config.WEEKLY_GRADES_WEEKDAY

    cat = read_json(CATALOG_FILE, catalog.empty())
    state = read_json(STATE_FILE, {"cards": {}})

    fx = rates.fetch(c)
    log.info("匯率：1 日圓 = %s 台幣，1 美金 = %s 台幣", fx["JPY"], fx["USD"])

    if args.catalog_new > 0:
        added = catalog.build(c, cat, args.catalog_new)
        log.info("卡片目錄新增 %d 張，共 %d 張", added, len(cat["cards"]))
        catalog.retry_missing_en(c, cat)
        log.info("補上繁中卡名 %d 張", catalog.fill_tw_names(c, cat))
        write_json(CATALOG_FILE, cat, pretty=True)

    totals: dict[str, set] = {}
    for e in cat["cards"].values():
        totals.setdefault(e["no"].split("/")[1], set()).add(e["set"])
    AMBIGUOUS_TOTALS.update(t for t, sets in totals.items() if len(sets) > 1)

    ids = list(cat["cards"])
    if args.only:
        ids = [i for i in ids if i == args.only]
    ids.sort(key=lambda i: state["cards"].get(i, {}).get("updated", ""))
    ids = ids[: args.max_cards]
    log.info("這次更新 %d 張卡的價格", len(ids))

    deadline = started + args.time_budget * 60
    done = failed = 0
    with ThreadPoolExecutor(max_workers=config.WORKERS) as pool:
        futures = {}
        for cid in ids:
            futures[pool.submit(_safe_update, c, cat["cards"][cid], state["cards"].get(cid, {}), fx,
                                weekly, today, deadline)] = cid
        for f in as_completed(futures):
            cid = futures[f]
            st = f.result()
            if st is None:
                continue
            state["cards"][cid] = st
            done += 1
            if st.get("errors"):
                failed += 1
            if done % 25 == 0:
                log.info("進度 %d/%d", done, len(ids))
                write_json(STATE_FILE, state)

    write_json(STATE_FILE, state)
    export(cat, state, fx, c.stats)
    log.info("完成：更新 %d 張（%d 張有部分錯誤），請求數 %s，耗時 %.1f 分鐘",
             done, failed, c.stats, (time.monotonic() - started) / 60)
    return 0


def _safe_update(c, e, st, fx, weekly, today, deadline):
    if time.monotonic() > deadline:
        return None
    try:
        return update_card(c, e, dict(st), fx, weekly, today)
    except Exception as ex:  # 單張卡失敗不影響其他卡
        log.exception("更新 %s 失敗", e["id"])
        st = dict(st)
        st["errors"] = [repr(ex)]
        return st


if __name__ == "__main__":
    sys.exit(main())
