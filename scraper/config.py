"""抓價系統的設定。改這裡就能調整追蹤範圍與抓取頻率。"""

# 只追蹤這個日期之後發售的日版系列（近 3~4 年）
MIN_RELEASE = "2023-01-01"

# 要追蹤的日版系列代號格式：朱&紫(SV)與 MEGA(M) 系列擴充包；不含特典卡(SV-P)與起始組合
JP_SET_PATTERN = r"^(SV|M)\d"

# 只追蹤卡號大於系列官方張數的卡（AR、SR、SAR、UR、SA 等高稀有卡）
ONLY_SECRET_RARES = True

# 每次執行最多新增幾張卡到卡片目錄（第一次建立目錄要跑好幾天才會完整）
CATALOG_NEW_PER_RUN = 250

# 每次執行最多更新幾張卡的價格（依「最久沒更新」優先）
MAX_CARDS_PER_RUN = 900

# PSA 9 與 BGS 9.5 每週更新一次（0=週一 … 6=週日），平常只更新裸卡與 PSA 10
WEEKLY_GRADES_WEEKDAY = 6

# 走勢圖保留天數
HISTORY_DAYS = 400

# 同一個網站兩次請求之間至少間隔幾秒（禮貌抓取，避免造成對方負擔）
MIN_INTERVAL = {
    "snkrdunk.com": 1.5,
    "rtapi.ruten.com.tw": 1.5,
    "api.tcgdex.net": 0.3,
    "open.er-api.com": 1.0,
}
DEFAULT_INTERVAL = 1.5

# 平行處理的卡片數（各網站仍受上面的間隔限制）
WORKERS = 4

# 日版系列 → 美版系列的手動指定（自動對應錯誤時才需要填），例如 {"SV8a": ["sv08.5"]}
EN_SET_OVERRIDES: dict[str, list[str]] = {}

# 單張卡的手動指定，例如 {"SV8a-217": {"en": "sv08.5-161"}}；填 None 表示沒有美版
CARD_OVERRIDES: dict[str, dict] = {}

# 繁中卡盒名稱（TCGdex 沒有的系列才需要填），名稱取自台灣官方網站 asia.pokemon-card.com/tw/products/
TW_SET_NAMES: dict[str, str] = {
    "SV11B": "漆黑伏特",
    "SV11W": "純白閃焰",
    "M1L": "超級勇氣",
    "M1S": "超級交響樂",
    "M2": "烈獄狂火X",
    "M2a": "超級進化夢想ex",
    "M3": "虛無歸零",
    "M4": "忍者飛旋",
    "M5": "深淵之瞳",
    "M6": "綠寶石風暴",
    "M6a": "30th CELEBRATION",
}

# 日版發售後，美版通常在這個天數內推出
EN_RELEASE_WINDOW_DAYS = (-30, 330)
