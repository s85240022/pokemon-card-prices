# 卡價圖鑑：寶可夢卡牌查價系統

查詢寶可夢卡牌**繁中版、日版、美版**的裸卡與 PSA 鑑定卡價格，附卡圖、價格走勢、收藏市值與鑑定試算。
每天由 GitHub Actions 自動抓價，網頁放在 GitHub Pages，手機可「加到主畫面」當 APP 使用。

## 資料夾

| 路徑 | 內容 |
|---|---|
| `scraper/` | 抓價程式（Python）|
| `scraper/config.py` | 追蹤範圍、抓取頻率等設定 |
| `scraper/data/catalog.json` | 卡片目錄（三個版本的對應關係），自動產生 |
| `scraper/data/state.json` | 各卡最新價格與更新時間，自動產生 |
| `web/` | 網頁（PWA）|
| `web/data/` | 網頁讀取的價格資料，自動產生 |
| `.github/workflows/update.yml` | 每天自動抓價並部署網頁 |

## 價格來源

| 版本 | 裸卡 | PSA / 鑑定卡 | 走勢 |
|---|---|---|---|
| 日版 | SNKRDUNK 近 30 天成交中位數（A 品）| SNKRDUNK 成交：PSA10、PSA9、BGS9.5 | SNKRDUNK 每日行情 |
| 繁中 | 露天「中文版」刊登價中位數 | 露天「中文版 PSA10」刊登價中位數 | 系統上線後每日累積 |
| 美版 | TCGplayer 市場價（經 TCGdex）| 暫不提供（沒有免費可靠來源）| 系統上線後每日累積 |

卡圖、卡名來自 [TCGdex](https://tcgdex.dev/)，匯率來自 [ExchangeRate-API](https://www.exchangerate-api.com/)。
抓取時每個網站至少間隔 1.5 秒，只用 robots.txt 允許的頁面，僅供個人與朋友使用。

## 在自己電腦上測試

```powershell
cd "C:\Users\AGA5-06\Desktop\Claude專案\寶可夢卡價系統"
python -m pip install -r scraper\requirements.txt
python scraper\update.py --catalog-new 5 --max-cards 5
python -m http.server 8000 --directory web
```

然後用瀏覽器打開 http://localhost:8000 。

## 放上 GitHub（第一次）

1. 在 GitHub 建立一個新的**公開** repository（免費方案的 GitHub Pages 需要公開）。
2. 把這個資料夾推上去（`main` 分支）。
3. repository 的 **Settings → Pages → Build and deployment → Source** 選 **GitHub Actions**。
4. **Actions** 分頁 → 「每日更新卡價並部署」→ **Run workflow**。
   第一次建立卡片目錄要跑好幾次（每次新增 250 張），之後每天早上 5 點自動更新。
5. 網址是 `https://<你的帳號>.github.io/<repository 名稱>/`。

## 常見調整

- 追蹤更早的系列：改 `config.py` 的 `MIN_RELEASE`。
- 美版對應錯誤：在 `config.py` 的 `CARD_OVERRIDES` 指定，例如 `{"SV8a-217": {"en": "sv08.5-161"}}`。
- 網頁發布失敗（deploy 出現紅叉）：不要按 Re-run，改到 Actions →「每日更新卡價並部署」→ Run workflow，勾選「只重新發布網頁，不抓價」。
- 只重抓某張卡：`python scraper\update.py --only SV8a-217 --catalog-new 0`
