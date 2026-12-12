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
                                          "url": "https://www.etmall.com.tw/i/1"},
                                         {"site": "東森購物", "title": "創見 隨身碟 64GB 便宜", "price": 50.0,
                                          "url": "https://www.etmall.com.tw/i/2"}], "etmall.com.tw")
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
    # 不同種類的東西（衛生紙）不列；同種類的照樣列出（不用價格篩選）
    assert [o["url"][-4:] for o in r["offers"]] == ["/i/2"], r["offers"]
    rel = compare_free._related
    prod = {"name": "SanDisk Ultra USB 3.0 隨身碟 64GB", "price": 300}
    assert rel(prod, "創見 隨身碟 64GB", 0.3, 250) and not rel(prod, "衛生紙 100抽", 0.3, 250)
    assert rel(prod, "創見 隨身碟 64GB", 0.3, 50) and rel(prod, "創見 隨身碟 64GB", 0.3, 1000)


def test_site_lists_consistent():
    names = {n for n, _g, _d in shops.ALL_SITES}
    assert set(shops.SHOPS) | set(shops.BROWSER_SEARCH) | {shops.GOOGLE} == names
    assert set(shops.BROWSER_SEARCH) == set(shops.BROWSER_DOMAINS)
    assert set(shops.PRODUCT_URLS) == set(shops.SHOPS) | set(shops.BROWSER_SEARCH)


def test_product_site_and_key():
    ps = shops.product_site
    assert ps("https://24h.pchome.com.tw/prod/DCAH9W-A900HVGKZ") == "PChome 24h"
    assert ps("https://shopee.tw/KINYO-讀卡機-i.123.456?sp_atk=x") == "蝦皮購物"
    assert ps("https://m.momoshop.com.tw/goods.momo?i_code=123") == "momo購物網"
    assert ps("https://www.etmall.com.tw/i/7969817") == "東森購物"
    # 分類頁、搜尋頁、其他網站不算商品頁
    assert ps("https://24h.pchome.com.tw/store/DCAH") == ""
    assert ps("https://www.momoshop.com.tw/search/searchShop.jsp?keyword=usb") == ""
    assert ps("https://www.mobile01.com/topicdetail.php?f=1&t=2") == ""
    assert ps("http://24h.pchome.com.tw/prod/DCAH9W-A900HVGKZ") == ""  # 只接受 https
    k = shops.url_key
    assert k("https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code=123&osm=g") == \
        k("https://m.momoshop.com.tw/goods.momo?i_code=123")
    assert k("https://shopee.tw/a-i.1.2") == k("https://shopee.tw/product/1/2")


class FakeBridge:
    """假的擴充：Google 搜尋結果 + 商品頁內容"""
    def __init__(self, google, pages):
        self.google, self.pages, self.calls = google, pages, []

    def search(self, site, url, **extra):
        self.calls.append((site, url, extra.get("type")))
        if site == shops.GOOGLE:
            return {"status": "ok", "items": [{"title": "", "url": u} for u in self.google]}
        if extra.get("type") == "page":
            p = self.pages.get(url)
            return {"status": "ok", "items": [], "page": p} if p else {"status": "none"}
        return {"status": "ok", "items": []}


