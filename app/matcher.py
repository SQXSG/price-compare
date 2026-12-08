"""不靠 AI 的商品比對：抽出型號、規格、關鍵字，計算兩個商品標題是不是同一個商品。"""
import re
import unicodedata
from difflib import SequenceMatcher

from i18n import t

NOISE = [
    "限時", "免運", "現貨", "公司貨", "原廠", "官方", "旗艦店", "正品", "保固", "特價", "熱銷", "新品",
    "最新", "獨家", "全新", "快速出貨", "預購", "下殺", "買一送一", "加購", "贈品", "好禮", "折價券",
    "折扣", "限量", "超值", "組合", "台灣", "原裝", "現折", "領券", "活動", "爆款", "推薦", "送",
    "贈", "official", "免費", "預購", "出清", "福利品",
]
ACCESSORY = ["保護殼", "保護套", "保護貼", "玻璃貼", "手機殼", "殼", "皮套", "收納", "充電線", "傳輸線",
             "替換", "耳塞", "耳套", "貼膜", "支架", "轉接", "配件", "掛繩", "清潔", "包膜", "濾網", "濾芯",
             "case", "cover", "滑鼠墊", "腕托", "鍵帽", "保護膜", "底座", "收納包", "副廠", "相容", "適用"]
UNITS = r"(gb|tb|mb|ml|mah|mm|cm|kg|hz|oz|l|g|w|v|吋|寸|入|片|顆|包|罐|瓶|件|組|代|抽|張|捲|公升|毫升|公克|公斤)"
SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + UNITS + r"(?![a-wyz])")  # 「90抽x10包」的 x 不算單位的一部分
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9\-./+]*[a-z0-9]|[a-z0-9]")
CJK_RE = re.compile(r"[一-鿿]+")
COLORS = ["黑", "白", "銀", "金色", "玫瑰金", "香檳金", "灰", "藍", "紅", "綠", "粉", "紫", "黃", "橘", "棕", "咖啡", "米色", "沙漠", "鈦",
          "black", "white", "silver", "gold", "gray", "grey", "blue", "red", "green", "pink", "purple"]
VARIANTS = {"plus", "pro", "max", "mini", "ultra", "lite", "hero", "se", "air", "neo", "fe", "x", "s", "e",
            "標準版", "豪華版", "旗艦版", "青春版", "輕量版",
            # 日用品的系列名稱：同品牌同規格，但厚度、觸感不同就是不同商品（例如五月花「厚棒」vs「新柔韌」）
            "厚棒", "加厚", "超厚", "柔韌", "舒敏", "超柔", "極柔", "柔膚", "輕柔", "細柔", "超吸", "無香", "抗菌",
            "濕式", "平版", "迷你", "加大", "加長", "兒童", "嬰兒", "成人", "低脂", "全脂", "無糖", "微糖"}
NOT_MODEL = re.compile(r"x\d+|\d+x\d*|\d+[a-z]{1,2}\d*x\d+")


# 商品種類：同品牌、同輸出（例如 100W）時，行動電源和充電線的名稱很像，要先分清楚是哪一種東西。
# A 類是「給別的東西用的配件」，只要出現就算主要種類（例如「耳機收納包」是收納包）；
# B 類是一般商品；C 類（線材）只有在沒有 B 類時才算主要種類（「行動電源 附充電線」還是行動電源）。
CATEGORIES = [
    # (種類, 等級, 關鍵字)
    ("case", "A", ["保護殼", "手機殼", "保護套", "皮套", "防摔殼", "case", "cover"]),
    ("protector", "A", ["保護貼", "玻璃貼", "保護膜", "螢幕貼", "鏡頭貼", "貼膜"]),
    ("strap", "A", ["錶帶", "腕帶", "掛繩", "手機繩", "strap"]),
    ("bag", "A", ["收納包", "收納盒", "收納袋", "保護包", "攜行包", "電腦包", "包包"]),
    ("keycap", "A", ["鍵帽", "keycap"]),
    ("mousepad", "A", ["滑鼠墊", "鼠墊", "mousepad", "mouse pad"]),
    ("tips", "A", ["耳塞套", "耳帽", "耳墊", "耳罩套", "替換耳塞"]),
    ("stand", "A", ["支架", "立架", "手機架", "車架", "stand", "holder"]),
    ("wireless_charger", "B", ["無線充電盤", "無線充電座", "無線充電器", "無線充電板"]),
    ("powerbank", "B", ["行動電源", "移動電源", "行充", "充電寶", "power bank", "powerbank"]),
    ("charger", "B", ["充電器", "充電頭", "快充頭", "豆腐頭", "電源供應器", "變壓器", "旅充", "車充", "charger"]),
    ("hub", "B", ["集線器", "擴充座", "擴展塢", "轉接器", "轉接頭", "讀卡機", "hub", "dock", "adapter"]),
    ("power_strip", "B", ["延長線", "電源線組", "插座"]),
    ("earphones", "B", ["耳機", "耳罩", "耳麥", "earbuds", "headphones", "headset", "earphones"]),
    ("speaker", "B", ["喇叭", "音響", "音箱", "speaker", "soundbar"]),
    ("mouse", "B", ["滑鼠", "mouse"]),
    ("keyboard", "B", ["鍵盤", "keyboard"]),
    ("phone", "B", ["手機", "smartphone"]),
    ("tablet", "B", ["平板", "tablet", "ipad"]),
    ("laptop", "B", ["筆電", "筆記型電腦", "notebook", "laptop", "macbook"]),
    ("monitor", "B", ["螢幕", "顯示器", "monitor"]),
    ("storage", "B", ["隨身碟", "記憶卡", "硬碟", "固態硬碟", "ssd", "sd卡"]),
    ("watch", "B", ["手錶", "智慧錶", "手環", "smartwatch"]),
    ("camera", "B", ["相機", "攝影機", "鏡頭", "camera", "webcam"]),
    ("cable", "C", ["充電線", "傳輸線", "快充線", "數據線", "資料線", "編織線", "連接線", "訊號線", "線材", "lightning線",
                    "type-c線", "usb線", "cable"]),
]
_CAT_WORDS = sorted(((w, c, lv) for c, lv, ws in CATEGORIES for w in ws), key=lambda x: -len(x[0]))
_FOR_RE = re.compile(r"(適用|相容|專用|for)\s*\S*")


