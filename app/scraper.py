"""讀取商品網頁：抓 HTML，抽出標題、meta、JSON-LD 商品資料與可見文字。"""
import json
import re

import requests
from bs4 import BeautifulSoup

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MAX_TEXT = 40000  # 只保留網頁可見文字的前 4 萬字，商品資訊通常都在前段


def _jsonld_products(soup: BeautifulSoup) -> list:
    return jsonld_products([tag.string or "" for tag in soup.find_all("script", type="application/ld+json")])


def jsonld_products(blocks) -> list:
    """從 JSON-LD 文字找出商品資料（Product / Offer）。"""
    found = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            t = node.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(x in ("Product", "Offer", "AggregateOffer") for x in types if x):
                found.append(node)
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)

    for b in blocks:
        try:
            walk(json.loads(b or ""))
        except (ValueError, TypeError):
            continue
    return found[:5]


def page_from_ext(url: str, d: dict) -> dict:
    """擴充在瀏覽器讀好的商品頁摘要（標題、meta、JSON-LD、文字）→ 跟 parse_html 一樣的格式。"""
    meta = {}
    for kv in d.get("meta") or []:
        if isinstance(kv, list) and len(kv) == 2 and kv[0] and kv[1]:
            key = str(kv[0])
            if key.startswith(("og:", "product:", "twitter:")) or key in ("description", "price", "priceCurrency"):
                meta[key] = str(kv[1])[:500]
    return {"url": url, "title": str(d.get("title") or "")[:500], "meta": meta,
            "jsonld": jsonld_products([str(x) for x in (d.get("ld") or [])][:20]),
            "text": re.sub(r"\s+", " ", str(d.get("text") or ""))[:MAX_TEXT],
            "hint": d.get("hint") if isinstance(d.get("hint"), dict) else {}, "fetch_error": ""}


def parse_html(html: str, url: str = "") -> dict:
    soup = BeautifulSoup(html, "html.parser")
    meta = {}
    for m in soup.find_all("meta"):
        key = m.get("property") or m.get("name") or m.get("itemprop")
        if key and m.get("content") and (
            key.startswith(("og:", "product:", "twitter:")) or key in ("description", "price", "priceCurrency")
        ):
            meta[key] = m["content"][:500]
    products = _jsonld_products(soup)
    for t in soup(["script", "style", "noscript", "svg", "iframe"]):
        t.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return {
        "url": url,
        "title": (soup.title.string or "").strip() if soup.title and soup.title.string else "",
        "meta": meta,
        "jsonld": products,
        "text": text[:MAX_TEXT],
    }


def fetch_page(url: str, timeout: int = 20) -> dict:
    """抓網頁。失敗時回傳只含網址的資料，讓 AI 自己用 web_fetch 再讀一次。"""
    try:
        r = requests.get(
            url,
            headers={"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"},
            timeout=timeout,
        )
        if r.status_code in (403, 429) or "Access Denied" in r.text[:1000]:
            return {"url": url, "title": "", "meta": {}, "jsonld": [], "text": "",
                    "fetch_error": "網站拒絕程式讀取", "blocked": True}
        r.raise_for_status()
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding
        data = parse_html(r.text, url)
        data["fetch_error"] = ""
        return data
    except requests.RequestException as e:
        return {"url": url, "title": "", "meta": {}, "jsonld": [], "text": "", "fetch_error": str(e)}
