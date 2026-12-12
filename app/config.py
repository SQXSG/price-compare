"""設定檔讀寫：存放在 %APPDATA%\\PriceCompare\\config.json（非 Windows 則在 ~/.pricecompare）。"""
import json
import os
import secrets
from pathlib import Path

APP_NAME = "PriceCompare"

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
EFFORTS = ["low", "medium", "high"]


# 自己的瀏覽器擴充 ID：這些擴充送來的請求不需要配對碼。
# 瀏覽器保證網頁無法冒充擴充的 Origin，所以其他網頁仍然無法呼叫。
# 上架 Chrome / Edge 商店後，把商店給的 ID 加到這裡。
TRUSTED_EXTENSIONS = [
    "eglckaidgickjkhmoainbiamjdokbjok",  # 安裝資料夾內的擴充（manifest 裡的 key 固定了這個 ID）
]


def config_dir() -> Path:
    base = os.environ.get("APPDATA")
    d = Path(base) / APP_NAME if base else Path.home() / ".pricecompare"
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_excel_path() -> str:
    docs = Path.home() / "Documents"
    if not docs.exists():
        docs = Path.home()
    return str(docs / "價格比對紀錄.xlsx")


DEFAULTS = {
    "mode": "free",             # free = 免金鑰直接搜尋；ai = Claude API
    "api_key": "",              # 留空則使用環境變數 ANTHROPIC_API_KEY
    "model": MODELS[0],
    "effort": "medium",
    "excel_path": "",
    "port": 52525,
    "ext_tab_mode": "window",   # 擴充搜尋其他網站時：window = 另開一個視窗，搜完自動關閉；tab = 目前視窗的背景分頁
    "token": "",                # 瀏覽器擴充配對碼（舊版擴充或其他瀏覽器用；新版擴充不需要）
    "country": "TW",            # 搜尋地區（影響搜尋結果）
    "max_searches": 8,
    "low_load": False,          # 低強度搜索：一次最多同時查 3 個網站（比較慢，結果一樣）
}


def load() -> dict:
    path = config_dir() / "config.json"
    cfg = dict(DEFAULTS)
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    changed = False
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(12)
        changed = True
    if not cfg.get("excel_path"):
        cfg["excel_path"] = default_excel_path()
        changed = True
    # 1.3.4：樂天市場常擋機器人，預設不搜；搜尋改成另開視窗（只調整一次，之後尊重使用者的設定）
    if cfg.get("defaults_v") != 2:
        cfg["defaults_v"] = 2
        sites = cfg.get("sites")
        if isinstance(sites, dict) and sites.get("樂天市場") and sum(map(bool, sites.values())) > 1:
            sites["樂天市場"] = False
        cfg["ext_tab_mode"] = "window"
        changed = True
    if changed:
        save(cfg)
    return cfg


def save(cfg: dict) -> None:
    path = config_dir() / "config.json"
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
