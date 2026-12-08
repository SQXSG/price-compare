"""匯率：把海外網站的價格換成台幣。一天抓一次，存在設定資料夾；沒網路時用上次的匯率。"""
import json
import time

import requests

from config import config_dir

FALLBACK = {"CNY": 4.4}  # 完全抓不到匯率時用的約略值（結果會標示「約」）
URL = "https://open.er-api.com/v6/latest/{cur}"  # 免費、不需要金鑰


def _cache_file():
    return config_dir() / "fx.json"


def rate(cur: str) -> tuple[float, bool]:
    """回傳 (1 單位外幣 = 多少台幣, 是否為約略值)。"""
    cur = cur.upper()
    try:
        cache = json.loads(_cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    hit = cache.get(cur)
    if hit and time.time() - hit.get("t", 0) < 86400:
        return hit["rate"], False
    try:
        r = requests.get(URL.format(cur=cur), timeout=10)
        r.raise_for_status()
        v = float(r.json()["rates"]["TWD"])
        cache[cur] = {"rate": v, "t": time.time()}
        _cache_file().write_text(json.dumps(cache), encoding="utf-8")
        return v, False
    except Exception:  # 沒網路或服務暫停：用上次的匯率，再沒有就用約略值
        if hit:
            return hit["rate"], False
        return FALLBACK.get(cur, 1.0), True
