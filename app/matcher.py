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
SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + UNITS + r"(?![a-z])")
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9\-./+]*[a-z0-9]|[a-z0-9]")
CJK_RE = re.compile(r"[一-鿿]+")
COLORS = ["黑", "白", "銀", "金色", "玫瑰金", "香檳金", "灰", "藍", "紅", "綠", "粉", "紫", "黃", "橘", "棕", "咖啡", "米色", "沙漠", "鈦",
          "black", "white", "silver", "gold", "gray", "grey", "blue", "red", "green", "pink", "purple"]
VARIANTS = {"plus", "pro", "max", "mini", "ultra", "lite", "hero", "se", "air", "neo", "fe", "x", "s", "e",
            "標準版", "豪華版", "旗艦版", "青春版", "輕量版"}
NOT_MODEL = re.compile(r"x\d+|\d+x\d*|\d+[a-z]{1,2}\d*x\d+")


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
    for v, u in SPEC_RE.findall(norm(s)):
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
        qs.append(f"{brand} {best}".strip() if brand and brand not in best else best)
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

    acc = [w for w in ACCESSORY if w in cn and w not in on]
    if acc:
        s *= 0.3
        notes.append(t("n_accessory"))

    op = orig.get("price")
    if op and cand_price and cand_price < op * 0.3:
        s *= 0.5
        notes.append(t("n_price"))
    return round(s, 3), "; ".join(notes)
