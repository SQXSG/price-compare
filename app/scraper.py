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

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(tag.string or ""))
        except (ValueError, TypeError):
            continue
    return found[:5]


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
