"""不靠 AI，從商品網頁辨識：名稱、品牌、型號、價格、規格。"""
import re
from urllib.parse import unquote, urlparse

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


# 這些網站會擋程式直接讀取，必須在瀏覽器開啟後用擴充傳送
BROWSER_ONLY = {"momoshop.com.tw": "momo購物網", "shopee.tw": "蝦皮購物", "coupang.com": "酷澎"}


def browser_only(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return next((v for k, v in BROWSER_ONLY.items() if host.endswith(k)), "")


def name_from_url(url: str) -> str:
    """蝦皮網址本身含商品名稱：https://shopee.tw/商品名稱-i.123.456"""
    path = unquote(urlparse(url).path)
    m = re.match(r"/(.+)-i\.\d+\.\d+", path)
    if not m:
        return ""
    # 型號中的連字號保留（WH-1000XM5），其他的連字號是空格
    s = re.sub(r"(?<![A-Za-z])([A-Za-z]{1,4})-(?=\d)", lambda k: k.group(1) + "\x00", m.group(1))
    return s.replace("-", " ").replace("\x00", "-").strip()


GENERIC = re.compile(r"^(登入|註冊|log ?in|sign ?in|蝦皮購物|momo購物網|access denied|404)", re.I)
SITE_SUFFIX = re.compile(r"\s*[|｜\-–]\s*(?:momo購物網|蝦皮購物|PChome 24h購物|Yahoo奇摩購物中心|Yahoo購物中心|酷澎|Coupang)[^|｜]*$", re.I)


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

    ld_names = []
    for d in page.get("jsonld", []):
        types = d.get("@type") if isinstance(d.get("@type"), list) else [d.get("@type")]
        if "Product" not in types:
            continue
        if d.get("name"):
            ld_names.append(str(d["name"]).strip())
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

    hint = page.get("hint") or {}
    ok = lambda c: len(c) >= 4 and not GENERIC.match(c)
    others = [str(hint.get("name") or ""), name_from_url(page["url"]),
              meta.get("og:title") or meta.get("twitter:title") or "",
              re.split(r"\s+[|｜\-–]\s+(?=[^|｜\-–]*$)", page.get("title", ""))[0]]
    others = [SITE_SUFFIX.sub("", c).strip() for c in others]
    others = [c for c in others if ok(c)]
    ld = max(ld_names, key=len, default="")
    # 結構化資料的名稱有時只是選項（例如顏色「岩石黑」），太短就改用畫面標題
    if len(ld) >= 8 or (ld and not others):
        p["name"] = ld
    elif others:
        p["name"] = others[0][:200]
    else:
        p["name"] = ld
    p["name"] = SITE_SUFFIX.sub("", p["name"]).strip()
    if not p["price"]:
        p["price"] = to_price(meta.get("product:price:amount") or meta.get("og:price:amount") or meta.get("price"))
    if not p["price"] and hint.get("price"):
        p["price"] = to_price(hint["price"])
    if not p["price"]:
        m = PRICE_TEXT.search(page.get("text", "")[:8000])
        if m:
            p["price"] = to_price(m.group(1))
    if not p["brand"]:
        p["brand"] = meta.get("product:brand", "")
    if p["model"] and len(p["model"]) > 40:
        p["model"] = ""
    return p