def test_google_flow():
    import compare_free
    saved = dict(shops.SHOPS)
    shops.SHOPS.clear()
    shops.SHOPS["PChome 24h"] = (lambda q: [{"site": "PChome 24h", "title": "KINYO 雙槽讀卡機 KCR-220", "price": 199.0,
                                            "url": "https://24h.pchome.com.tw/prod/DCAA11-A900AAAAA"}], "pchome")
    name = "KINYO USB3.2 雙頭雙槽高速讀卡機 KCR-220"
    page = {"url": "https://tw.buy.yahoo.com/gdsale/x-999.html", "title": name, "html": "",
            "jsonld": [{"@type": "Product", "name": name, "offers": {"price": "250"}}],
            "meta": {}, "text": "", "fetch_error": "", "hint": {}}
    google = ["https://tw.buy.yahoo.com/gdsale/x-999.html",            # 原商品本身：略過
              "https://24h.pchome.com.tw/prod/DCAA11-A900AAAAA?fq=1",  # 一般搜尋已經找到：不重複進入
              "https://www.etmall.com.tw/i/555",                       # 新的：進入確認 → 相符
              "https://www.etmall.com.tw/i/556",                       # 新的：進入確認 → 不相符
              "https://www.etmall.com.tw/Search?keyword=x",            # 搜尋頁：略過
              "https://www.mobile01.com/topicdetail.php?t=1"]          # 不支援的網站：略過
    pages = {"https://www.etmall.com.tw/i/555": {"url": "https://www.etmall.com.tw/i/555", "title": "x", "meta": [],
                                                 "ld": [], "text": "", "hint": {"name": "【KINYO】雙槽讀卡機 KCR-220", "price": "$189"}},
             "https://www.etmall.com.tw/i/556": {"url": "https://www.etmall.com.tw/i/556", "title": "x", "meta": [],
                                                 "ld": [], "text": "", "hint": {"name": "舒潔 衛生紙 100抽", "price": "$99"}}}
    fb = FakeBridge(google, pages)
    try:
        r = compare_free.compare(page, log=lambda m: None, bridge=fb, sites={"PChome 24h", "東森購物", shops.GOOGLE})
    finally:
        shops.SHOPS.clear()
        shops.SHOPS.update(saved)
    visited = sorted(u for s, u, ty in fb.calls if ty == "page")
    assert visited == ["https://www.etmall.com.tw/i/555", "https://www.etmall.com.tw/i/556"], visited
    g = [o for o in r["offers"] if o["url"].endswith("/i/555")]
    assert len(g) == 1 and g[0]["site"] == "東森購物" and g[0]["price"] == 189.0, r["offers"]
    assert "Google" in g[0]["note"] and g[0]["group"] in ("same", "similar")
    assert not any(o["url"].endswith("/i/556") for o in r["offers"])
    # 沒勾 Google 時不搜
    fb2 = FakeBridge(google, pages)
    shops.SHOPS.clear()
    try:
        compare_free.compare(page, log=lambda m: None, bridge=fb2, sites={"東森購物"})
    finally:
        shops.SHOPS.clear()
        shops.SHOPS.update(saved)
    assert not any(s == shops.GOOGLE or ty == "page" for s, _u, ty in fb2.calls)


def test_low_load():
    """低強度搜索：同時最多查 3 個網站，每個網站都還是有查到"""
    import threading, time
    import compare_free
    saved = dict(shops.SHOPS)
    state = {"now": 0, "peak": 0, "sites": set()}
    lock = threading.Lock()

    def fake(site):
        def fn(q):
            with lock:
                state["now"] += 1
                state["peak"] = max(state["peak"], state["now"])
                state["sites"].add(site)
            time.sleep(0.05)
            with lock:
                state["now"] -= 1
            return []
        return fn
    names = [f"S{i}" for i in range(7)]
    name = "KINYO USB3.2 雙頭雙槽高速讀卡機 KCR-220"
    page = {"url": "https://tw.buy.yahoo.com/gdsale/x-999.html", "title": name, "html": "",
            "jsonld": [{"@type": "Product", "name": name, "offers": {"price": "250"}}],
            "meta": {}, "text": "", "fetch_error": "", "hint": {}}
    try:
        for low, cap in ((True, 3), (False, 7)):
            shops.SHOPS.clear()
            shops.SHOPS.update({n: (fake(n), n) for n in names})
            state.update(now=0, peak=0, sites=set())
            compare_free.compare(page, log=lambda m: None, sites=set(names), low_load=low)
            assert state["sites"] == set(names)
            assert (state["peak"] <= 3) if low else (state["peak"] > 3), state
    finally:
        shops.SHOPS.clear()
        shops.SHOPS.update(saved)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
