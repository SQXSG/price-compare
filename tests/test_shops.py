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


def test_site_lists_consistent():
    names = {n for n, _g, _d in shops.ALL_SITES}
    assert set(shops.SHOPS) | set(shops.BROWSER_SEARCH) == names
    assert set(shops.BROWSER_SEARCH) == set(shops.BROWSER_DOMAINS)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
