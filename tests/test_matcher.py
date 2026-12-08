"""比對規則的測試：同品牌、同輸出但不同種類的商品不能被當成同一個。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
import matcher as M  # noqa: E402

SAME, SIMILAR = 0.70, 0.45


def s(orig, title, price=None):
    return M.score(orig, title, price)[0]


def test_powerbank_vs_cable():
    pb = {"name": "Anker 737 Power Bank 24000mAh 行動電源 支援100W快充", "brand": "Anker", "price": 3990}
    assert M.main_category(pb["name"]) == {"powerbank"}
    assert s(pb, "Anker 737 PowerCore 24K 行動電源 24000mAh 100W", 3790) >= SIMILAR
    for t in ["Anker 100W USB-C to USB-C 快充線 編織 1.8m", "Anker 737 100W 充電線 Type-C 支援快充",
              "Anker 737 GaNPrime 100W 充電器", "適用Anker行動電源 收納包"]:
        assert s(pb, t, 3500) < SIMILAR, t
    # 行動電源附贈充電線，還是行動電源
    assert M.main_category("Anker 行動電源 24000mAh 附充電線") == {"powerbank"}


def test_cable_vs_powerbank():
    c = {"name": "ASUS 華碩 100W 快充 USB-C 充電線 2M", "brand": "ASUS", "price": 690}
    assert s(c, "華碩 ASUS USB-C 100W 傳輸線 2M", 650) >= SIMILAR
    assert s(c, "ASUS 100W 行動電源 20000mAh", 690) < SIMILAR


def test_mouse_vs_mousepad():
    m = {"name": "Logitech G502 HERO 電競滑鼠", "brand": "Logitech", "price": 1490}
    assert s(m, "羅技 G502 HERO 高效能電競滑鼠", 1390) >= SAME
    assert s(m, "羅技 G502 電競滑鼠墊", 1390) < SIMILAR


def test_queries_keep_category():
    q = M.build_queries({"name": "Baseus 倍思 超長型號名稱 Blade 系列 數位顯示 100W 快充 20000mAh 大容量 筆電可用 行動電源",
                         "brand": "Baseus"})
    assert any("行動電源" in x for x in q), q


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