def categories(s: str) -> dict:
    """找出標題裡的商品種類 {種類: 等級}。長的字先比，「滑鼠墊」不會被當成「滑鼠」。
    「適用 XXX」「for XXX」後面的字是說給誰用，不算這個商品的種類。"""
    n = _FOR_RE.sub(" ", norm(s))
    found = {}
    for w, c, lv in _CAT_WORDS:
        if w.isascii():
            hit = re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", n)
        else:
            hit = w in n
        if hit:
            found[c] = lv
            n = n.replace(w, " ")
    return found


def main_category(s: str):
    """主要種類：A 類 > B 類 > C 類。同一等級有好幾種時回傳全部（集合）。"""
    found = categories(s)
    for lv in "ABC":
        got = {c for c, l in found.items() if l == lv}
        if got:
            return got
    return set()


BRAND_ALIASES = {
    "logitech": "羅技", "sony": "索尼", "apple": "蘋果", "samsung": "三星", "asus": "華碩", "acer": "宏碁",
    "panasonic": "國際牌", "philips": "飛利浦", "dyson": "戴森", "xiaomi": "小米", "lenovo": "聯想",
    "hitachi": "日立", "sharp": "夏普", "toshiba": "東芝", "nintendo": "任天堂", "tefal": "特福",
}


