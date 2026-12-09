"""從標題算總數量與單價。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
import matcher  # noqa: E402
import unitprice as U  # noqa: E402

CASES = {
    "五月花厚棒抽取式衛生紙90抽x10包/袋": ("抽", 900),
    "五月花 厚棒抽取式衛生紙6袋/箱(90抽x10包/袋)": ("抽", 5400),
    "五月花 舒敏厚棒抽取式衛生紙86+4抽x10包": ("抽", 900),
    "【蝦皮直營】五月花新柔韌抽取衛生紙100抽x10": ("抽", 1000),
    "可口可樂 330ml x24入": ("ml", 7920),
    "光泉 鮮乳 1.89L": ("ml", 1890),
    "白蘭 洗衣精 2.7kg x4瓶": ("g", 10800),
    "衛生紙 10包x6袋 共60包": ("包", 60),
}


def test_quantity():
    for title, want in CASES.items():
        assert U.quantity(title) == (want[0], float(want[1])), (title, U.quantity(title))
    assert U.quantity("Logitech G502 HERO 電競滑鼠") is None
    assert U.quantity("Anker 737 Power Bank 24000mAh") is None


def test_box_unit_price():
    up, unit, pct = U.compare("五月花厚棒抽取式衛生紙90抽x10包/袋", 195, "五月花 厚棒抽取式衛生紙6袋/箱(90抽x10包/袋)", 1218)
    assert unit == "抽" and abs(up - 1218 / 5400) < 1e-9 and 3 < pct < 5


def test_series_words():
    o = {"name": "五月花厚棒抽取式衛生紙90抽x10包/袋", "brand": "五月花", "price": 195}
    # 同品牌不同系列：不算相同，只列在「同品牌・其他型號」
    assert matcher.classify(o, "【蝦皮直營】五月花新柔韌抽取衛生紙100抽x10", 137)[2] in ("samebrand", "variant_cap")
    assert matcher.score(o, "五月花 厚棒抽取式衛生紙6袋/箱(90抽x10包/袋)", 1218)[0] >= 0.70


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
