"""各購物網站的搜尋。每個函式回傳 [{site, title, price, url}]。
網站改版時只需要修改這個檔案對應的函式。"""
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from product import to_price
from scraper import UA

HEADERS = {"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}
TIMEOUT = 15


def search_pchome(q: str) -> list:
    r = requests.get(
        "https://ecshweb.pchome.com.tw/search/v3.3/all/results",
        params={"q": q, "page": 1, "sort": "rnk/dc"}, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for p in (r.json().get("prods") or [])[:20]:
        pid = p.get("Id")
        if not pid:
            continue
        out.append({"site": "PChome 24h", "title": p.get("name", ""),
                    "price": to_price(p.get("price")), "url": f"https://24h.pchome.com.tw/prod/{pid}"})
    return out


def search_momo(q: str) -> list:
    body = {"host": "momoshop", "flag": "searchEngine",
            "data": {"searchValue": q, "curPage": "1", "priceS": "0", "priceE": "9999999", "searchType": "1"}}
    r = requests.post("https://apisearch.momoshop.com.tw/momoSearchCloud/moec/textSearch",
                      json=body, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    items = ((r.json().get("rtnSearchData") or {}).get("goodsInfoList")) or []
    out = []
    for g in items[:20]:
        code = g.get("goodsCode") or g.get("goodsId") or g.get("i_code")
        price = g.get("goodsPrice") or g.get("SALE_PRICE")
        if isinstance(price, str):
            price = price.split("(")[0]
        out.append({"site": "momo購物網", "title": g.get("goodsName", ""), "price": to_price(price),
                    "url": f"https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={code}" if code
                    else "https://www.momoshop.com.tw/search/searchShop.jsp?keyword=" + q})
    return out


_YAHOO_PRICE = re.compile(r"\$\s*\|?\s*(\d{1,3}(?:,\d{3})+|\d+)(?=\||$|\d+折)")


def parse_yahoo(html: str) -> list:
    soup = BeautifulSoup(html, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = urljoin("https://tw.buy.yahoo.com/", a["href"])
        if "/gdsale/" not in href or href in seen:
            continue
        strings = [s.strip() for s in a.stripped_strings]
        title = max((s for s in strings if not s.startswith("$")), key=len, default="")
        img = a.find("img", alt=True)
        if img and len(img["alt"]) > len(title):
            title = img["alt"]
        m = _YAHOO_PRICE.search("|".join(strings))
        if not title:
            continue
        seen.add(href)
        out.append({"site": "Yahoo購物中心", "title": title,
                    "price": to_price(m.group(1)) if m else None, "url": href})
    return out[:20]


def search_yahoo(q: str) -> list:
    r = requests.get("https://tw.buy.yahoo.com/search/product", params={"p": q},
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return parse_yahoo(r.text)


def search_ruten(q: str) -> list:
    """露天：先用搜尋 API 拿商品編號，再一次查詢名稱與價格（網站本身用的公開 JSON）。"""
    r = requests.get("https://rtapi.ruten.com.tw/api/search/v3/index.php/core/prod",
                     params={"q": q, "type": "direct", "sort": "rnk/dc", "offset": 1, "limit": 20},
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    ids = [str(x.get("Id")) for x in (r.json().get("Rows") or []) if x.get("Id")][:20]
    if not ids:
        return []
    r = requests.get("https://rtapi.ruten.com.tw/api/prod/v2/index.php/prod", params={"id": ",".join(ids)},
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for p in r.json() or []:
        pid = p.get("ProdId")
        rng = p.get("PriceRange") or []
        if not pid or p.get("Currency", "TWD") != "TWD":
            continue
        out.append({"site": "露天拍賣", "title": p.get("ProdName", ""),
                    "price": to_price(rng[0]) if rng else None,
                    "url": f"https://www.ruten.com.tw/item/show?{pid}"})
    return out


def search_etmall(q: str) -> list:
    """東森：搜尋頁本身讀取的公開 JSON（不用開瀏覽器）。"""
    r = requests.get("https://www.etmall.com.tw/Search/Get", params={"Keyword": q},
                     headers={**HEADERS, "Accept": "application/json"}, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for p in ((r.json().get("SearchProductResult") or {}).get("products") or [])[:20]:
        link = p.get("pageLink") or (f"/i/{p['id']}" if p.get("id") else "")
        if not link:
            continue
        out.append({"site": "東森購物", "title": p.get("title", ""), "price": to_price(p.get("finalPrice")),
                    "url": urljoin("https://www.etmall.com.tw/", link), "in_stock": p.get("haveStocks")})
    return out


# 這些網站擋程式搜尋：由瀏覽器擴充搜尋，擴充沒回應時提供「在瀏覽器搜尋」的連結
BROWSER_SEARCH = {
    "momo購物網": "https://www.momoshop.com.tw/search/searchShop.jsp?keyword={q}",
    "蝦皮購物": "https://shopee.tw/search?keyword={q}",
    "樂天市場": "https://www.rakuten.com.tw/search/{q}/",
    "博客來": "https://search.books.com.tw/search/query/key/{q}/cat/all",
    "friDay購物": "https://ec-w.shopping.friday.tw/aisearch?keyword={q}",
    "淘寶": "https://s.taobao.com/search?q={q}",
}

BROWSER_DOMAINS = {"momo購物網": "momoshop.com.tw", "蝦皮購物": "shopee.tw", "樂天市場": "rakuten.com.tw",
                   "博客來": "books.com.tw", "friDay購物": "friday.tw",
                   "淘寶": ("taobao.com", "tmall.com")}

# 網站名稱 → (搜尋函式, 網址關鍵字：原商品就在這個網站時用來排除自己)
SHOPS = {
    "PChome 24h": (search_pchome, "pchome.com.tw"),
    "Yahoo購物中心": (search_yahoo, "buy.yahoo.com"),
    "露天拍賣": (search_ruten, "ruten.com.tw"),
    "東森購物": (search_etmall, "etmall.com.tw"),
}

# 沒找到相同商品時，讓使用者自己看搜尋結果的網頁
SEARCH_PAGES = {**BROWSER_SEARCH, "東森購物": "https://www.etmall.com.tw/Search?keyword={q}"}

# 商品頁的網址格式（Google 搜尋結果裡只進入商品頁，不進分類頁、搜尋頁）
PRODUCT_URLS = {
    "PChome 24h": (r"pchome\.com\.tw$", r"/prod/[A-Z0-9-]{6,}"),
    "Yahoo購物中心": (r"buy\.yahoo\.com$", r"/gdsale/"),
    "露天拍賣": (r"ruten\.com\.tw$", r"/item/show\?"),
    "東森購物": (r"etmall\.com\.tw$", r"/i/\d+"),
    "momo購物網": (r"momoshop\.com\.tw$", r"[?&]i_code=\d+|/goods/GoodsDetail"),
    "蝦皮購物": (r"shopee\.tw$", r"-i\.\d+\.\d+|/product/\d+/\d+"),
    "樂天市場": (r"rakuten\.com\.tw$", r"/shop/[^/]+/product/"),
    "博客來": (r"books\.com\.tw$", r"/products/[0-9A-Z]{6,}"),
    "friDay購物": (r"friday\.tw$", r"/product/|[?&](pid|productId|prodId)=\d+|/p/\d+"),
    "淘寶": (r"(taobao|tmall)\.com$", r"item\.htm\?.*\bid=\d+"),
}


def product_site(url: str) -> str:
    """網址是支援的購物網站的商品頁時，回傳網站名稱；不是的話回傳空字串。"""
    m = re.match(r"https://([^/?#]+)(.*)", url or "")
    if not m:
        return ""
    host, rest = m.group(1).lower(), m.group(2)
    for name, (h, path) in PRODUCT_URLS.items():
        if re.search(h, host) and re.search(path, rest, re.I):
            return name
    return ""


def url_key(url: str) -> str:
    """同一個商品的不同網址（追蹤參數、手機版）視為同一個。"""
    m = re.match(r"https?://([^/?#]+)(.*)", url or "")
    if not m:
        return url or ""
    host = ".".join(m.group(1).lower().split(".")[-3:])
    rest = m.group(2)
    for pat in (r"i_code=(\d+)", r"-i\.(\d+\.\d+)", r"/product/(\d+/\d+)", r"/prod/([A-Z0-9-]+)", r"/i/(\d+)",
                r"/item/show\?(\w+)", r"/gdsale/(?:[^/?#]*-)?(\d+)", r"/products/([0-9A-Z]+)", r"[?&](?:id|pid)=(\d+)"):
        k = re.search(pat, rest, re.I)
        if k:
            return host + "|" + k.group(1).replace("/", ".")
    return host + "|" + rest.split("?")[0].split("#")[0].rstrip("/")


GOOGLE = "Google 搜尋"
GOOGLE_URL = "https://www.google.com/search?q={q}&hl=zh-TW&gl=tw&num=10"
GOOGLE_PAGES = 5   # 最多進入幾個 Google 找到的商品頁

# 設定裡的勾選清單：(網站, 分組, 預設勾選)
ALL_SITES = [
    ("PChome 24h", "tw", True), ("Yahoo購物中心", "tw", True), ("momo購物網", "tw", True),
    ("蝦皮購物", "tw", True), ("露天拍賣", "tw", True), ("樂天市場", "tw", False), ("博客來", "tw", True),
    ("friDay購物", "tw", True), ("東森購物", "tw", True),
    ("淘寶", "overseas", False),
    (GOOGLE, "extra", True),
]
OVERSEAS = {"淘寶": "CNY"}  # 海外網站 → 幣別