def brand_forms(brand: str) -> set:
    """品牌的各種寫法：「Logitech G」→ {logitech g, logitech, 羅技}"""
    b = norm(brand)
    if not b:
        return set()
    forms = {b, b.split(" ")[0]}
    for en, zh in BRAND_ALIASES.items():
        if en in forms or zh in b:
            forms |= {en, zh}
    return {f for f in forms if len(f) >= 2}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[【】\[\]（）()「」『』<>《》|｜/\\,，、:：!！?？~～*★☆♥❤#＃+]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def model_codes(s: str) -> set:
    """含英文+數字、長度 ≥ 3 的字詞，例如 WH-1000XM5、A2084、RTX4060。去掉連字號比較。"""
    out = set()
    for t in LATIN_RE.findall(norm(s)):
        if (len(t) >= 3 and re.search(r"[a-z]", t) and re.search(r"\d", t)
                and not SPEC_RE.fullmatch(t) and not NOT_MODEL.fullmatch(t)):
            out.add(re.sub(r"[\-./]", "", t))
    return out


def specs(s: str) -> dict:
    d = {}
    raw = unicodedata.normalize("NFKC", s or "")
    n = norm(re.sub(r"(\d+)\s*\+\s*(\d+)(?=\s*[抽張片顆粒錠枚入])", lambda m: str(int(m.group(1)) + int(m.group(2))), raw))
    for v, u in SPEC_RE.findall(n):
        d.setdefault(u, set()).add(float(v))
    return d


def tokens(s: str) -> set:
    n = norm(s)
    for w in NOISE:
        n = n.replace(w, " ")
    toks = set(LATIN_RE.findall(n))
    for chunk in CJK_RE.findall(n):
        if len(chunk) == 1:
            toks.add(chunk)
        toks.update(chunk[i:i + 2] for i in range(len(chunk) - 1))
    return toks


def clean_name(s: str) -> str:
    n = norm(s)
    for w in NOISE:
        n = n.replace(w, " ")
    return re.sub(r"\s+", " ", n).strip()


def build_queries(product: dict) -> list:
    """回傳要拿去各網站搜尋的關鍵字（最精準的放前面）。"""
    name = product.get("name", "")
    forms = brand_forms(product.get("brand", ""))
    brand = norm(product.get("brand", "")).split(" ")[0] if product.get("brand") else ""
    codes = model_codes(name) | (model_codes(product.get("model", "")) if isinstance(product.get("model"), str) else set())
    qs = []
    if codes:
        # 用原本寫法（含連字號）的型號，搜尋結果比較準
        raw = [t for t in LATIN_RE.findall(norm(name + " " + str(product.get("model", ""))))
               if re.sub(r"[\-./]", "", t) in codes]
        best = max(raw, key=len) if raw else max(codes, key=len)
        q1 = f"{brand} {best}".strip() if brand and brand not in best else best
        # 型號搜尋也加上種類，同型號系列的配件（線、殼）比較不會排在前面
        mc = main_category(name)
        cw = [w for w, c, lv in _CAT_WORDS if c in mc and w in norm(name)]
        qs.append(f"{q1} {cw[0]}" if cw and cw[0] not in q1 else q1)
    if forms and not any(f in norm(name) for f in forms):
        name = f"{product.get('brand', '')} {name}"
    cleaned = clean_name(name)
    words = cleaned.split()
    short, total = [], 0
    for w in words:
        if total + len(w) > 30:
            break
        short.append(w)
        total += len(w)
    q2 = " ".join(short) or cleaned[:30]
    # 搜尋字被截短時，把商品種類（例如「行動電源」）補回去，免得搜到同品牌的其他東西
    cat_words = [w for w, c, lv in _CAT_WORDS if c in main_category(name) and w in cleaned]
    if cat_words and cat_words[0] not in q2:
        q2 = f"{q2} {cat_words[0]}"
    if q2 and q2 not in qs:
        qs.append(q2)
    q3 = " ".join(words[:4])
    if len(words) > 4 and q3 not in qs:
        qs.append(q3)
    return qs[:3]


def score(orig: dict, cand_title: str, cand_price=None) -> tuple[float, str]:
    """回傳 (0~1 的相似分數, 說明)。"""
    o_name = orig.get("name", "")
    notes = []
    a, b = tokens(o_name), tokens(cand_title)
    if not a or not b:
        return 0.0, ""
    coverage = len(a & b) / len(a)
    ratio = SequenceMatcher(None, clean_name(o_name), clean_name(cand_title)).ratio()
    s = 0.7 * coverage + 0.3 * ratio
    if len(a) < 3:  # 原商品名稱太短（只有幾個字），比對結果不可靠
        s *= 0.5

    oc = model_codes(o_name) | (model_codes(orig.get("model", "")) if isinstance(orig.get("model"), str) else set())
    cc = model_codes(cand_title)
    model_hit = bool(oc & cc)
    if oc:
        if model_hit:
            s = min(1.0, s + 0.35)
        elif cc:
            s *= 0.55
            notes.append(t("n_model"))

    on, cn = norm(o_name), norm(cand_title)
    forms = brand_forms(orig.get("brand", "")) or brand_forms(
        clean_name(o_name).split(" ")[0] if " " in clean_name(o_name) else "")
    if forms and not model_hit and not any(f in cn for f in forms):
        s *= 0.6
        notes.append(t("n_brand"))

    o_col = {c for c in COLORS if c in on}
    c_col = {c for c in COLORS if c in cn}
    o_col.discard("鈦"); c_col.discard("鈦")
    if o_col and c_col and not (o_col & c_col):
        s *= 0.8
        notes.append(t("n_color"))

    ov = {t for t in LATIN_RE.findall(on) if t in VARIANTS} | {w for w in VARIANTS if not w.isascii() and w in on}
    cv = {t for t in LATIN_RE.findall(cn) if t in VARIANTS} | {w for w in VARIANTS if not w.isascii() and w in cn}
    if ov != cv and (ov | cv) - {"x", "s", "e"}:
        s *= 0.75
        notes.append(t("n_version"))

    os_, cs = specs(o_name), specs(cand_title)
    diff = [u for u in os_ if u in cs and not (os_[u] & cs[u])]
    if diff:
        s *= 0.6
        notes.append(t("n_spec", s="、".join(
            f"{'/'.join(f'{v:g}' for v in sorted(cs[u]))}{u}" for u in diff)))

    o_cat, c_cat = main_category(o_name), main_category(cand_title)
    cat_diff = bool(o_cat and c_cat and not (o_cat & c_cat))
    if cat_diff:
        # 種類不同（例如行動電源 vs 充電線），名稱再像、型號再像都不是同一個商品
        s *= 0.3
        notes.append(t("n_category"))

    acc = [w for w in ACCESSORY if w in cn and w not in on]
    # 兩邊是同一種商品時（例如都是行動電源），標題裡的「附充電線」只是贈品，不算配件
    if acc and not cat_diff and not (o_cat & c_cat):
        s *= 0.3
        notes.append(t("n_accessory"))

    op = orig.get("price")
    if op and cand_price and cand_price < op * 0.3:
        s *= 0.5
        notes.append(t("n_price"))
    return round(s, 3), "; ".join(notes)
