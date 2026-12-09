"""各網站搜尋結果的解析（用網站實際回傳的格式，不連網）。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
import shops  # noqa: E402


class Resp:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def test_ruten():
    calls = []

    def fake_get(url, params=None, **kw):
        calls.append(url)
        if "search" in url:
            return Resp({"TotalRows": 2, "Rows": [{"Id": "22644067413469"}, {"Id": "22640819146968"}]})
        return Resp([{"ProdId": "22644067413469", "ProdName": "羅技G502 Hero遊戲滑鼠", "Currency": "TWD",
                      "PriceRange": [1533, 1627]},
                     {"ProdId": "22640819146968", "ProdName": "羅技G502 HERO有線滑鼠", "Currency": "TWD",
                      "PriceRange": [1570, 1570]}])
    orig = shops.requests.get
    shops.requests.get = fake_get
    try:
        out = shops.search_ruten("羅技 G502")
    finally:
        shops.requests.get = orig
    assert len(out) == 2 and out[0]["price"] == 1533.0
    assert out[0]["url"] == "https://www.ruten.com.tw/item/show?22644067413469"


def test_etmall():
    data = {"SearchProductResult": {"products": [
        {"id": 7969817, "title": "【ADATA 威剛】UV320 64GB USB3.2 隨身碟 白色", "pageLink": "/i/7969817",
         "marketingPrice": "299", "finalPrice": "259", "haveStocks": True},
        {"id": 3167148, "title": "Kingston 金士頓 64GB DataTraveler Kyson", "pageLink": None,
         "finalPrice": "495", "haveStocks": False}]}}
    orig = shops.requests.get
    shops.requests.get = lambda url, params=None, **kw: Resp(data)
    try:
        out = shops.search_etmall("USB 隨身碟 64GB")
    finally:
        shops.requests.get = orig
    assert out[0] == {"site": "東森購物", "title": "【ADATA 威剛】UV320 64GB USB3.2 隨身碟 白色", "price": 259.0,
                      "url": "https://www.etmall.com.tw/i/7969817", "in_stock": True}
    assert out[1]["url"] == "https://www.etmall.com.tw/i/3167148" and out[1]["in_stock"] is False


def test_link_reasons():
    import compare_free
    saved = dict(shops.SHOPS)
    shops.SHOPS.clear()
    shops.SHOPS["東森購物"] = (lambda q: [{"site": "東森購物", "title": "完全不同的東西 衛生紙", "price": 99.0,
                                          "url": "https://www.etmall.com.tw/i/1"}], "etmall.com.tw")
    shops.SHOPS["PChome 24h"] = (lambda q: [], "pchome")
    page = {"url": "https://x.example/p", "title": "SanDisk Ultra USB 3.0 隨身碟 64GB", "html": "",
            "jsonld": [{"@type": "Product", "name": "SanDisk Ultra USB 3.0 隨身碟 64GB", "offers": {"price": "300"}}],
            "meta": {}, "text": "", "fetch_error": "", "hint": {}}
    try:
        r = compare_free.compare(page, log=lambda m: None, bridge=None, sites={"東森購物", "PChome 24h", "博客來"})
    finally:
        shops.SHOPS.clear()
        shops.SHOPS.update(saved)
    assert r["link_reasons"] == {"東森購物": "nomatch", "博客來": "none"}, r["link_reasons"]
    assert set(r["search_links"]) == {"東森購物", "博客來"}
    # 沒有相符的商品時，照樣列出搜到的結果（標示「其他搜尋結果」，備註寫哪裡不同）
    assert [o["group"] for o in r["offers"]] == ["other"] and r["offers"][0]["note"]


def test_site_lists_consistent():
    names = {n for n, _g, _d in shops.ALL_SITES}
    assert set(shops.SHOPS) | set(shops.BROWSER_SEARCH) == names
    assert set(shops.BROWSER_SEARCH) == set(shops.BROWSER_DOMAINS)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
