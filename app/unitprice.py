"""從商品標題算出總數量與單價。

例：「五月花厚棒抽取式衛生紙90抽x10包/袋」→ 900 抽
    「五月花 厚棒抽取式衛生紙6袋/箱(90抽x10包/袋)」→ 5400 抽
整箱、多入組的價格換算成「每抽 / 每 ml / 每 g …」的單價，才能公平比較。
"""
import re
import unicodedata

# 內容單位（越前面越優先當作計價單位）與換算
CONTENT = [
    ("抽", "抽", 1), ("張", "張", 1), ("gb", "GB", 1), ("tb", "GB", 1024), ("ml", "ml", 1), ("毫升", "ml", 1), ("cc", "ml", 1),
    ("公升", "ml", 1000), ("l", "ml", 1000), ("g", "g", 1), ("公克", "g", 1), ("克", "g", 1),
    ("kg", "g", 1000), ("公斤", "g", 1000), ("錠", "錠", 1), ("粒", "粒", 1), ("顆", "顆", 1),
    ("片", "片", 1), ("枚", "枚", 1), ("捲", "捲", 1), ("卷", "捲", 1),
]
# 包裝單位：互相相乘（90抽 x 10包 x 6袋）
PACK = ["包", "袋", "盒", "箱", "組", "串", "瓶", "罐", "件", "條", "入", "提", "桶"]

_NUM = r"(\d+(?:\.\d+)?)"
_CONTENT_RE = re.compile(_NUM + r"\s*(" + "|".join(sorted((c[0] for c in CONTENT), key=len, reverse=True)) + r")(?![a-wyz])")
_PACK_RE = re.compile(r"(?<![\d.])(\d+)\s*(" + "|".join(PACK) + r")")
_TOTAL_RE = re.compile(r"共\s*(\d+)\s*(" + "|".join(PACK) + r")")
_BARE_X = re.compile(r"[x*]\s*(\d+)(?![\d.]|\s*(?:" + "|".join(PACK + [c[0] for c in CONTENT]) + r"))")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("×", "x").replace("＊", "*")
    # 「86+4抽」（加量包）→ 90抽
    return re.sub(r"(\d+)\s*\+\s*(\d+)(?=\s*[抽張片顆粒錠枚入])", lambda m: str(int(m.group(1)) + int(m.group(2))), s)


_STORAGE = re.compile(r"隨身碟|記憶卡|硬碟|ssd|microsd|sd卡|\dgb|\dtb|usb")


def quantity(title: str):
    """回傳 (單位, 總數量)；看不出來時回傳 None。"""
    n = _norm(title)
    if _STORAGE.search(n):
        # 隨身碟的「64G」是 64GB，不是 64 公克（容量都是 2 的次方）
        n = re.sub(r"(\d+)\s*g(?![a-z])", lambda m: m.group(1) + ("gb" if int(m.group(1)) >= 4 and
                   not int(m.group(1)) & (int(m.group(1)) - 1) else "g"), n)
    # 內容單位：照優先順序找第一個出現的
    base = None
    found = {}
    for m in _CONTENT_RE.finditer(n):
        unit, mult = next((u, k) for w, u, k in CONTENT if w == m.group(2))
        found.setdefault(unit, float(m.group(1)) * mult)
    for _w, unit, _k in CONTENT:
        if unit in found:
            base = (unit, found[unit])
            break
    # 包裝單位：每種單位取第一次出現的數字相乘
    packs = {}
    for m in _PACK_RE.finditer(n):
        packs.setdefault(m.group(2), int(m.group(1)))
    total = _TOTAL_RE.search(n)
    if total:
        mult = int(total.group(1))  # 「共 60 包」已經是總數
    else:
        mult = 1
        for v in packs.values():
            mult *= v
        for m in _BARE_X.finditer(n):  # 「100抽x10」後面沒寫單位
            mult *= int(m.group(1))
    if base:
        unit, amount = base
        if unit == "捲" and not packs and not total:
            return unit, amount
        return unit, amount * mult
    if packs:
        # 沒有內容單位時，用最小的包裝單位計數（例如 10包、6袋x10包 → 包）
        inner = next(iter(packs))  # 標題裡最先寫的包裝單位通常是最小的那一層
        return inner, float(mult)
    return None


def unit_price(title: str, price):
    """回傳 (單價, 單位, 總數量)；算不出來時回傳 None。"""
    if not isinstance(price, (int, float)) or price <= 0:
        return None
    q = quantity(title)
    if not q or q[1] <= 0:
        return None
    return price / q[1], q[0], q[1]


def compare(orig_title, orig_price, title, price):
    """回傳 (候選單價, 單位, 相對原商品的百分比差)；兩邊單位不同或算不出來時百分比為 None。
    兩邊數量一樣時不算單價（直接比價格就好）。"""
    c = unit_price(title, price)
    o = unit_price(orig_title, orig_price)
    if not c:
        return None
    if o and o[1] == c[1]:
        return c[0], c[1], (c[0] / o[0] - 1) * 100
    return c[0], c[1], None


def fmt_unit(v: float, unit: str) -> str:
    if v >= 100:
        s = f"{v:,.0f}"
    elif v >= 1:
        s = f"{v:.2f}".rstrip("0").rstrip(".")
    else:
        s = f"{v:.3f}".rstrip("0").rstrip(".")
    return f"{s}/{unit}"


def annotate(result: dict) -> dict:
    """在每個比價結果加上 unit_price、unit、unit_pct（相對原商品的單價差 %）與 pct（沒有單價時用價格算）。"""
    p = result.get("product", {})
    base = p.get("price")
    for o in result.get("offers", []):
        price = o.get("price")
        r = compare(p.get("name", ""), base, o.get("title", ""), price)
        o["unit_price"], o["unit"], o["unit_pct"] = (r if r else (None, "", None))
        if o["unit_pct"] is not None:
            o["pct"] = o["unit_pct"]
        elif isinstance(price, (int, float)) and isinstance(base, (int, float)) and base > 0:
            o["pct"] = (price / base - 1) * 100
        else:
            o["pct"] = None
    oq = unit_price(p.get("name", ""), base)
    if oq:
        p["unit_price"], p["unit"] = oq[0], oq[1]
    return result
