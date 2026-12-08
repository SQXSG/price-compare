"""不靠 AI，從商品網頁辨識：名稱、品牌、型號、價格、規格。"""
import re
from urllib.parse import urlparse

SITE_NAMES = {
    "pchome.com.tw": "PChome 24h",
    "momoshop.com.tw": "momo購物網",
    "buy.yahoo.com": "Yahoo購物中心",
    "bid.yahoo.com": "Yahoo拍賣",
    "shopee.tw": "蝦皮購物",
    "books.com.tw": "博客來",
    "coupang.com": "酷澎",
    "etmall.com.tw": "東森購物",
    "rakuten.com.tw": "樂天市場",
    "friday.tw": "friDay購物",
    "pcone.com.tw": "松果購物",
}


def site_name(url: str) -> str:
    host = urlparse(url).netloc.lower()
    for k, v in SITE_NAMES.items():
        if host.endswith(k):
            return v
    return host.removeprefix("www.")


def to_price(v):
    """'NT$1,290' / '1290.00' / 1290 → 1290.0；無法判斷回傳 None。"""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(v))
    if not m:
        return None
    try:
        f = float(m.group().replace(",", ""))
        return f if f > 0 else None
    except ValueError:
        return None


def _first(v):
    return v[0] if isinstance(v, list) and v else v


def _offer_price(offers):
    offers = offers if isinstance(offers, list) else [offers]
    prices = []
    for o in offers:
        if not isinstance(o, dict):
            continue
        for k in ("price", "lowPrice"):
            p = to_price(o.get(k))
            if p:
                prices.append((p, o.get("priceCurrency") or ""))
                break
    return min(prices) if prices else (None, "")


PRICE_TEXT = re.compile(r"(?:NT\$|NTD|\$|售價|特價|優惠價|價格)\s*[:：]?\s*(\d{1,3}(?:,\d{3})+|\d{2,7})(?!\d)")


def extract(page: dict) -> dict:
    """page 為 scraper.parse_html / fetch_page 的結果。"""
    meta = page.get("meta", {})
    p = {"name": "", "brand": "", "model": "", "price": None, "currency": "TWD",
         "specs": {}, "site": site_name(page["url"]), "url": page["url"]}

    for d in page.get("jsonld", []):
        types = d.get("@type") if isinstance(d.get("@type"), list) else [d.get("@type")]
        if "Product" not in types:
            continue
        p["name"] = p["name"] or str(d.get("name") or "").strip()
        b = _first(d.get("brand"))
        p["brand"] = p["brand"] or str(b.get("name", "") if isinstance(b, dict) else b or "").strip()
        p["model"] = p["model"] or str(d.get("mpn") or d.get("model") or "").strip()
        price, cur = _offer_price(d.get("offers"))
        if price and not p["price"]:
            p["price"], p["currency"] = price, cur or "TWD"
        for prop in d.get("additionalProperty") or []:
            if isinstance(prop, dict) and prop.get("name"):
                p["specs"][str(prop["name"])] = str(prop.get("value", ""))
        gtin = d.get("gtin13") or d.get("gtin") or d.get("gtin12")
        if gtin:
            p["specs"]["條碼"] = str(gtin)

    if not p["name"]:
        p["name"] = meta.get("og:title") or meta.get("twitter:title") or page.get("title", "")
        # 去掉網站名稱後綴：「商品名 - PChome 24h購物」
        p["name"] = re.split(r"\s+[|｜\-–]\s+(?=[^|｜\-–]*$)", p["name"])[0].strip()
    if not p["price"]:
        p["price"] = to_price(meta.get("product:price:amount") or meta.get("og:price:amount") or meta.get("price"))
    if not p["price"]:
        m = PRICE_TEXT.search(page.get("text", "")[:8000])
        if m:
            p["price"] = to_price(m.group(1))
    if not p["brand"]:
        p["brand"] = meta.get("product:brand", "")
    if p["model"] and len(p["model"]) > 40:
        p["model"] = ""
    return p
