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
UNITS = r"(gb|tb|mb|ml|mah|mm|cm|kg|hz|oz|l|g|w|v|吋|寸|入|片|顆|包|罐|瓶|盒|袋|件|組|代|抽|頁|張|捲|公升|毫升|公克|公斤)"
SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*" + UNITS + r"(?![a-wyz])")  # 「90抽x10包」的 x 不算單位的一部分
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9\-./+]*[a-z0-9]|[a-z0-9]")
CJK_RE = re.compile(r"[一-鿿]+")
COLORS = ["黑", "白", "銀", "金色", "玫瑰金", "香檳金", "灰", "藍", "紅", "綠", "粉", "紫", "黃", "橘", "棕", "咖啡", "米色", "沙漠", "鈦", "卡其", "駝色", "杏色", "奶茶色", "酒紅", "軍綠", "墨綠",
          "black", "white", "silver", "gold", "gray", "grey", "blue", "red", "green", "pink", "purple"]
VARIANTS = {"plus", "pro", "max", "mini", "ultra", "lite", "hero", "se", "air", "neo", "fe", "x", "s", "e",
            "標準版", "豪華版", "旗艦版", "青春版", "輕量版",
            # 日用品的系列名稱：同品牌同規格，但厚度、觸感不同就是不同商品（例如五月花「厚棒」vs「新柔韌」）
            "厚棒", "加厚", "超厚", "柔韌", "舒敏", "超柔", "極柔", "柔膚", "輕柔", "細柔", "超吸", "無香", "抗菌",
            "濕式", "平版", "迷你", "加大", "加長", "兒童", "嬰兒", "成人", "低脂", "全脂", "無糖", "微糖"}
NOT_MODEL = re.compile(r"x\d+|\d+x\d*|[\d.]+[a-z]{1,3}\d*[x*]\d+[a-z入包盒瓶罐]*"
                       # 介面、標準不是型號（USB3.2、Gen1、WiFi6、藍牙5.0、DDR4、PD3.0、4K、5G）
                       r"|[\d.]+(ms|hz|mhz|ghz|fps|nits?|dpi|ppi|db|rpm|bit|mbps|gbps|cd)|(\d+[gt]b?)+|r\d+n|[\d.\-/]+(ml|mm|cm|g|kg|w|mah|l|gb|入)?|usb\d.*|gen\d.*|wi-?fi\d.*|bt\d.*|ddr\d.*|pd\d(\.\d)?|pd\d{2,3}w|qc\d.*|hdmi\d.*|dp\d.*|\d+k|\d+g|uhs-?\d.*|v\d+|u\d|a\d|c\d+"
                       # 衣服尺碼範圍（M-4L、S-XL、XS-2XL）不是型號
                       r"|(?:\d?x{0,3}[sml]|\dl)[-~](?:\d?x{0,3}[sml]|\dl)")


# 商品種類：同品牌、同輸出（例如 100W）時，行動電源和充電線的名稱很像，要先分清楚是哪一種東西。
# A 類是「給別的東西用的配件」，只要出現就算主要種類（例如「耳機收納包」是收納包）；
# B 類是一般商品；C 類（線材）只有在沒有 B 類時才算主要種類（「行動電源 附充電線」還是行動電源）。
CATEGORIES = [
    # (種類, 等級, 關鍵字)
    ("case", "A", ["保護殼", "手機殼", "保護套", "皮套", "防摔殼", "case", "cover"]),
    ("protector", "A", ["保護貼", "玻璃貼", "保護膜", "螢幕貼", "鏡頭貼", "貼膜"]),
    ("kitchen_tool", "A", ["打蛋器", "攪拌器", "攪拌棒", "攪拌機", "打蛋機"]),
    ("screen_filter", "A", ["螢幕護目鏡", "護目鏡", "防窺片", "防窺膜", "抗藍光片", "濾藍光片"]),
    ("strap", "A", ["錶帶", "腕帶", "掛繩", "手機繩", "strap"]),
    ("bag", "A", ["收納包", "收納盒", "收納袋", "保護包", "攜行包", "電腦包", "包包"]),
    ("keycap", "A", ["鍵帽", "keycap"]),
    ("cardreader", "A", ["讀卡機", "讀卡器", "card reader", "cardreader"]),
    ("mousepad", "A", ["滑鼠墊", "鼠墊", "mousepad", "mouse pad"]),
    ("tips", "A", ["耳塞套", "耳帽", "耳墊", "耳罩套", "替換耳塞"]),
    ("stand", "A", ["支架", "立架", "手機架", "車架", "stand", "holder"]),
    ("wireless_charger", "B", ["無線充電盤", "無線充電座", "無線充電器", "無線充電板"]),
    ("powerbank", "B", ["行動電源", "移動電源", "行充", "充電寶", "power bank", "powerbank"]),
    ("charger", "B", ["充電器", "充電頭", "快充頭", "豆腐頭", "電源供應器", "變壓器", "旅充", "車充", "charger"]),
    ("hub", "B", ["集線器", "擴充座", "擴展塢", "轉接器", "轉接頭", "hub", "dock", "adapter"]),
    ("power_strip", "B", ["延長線", "電源線組", "插座"]),
    ("earphones", "B", ["耳機", "耳罩", "耳麥", "earbuds", "headphones", "headset", "earphones"]),
    ("speaker", "B", ["喇叭", "音響", "音箱", "speaker", "soundbar"]),
    ("mouse", "B", ["滑鼠", "mouse"]),
    ("keyboard", "B", ["鍵盤", "keyboard"]),
    ("phone", "B", ["手機", "smartphone"]),
    ("tablet", "B", ["平板", "tablet", "ipad"]),
    ("laptop", "B", ["筆電", "筆記型電腦", "laptop", "macbook"]),
    ("monitor", "B", ["螢幕", "顯示器", "monitor"]),
    ("storage", "B", ["隨身碟", "記憶卡", "硬碟", "固態硬碟", "ssd", "sd卡", "usb flash", "flash drive"]),
    ("watch", "B", ["手錶", "智慧錶", "手環", "smartwatch"]),
    ("camera", "B", ["相機", "攝影機", "鏡頭", "camera", "webcam"]),
    # 文具
    ("pen", "B", ["中性筆", "原子筆", "鋼珠筆", "擦擦筆", "鋼筆", "自動鉛筆", "鉛筆", "螢光筆", "麥克筆", "簽字筆", "彩色筆", "白板筆"]),
    ("refill", "A", ["筆芯", "替芯", "補充芯", "墨水管"]),
    ("pencil_case", "A", ["筆袋", "鉛筆盒", "文具盒", "筆盒"]),
    ("bag", "A", ["後背包", "雙肩包", "書包", "電腦包", "筆電包", "通勤包", "側背包", "托特包"]),
    ("calculator", "B", ["工程型計算機", "工程計算機", "計算機"]),
    ("desk_lamp", "B", ["檯燈", "台燈", "桌燈", "臺燈"]),
    ("notebook_paper", "B", ["筆記本", "筆記簿", "活頁紙", "活頁本", "便利貼", "便條紙", "記事本"]),
    ("eraser", "B", ["橡皮擦", "修正帶", "修正液", "立可帶"]),
    ("stationery", "B", ["剪刀", "膠帶", "口紅膠", "膠水", "釘書機", "尺", "筆袋", "鉛筆盒", "資料夾", "文件夾"]),
    # 服飾
    ("top", "B", ["t恤", "短t", "長t", "上衣", "襯衫", "polo衫", "背心", "帽t", "大學t", "衛衣", "毛衣", "針織衫"]),
    ("outer", "B", ["外套", "夾克", "風衣", "羽絨衣", "大衣", "背心外套"]),
    ("bottom", "B", ["牛仔褲", "長褲", "短褲", "褲子", "休閒褲", "運動褲", "西裝褲", "工作褲", "內搭褲", "裙子", "長裙", "短裙", "褲裙"]),
    ("dress", "B", ["洋裝", "連身裙", "連身褲"]),
    ("underwear", "B", ["內褲", "內衣", "胸罩", "發熱衣", "衛生衣"]),
    ("socks", "B", ["襪子", "短襪", "長襪", "船襪", "褲襪"]),
    ("shoes", "B", ["球鞋", "運動鞋", "休閒鞋", "皮鞋", "拖鞋", "涼鞋", "靴子", "帆布鞋", "跑鞋", "慢跑鞋"]),
    ("hat", "B", ["帽子", "棒球帽", "漁夫帽", "毛帽", "老帽", "鴨舌帽"]),
    ("jewelry", "B", ["項鍊", "項鏈", "手鍊", "手鏈", "耳環", "耳針", "耳夾", "戒指", "手環", "腳鍊"]),
    ("nail_tool", "A", ["指甲銼", "磨甲片", "磨甲器", "指甲剪", "指甲刀", "甲面拋光"]),
    ("nail", "B", ["美甲貼片", "美甲貼", "穿戴甲", "指甲貼", "美甲片", "甲片"]),
    # 日用品
    ("bottle", "B", ["保溫瓶", "保溫杯", "保溫壺", "保冷壺", "燜燒罐", "水壺", "水瓶", "隨行杯", "保冰杯"]),
    # 咖啡：咖啡豆、濾掛、膠囊、即溶是不同的東西
    ("coffee_beans", "B", ["咖啡豆", "咖啡粉"]),
    ("drip_coffee", "B", ["濾掛式咖啡", "濾掛咖啡", "耳掛咖啡", "掛耳咖啡", "濾掛式", "濾掛"]),
    ("coffee_capsule", "B", ["咖啡膠囊", "膠囊咖啡"]),
    ("instant_coffee", "B", ["即溶咖啡", "三合一咖啡", "二合一咖啡"]),
    # 刀具：三德刀、菜切刀、水果刀是不同的刀；只寫「菜刀」「廚刀」的是 C 類（有寫哪一種刀時以那個為準）
    ("santoku", "B", ["三德廚刀", "三德刀", "三德"]),
    ("nakiri", "B", ["菜切廚刀", "菜切刀", "菜切"]),
    ("chef_knife", "B", ["主廚刀", "牛刀", "廚師刀"]),
    ("fruit_knife", "B", ["水果刀", "蔬果刀", "削皮刀"]),
    ("bread_knife", "B", ["麵包刀"]),
    ("cleaver", "B", ["中式菜刀", "中華菜刀", "中華刀", "剁刀", "骨刀", "片刀", "文武刀"]),
    ("knife_set", "B", ["刀具組", "刀組", "刀具套組"]),
    ("knife", "C", ["菜刀", "廚刀", "料理刀", "萬用刀"]),
    ("toothbrush_head", "A", ["刷頭", "替換刷頭"]),
    ("toothbrush_holder", "A", ["電動牙刷架", "牙刷架", "牙刷座", "牙刷收納", "牙刷消毒"]),
    ("toothbrush", "B", ["電動牙刷", "音波牙刷", "聲波牙刷", "牙刷"]),
    ("toothpaste", "B", ["牙膏"]),
    ("detergent", "B", ["洗衣精", "洗衣液", "洗衣凝露", "濃縮洗衣精"]),
    ("laundry_powder", "B", ["洗衣粉", "洗衣皂粉", "皂粉", "粉體"]),
    ("laundry_pod", "B", ["洗衣球", "洗衣膠囊", "洗衣凝珠"]),
    ("softener", "B", ["柔軟精", "衣物柔軟"]),
    ("dish_soap", "B", ["洗碗精", "洗潔精"]),
    ("shampoo", "B", ["洗髮精", "洗髮乳", "潤髮乳", "護髮乳"]),
    ("body_wash", "B", ["沐浴乳", "沐浴露", "沐浴精"]),
    ("tissue", "B", ["衛生紙", "面紙", "抽取式", "廚房紙巾", "濕紙巾"]),
    # 食物
    ("noodles", "B", ["泡麵", "速食麵", "杯麵", "碗麵", "拉麵", "乾麵", "麻醬麵", "拌麵", "意麵", "烏龍麵", "冬粉", "米粉",
                      "麵線", "義大利麵", "刀削麵", "關廟麵"]),
    ("rice", "B", ["越光米", "白米", "糙米", "胚芽米", "壽司米", "香米", "蓬萊米", "有機米", "台梗", "長秈米", "紫米", "黑米"]),
    ("milk", "B", ["保久乳", "鮮乳", "鮮奶", "牛乳", "牛奶", "調味乳", "優酪乳", "豆漿", "燕麥奶"]),
    ("milk_powder", "B", ["奶粉"]),
    ("chips", "B", ["洋芋片", "薯片", "玉米片", "蝦味先", "餅乾", "米果", "爆米花", "仙貝"]),
    ("tea_leaves", "B", ["烏龍茶葉", "茶葉", "茶包", "高山茶", "包種茶", "鐵觀音", "東方美人", "金萱茶", "茶禮"]),
    ("tea_drink", "B", ["茶飲", "瓶裝茶", "飲料"]),
    ("nuts", "B", ["綜合堅果", "堅果", "杏仁果", "腰果", "核桃", "夏威夷豆", "開心果", "纖果", "花生"]),
    ("canned", "B", ["罐頭", "紅燒鰻", "鮪魚罐", "肉醬罐", "肉燥罐", "花瓜", "麵筋罐"]),
    ("chocolate", "B", ["巧克力", "杜拜巧克力", "杜拜開心果巧克力", "開心果巧克力"]),
    # 家電：同品牌的吹風機和電風扇不是同一種東西
    ("hairdryer", "B", ["吹風機", "負離子吹風機"]),
    ("fan", "B", ["電風扇", "循環扇", "立扇", "吊扇"]),
    ("neck_fan", "B", ["掛脖風扇", "頸掛風扇", "掛頸風扇", "圍脖風扇", "neck fan"]),
    ("massage_gun", "B", ["筋膜槍", "按摩槍"]),
    ("vacuum", "B", ["吸塵器", "掃地機"]),
    ("air", "B", ["空氣清淨機", "除濕機", "加濕器", "清淨機"]),
    ("coffee_machine", "B", ["膠囊咖啡機", "義式咖啡機", "美式咖啡機", "咖啡機", "磨豆機"]),
    ("kitchen", "B", ["電鍋", "氣炸鍋", "微波爐", "烤箱", "電子鍋", "果汁機", "快煮壺", "熱水瓶"]),
    ("plunger", "B", ["馬桶塞", "通馬桶器", "疏通器"]),
    ("toilet_brush", "B", ["馬桶刷"]),
    ("cable", "C", ["充電線", "傳輸線", "快充線", "數據線", "資料線", "編織線", "連接線", "訊號線", "線材", "lightning線",
                    "type-c線", "usb線", "cable"]),
]
_CAT_WORDS = sorted(((w, c, lv) for c, lv, ws in CATEGORIES for w in ws), key=lambda x: -len(x[0]))
_FOR_RE = re.compile(r"(適用|相容|專用|for)\s*\S*")


def categories(s: str) -> dict:
    """找出標題裡的商品種類 {種類: 等級}。長的字先比，「滑鼠墊」不會被當成「滑鼠」。
    「適用 XXX」「for XXX」後面的字是說給誰用，不算這個商品的種類。"""
    n = _FOR_RE.sub(" ", norm(s))
    # 「自動鉛筆(0.5mm筆芯)」的筆芯是在說規格；「自動鉛筆筆芯」才是筆芯
    if re.search(r"(?:筆|pen|pencil)", n) and not re.search(r"(?:筆|鉛筆)\s*(?:用)?\s*(?:筆芯|替芯|補充芯)", n):
        n = re.sub(r"[\d.]+\s*mm\s*筆芯|筆芯\s*[\d.]+\s*mm", " ", n)
    found = {}
    for w, c, lv in _CAT_WORDS:
        if w.isascii():
            hit = re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", n)
        else:
            hit = w in n
        if hit:
            found[c] = lv
            n = n.replace(w, "\x00" + c + "\x00")
    # 「開心果巧克力」「草莓牛奶」：兩個種類字連在一起時，後面那個才是商品，前面的是口味
    for a_, b_ in re.findall(r"\x00(\w+?)\x00\x00(\w+?)\x00", n):
        if a_ != b_ and a_ in found and n.count("\x00" + a_ + "\x00") == 1 and found[a_] == found.get(b_):
            del found[a_]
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
    "sandisk": "晟碟", "kingston": "金士頓", "adata": "威剛", "transcend": "創見", "msi": "微星", "huawei": "華為",
    "anker": "安克", "baseus": "倍思", "ugreen": "綠聯", "razer": "雷蛇", "zojirushi": "象印", "tiger": "虎牌",
    "thermos": "膳魔師", "nike": "耐吉", "adidas": "愛迪達", "muji": "無印良品", "pilot": "百樂", "zebra": "斑馬",
    "pentel": "飛龍", "tombow": "蜻蜓", "kokuyo": "國譽", "kleenex": "舒潔",
    "starbucks": "星巴克", "louisa": "路易莎", "nespresso": "雀巢", "nescafe": "雀巢", "mr.brown": "伯朗",
    "zwilling": "雙人牌", "wmf": "福騰寶", "kai": "貝印", "global": "具良治", "delonghi": "迪朗奇", "aoc": "艾德蒙",
    "viewsonic": "優派", "benq": "明基", "gigabyte": "技嘉",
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
    s = unicodedata.normalize("NFKC", s or "").lower().replace("銹", "鏽")
    s = re.sub(r"[【】\[\]（）()「」『』<>《》〔〕〈〉|｜/\\,，、:：!！?？~～*★☆♥❤#＃+]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def model_codes(s: str) -> set:
    """含英文+數字、長度 ≥ 3 的字詞，例如 WH-1000XM5、A2084、RTX4060。去掉連字號比較。"""
    out = set()
    # 標題最前面【…】裡的英數字多半是賣場名稱（例如【MR3C】），不是型號
    s = re.sub(r"^\s*(?:[【\[][^】\]]{1,24}[】\]]\s*)+", " ", unicodedata.normalize("NFKC", s or ""))
    for t in LATIN_RE.findall(norm(s)):
        if (len(t) >= 3 and re.search(r"[a-z]", t) and re.search(r"\d", t)
                and not SPEC_RE.fullmatch(t) and not NOT_MODEL.fullmatch(t)):
            out.add(re.sub(r"[\-./]", "", t))
    return out


def _fmt_spec(v, u):
    """2048gb → 2TB、1500ml → 1.5L，給人看的寫法"""
    if u == "gb" and v >= 1024:
        return f"{v / 1024:g}TB"
    if u == "ml" and v >= 1000:
        return f"{v / 1000:g}L"
    if u == "g" and v >= 1000:
        return f"{v / 1000:g}kg"
    return f"{v:g}{u.upper() if u in ('gb', 'mb', 'tb') else u}"


_SIZE_RANGE = re.compile(r"(?<![a-z0-9])(?:\d?x{0,3}[sml]|\dl)\s*[-~]\s*(?:\d?x{0,3}[sml]|\dl)(?![a-z0-9])")


def specs(s: str) -> dict:
    d = {}
    raw = unicodedata.normalize("NFKC", s or "")
    n = norm(re.sub(r"(\d+)\s*\+\s*(\d+)(?=\s*[抽張片顆粒錠枚入])", lambda m: str(int(m.group(1)) + int(m.group(2))), raw))
    n = _SIZE_RANGE.sub(" ", n)  # 衣服尺碼範圍「M-4L」的 4L 不是 4 公升
    for v, u in SPEC_RE.findall(n):
        d.setdefault(u, set()).add(float(v))
    # 「麻醬麵*16/箱」「三入組」「兩罐」：中文、星號寫的數量
    for v in re.findall(r"(?<=[\u4e00-\u9fff])\s*[*x×]\s*(\d{1,3})(?![\d.])"
                        r"(?!\s*(?:mg|kg|g|ml|l|cc|公克|公斤|毫升|公升|克))", raw.lower()):
        if int(v) > 1:
            d.setdefault("入", set()).add(float(v))
    zh = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十二": 12}
    for w in re.findall(r"(十二|[一二兩三四五六七八九十])\s*(?:入|包|罐|瓶|盒|袋)組?", n):
        if zh[w] > 1:
            d.setdefault("入", set()).add(float(zh[w]))
    # 「1.6kgx6」「500ml*24」的 x6 是幾入（箱購 6 包 vs 3 包不是同一個商品）
    for v in re.findall(r"(?:kg|g|ml|l|公升|毫升|公克|公斤|抽|片|張|顆|包|袋|盒|罐|瓶)\s*[x*×]\s*(\d{1,3})(?!\d)", n + " " + raw.lower()):
        d.setdefault("入", set()).add(float(v))
    cats = categories(s)
    # 螢幕：「27型」是 27 吋；只寫「144」是 144Hz（賣家的默契省略）
    if "monitor" in cats or "tv" in cats:
        for v in re.findall(r"(?<![\d.])(\d{2}(?:\.\d)?)\s*(?:型|inch|\")", n):
            d.setdefault("吋", set()).add(float(v))
        if "hz" not in d:
            hz = {float(v) for v in re.findall(r"(?<![\d.])(\d{2,3})(?![\d.]|\s*(?:吋|寸|型|cm|mm|w|元|%|hz|ms))", n)
                  if int(v) in MONITOR_HZ and int(v) not in d.get("吋", set())}
            if hz:
                d["hz"] = hz
    # 行動電源只寫「10000」沒寫 mAh
    if "mah" not in d and "powerbank" in cats:
        caps = {float(v) for v in re.findall(r"(?<![\d.])(\d{4,5})(?![\d.]|\s*(?:w|元|mah|ma\b))", n) if 2000 <= int(v) <= 50000}
        if caps:
            d["mah"] = caps
    # 儲存裝置的「64G」是 64GB，不是 64 公克
    if "g" in d and (d.keys() & {"gb", "tb"} or categories(s).keys() & {"storage", "phone", "tablet", "laptop"}):
        caps = {v for v in d["g"] if v >= 1 and (int(v) & (int(v) - 1)) == 0 and v == int(v)}
        if caps:
            d.setdefault("gb", set()).update(caps)
            d["g"] -= caps
            if not d["g"]:
                del d["g"]
    # 換成同一種單位比較（2TB = 2048GB、1.5L = 1500ml、1kg = 1000g）
    for u, base, k in (("tb", "gb", 1024), ("l", "ml", 1000), ("公升", "ml", 1000), ("毫升", "ml", 1),
                       ("kg", "g", 1000), ("公斤", "g", 1000), ("公克", "g", 1)):
        if u in d:
            d.setdefault(base, set()).update(v * k for v in d.pop(u))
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


# ---------- 屬性：材質、款式、性別（沒有品牌時靠這些找相同的東西）----------
MATERIALS = ["純棉", "棉麻", "亞麻", "羊毛", "羊絨", "喀什米爾", "聚酯", "尼龍", "萊卡", "天絲", "莫代爾", "牛仔", "丹寧",
             "燈芯絨", "真皮", "皮革", "pu皮", "絲綢", "雪紡", "刷毛", "搖粒絨", "羽絨", "法蘭絨", "針織", "網眼",
             "不鏽鋼", "鋁合金", "陶瓷", "玻璃", "矽膠", "塑膠", "木質", "實木", "竹製", "竹纖維", "竹炭",
             "大馬士革鋼", "鉬釩鋼", "高碳鋼", "碳鋼", "粉末鋼", "鈦合金"]
# 同一組裡的字互相衝突（素面 vs 條紋、長袖 vs 短袖），不同組不衝突
STYLE_GROUPS = [
    ["素面", "素色", "條紋", "格紋", "印花", "圖案", "刺繡", "迷彩", "碎花", "點點", "字母", "卡通"],
    ["長袖", "短袖", "無袖", "七分袖", "五分袖"],
    ["圓領", "v領", "高領", "立領", "翻領", "方領", "一字領"],
    ["直筒", "寬褲", "窄管", "錐形", "喇叭", "修身", "寬鬆", "oversize", "落肩"],
    ["連帽", "無帽"],
    ["人字拖", "洞洞鞋", "鯊魚拖", "一字拖"],
]
_GENDER_M = re.compile(r"男(?!女)(款|裝|生|士|性|用|版|童)?")
_GENDER_F = re.compile(r"(?<!男)女(款|裝|生|士|性|用|版|童)?")
_UNISEX = re.compile(r"男女|中性(?!筆)|unisex|情侶")
NO_BRAND = re.compile(r"無品牌|no ?brand|mit|台灣製|台灣製造|自有品牌|副廠|通用")
# 「容量」類的單位：同品牌同種類只差這些，就是同一款的不同容量
CAPACITY_UNITS = ["gb", "tb", "mb", "mah", "ml", "毫升", "l", "公升", "g", "公克", "kg", "公斤", "oz",
                  "抽", "入", "片", "顆", "包", "罐", "瓶", "盒", "袋", "張", "捲", "頁"]
SPEC_PRIORITY = ["tb", "gb", "mah", "w", "吋", "寸", "ml", "毫升", "l", "公升", "kg", "公斤", "g", "公克", "mm", "cm",
                 "抽", "入", "片", "顆", "包", "罐", "瓶", "件", "組"]


GENERIC_LATIN = {"usb", "type", "typec", "led", "lcd", "wifi", "pd", "qc", "otg", "ssd", "hdmi", "mm", "cm", "pro",
                 "max", "mini", "plus", "ins", "diy", "mit", "pchome", "type-c", "micro", "lightning", "mah", "gb",
                 "tb", "set", "pcs", "new", "hot", "the", "and", "for", "with"}
CLOTHING = {"top", "outer", "bottom", "dress", "underwear", "socks", "shoes", "hat"}


CONDITION_RE = re.compile(r"福利品|福利機|展示品|展示機|二手|中古|拆封|整新|九成新|九五成新|近全新|庫存品|瑕疵")


def article_codes(s: str) -> set:
    """鞋子、衣服的數字貨號：「31015219」「310152-01」→ {"31015219", "31015201"}"""
    n = unicodedata.normalize("NFKC", s or "")
    return {a + b for a, b in re.findall(r"(?<![\d#.\-])(\d{6})[-\s]?(\d{2,3})(?![\d.]|\s*(?:元|cm|mm|g|ml))", n)}


def styles(s: str) -> list:
    """每一組款式字裡找到的字（例如 [{"素面"}, {"短袖"}, set(), ...]）"""
    n = norm(s).replace("夾腳拖", "人字拖")
    return [{w for w in g if w in n} for g in STYLE_GROUPS]


# ---------- 各種商品大家在意的地方（螢幕、咖啡豆、刀具）----------
MONITOR_HZ = {60, 75, 100, 120, 144, 160, 165, 170, 175, 180, 200, 240, 280, 360, 480, 500, 540}


def resolution(s: str) -> str:
    """螢幕解析度：hd / fhd / qhd（2K）/ uhd（4K）/ 5k / 8k"""
    n = norm(s).replace(" ", "")
    for key, pat in (("8k", r"8k|4320p"), ("5k", r"5k(?!m)"), ("uhd", r"4k|uhd|2160p|3840x2160"),
                     ("qhd", r"2k|qhd|1440p|2560x1440|3440x1440"), ("fhd", r"fhd|fullhd|1080p|1920x1080"),
                     ("hd", r"(?<![a-z])hd(?![a-z])|720p")):
        if re.search(pat, n):
            return key
    return ""


RES_NAMES = {"hd": "HD", "fhd": "FHD", "qhd": "2K", "uhd": "4K", "5k": "5K", "8k": "8K"}
ORIGINS = ["衣索比亞", "耶加雪菲", "西達摩", "古吉", "哥倫比亞", "巴西", "瓜地馬拉", "肯亞", "曼特寧", "蘇門答臘", "印尼",
           "牙買加", "藍山", "哥斯大黎加", "巴拿馬", "薩爾瓦多", "宏都拉斯", "尼加拉瓜", "秘魯", "盧安達", "蒲隆地",
           "葉門", "夏威夷", "可娜", "雲南", "阿里山", "日本", "德國", "瑞士", "法國", "義大利", "台灣", "美國", "韓國",
           "中國", "越南", "泰國", "西班牙", "英國"]
ROASTS = [("light", ["極淺焙", "淺焙", "淺烘", "淺度烘焙", "淺烘焙"]), ("medium_light", ["中淺焙", "中淺烘"]),
          ("medium_dark", ["中深焙", "中深烘"]), ("medium", ["中焙", "中烘", "中度烘焙", "中烘焙"]),
          ("dark", ["深焙", "深烘", "重焙", "重烘", "深度烘焙", "深烘焙"])]
FLAVORS = ["花香", "果香", "橙香", "柑橘香", "莓果", "柑橘", "檸檬", "蜜桃", "熱帶水果", "堅果", "巧克力", "可可", "焦糖", "蜂蜜", "黑糖",
           "酒香", "茶感", "奶油", "香料", "煙燻", "甜感", "低酸", "高酸", "醇厚"]
COFFEE = {"coffee_beans", "drip_coffee", "coffee_capsule", "instant_coffee"}
KNIVES = {"santoku", "nakiri", "chef_knife", "fruit_knife", "bread_knife", "cleaver", "knife_set", "knife"}
# 搜尋時不加的字：刀具的系列名（濃州正宗作、孫六作、XX續作）對找同類商品沒有幫助
SEARCH_NOISE = re.compile(r"[\u4e00-\u9fff]{0,3}(?:正宗作|正宗|孫六作|續作)")


def origins(s: str) -> set:
    n = norm(s)
    found = {o for o in ORIGINS if o in n}
    if "耶加雪菲" in found or "西達摩" in found or "古吉" in found:
        found.add("衣索比亞")
    if "曼特寧" in found or "蘇門答臘" in found:
        found.add("印尼")
    if "藍山" in found:
        found.add("牙買加")
    return found


def roast(s: str) -> str:
    n = norm(s)
    return next((k for k, ws in ROASTS if any(w in n for w in ws)), "")


COUNT_KEYS = {"入", "包", "罐", "瓶", "盒", "袋"}
RICE_VARIETIES = ["越光", "長秈", "香米", "糙米", "胚芽", "壽司", "蓬萊", "台稉", "台梗", "紫米", "黑米", "糯米", "在來"]


def rice_variety(s: str) -> set:
    n = norm(s)
    return {w for w in RICE_VARIETIES if w in n}


FOOD = {"noodles", "rice", "milk", "milk_powder", "chips", "tea_leaves", "tea_drink", "nuts", "canned", "chocolate",
        "coffee_beans", "drip_coffee", "coffee_capsule", "instant_coffee"}
FOOD_FLAVORS = sorted(["原味", "香辣", "麻辣", "辣味", "微辣", "小辣", "大辣", "勁辣", "豆豉", "豆鼓", "海苔鹽", "海苔", "鹽味",
                       "唐辛子", "起司", "起士", "巧克力", "草莓", "香草", "抹茶", "咖哩", "沙茶", "蒜味", "蒜香", "蔥燒",
                       "蔥油", "黑胡椒", "椒鹽", "燒烤", "烤肉", "番茄", "檸檬", "蜂蜜", "黑糖", "紅豆", "芝麻", "香菇",
                       "牛肉", "豬肉", "雞肉", "鮮蝦", "海鮮", "蚵仔", "炸醬", "榨菜", "酸菜", "藤椒", "椒麻", "無調味",
                       "低糖", "高鈣", "米漿", "麥芽", "咖啡", "果汁", "蘋果", "芒果", "香蕉", "鳳梨", "葡萄", "水蜜桃",
                       "柚子", "梅子", "鹹蛋黃", "煙燻", "照燒", "蜂蜜芥末", "酸辣"], key=len, reverse=True)


def food_flavors(s: str) -> set:
    n = norm(s)
    found = set()
    for f in FOOD_FLAVORS:
        if f in n:
            found.add(f)
            n = n.replace(f, " ")
    return found


# 不能拆開搜尋的詞（「咖啡機」不能只搜「咖啡」，「馬桶塞」不能只搜「馬桶」）
COMPOUNDS = sorted({w for _c, _lv, ws in CATEGORIES for w in ws if not w.isascii() and len(w) >= 3} |
                   {"手機支架", "咖啡機", "咖啡豆", "馬桶塞", "馬桶刷", "牙刷架", "電動牙刷", "行動電源"}, key=len, reverse=True)


def fix_compounds(q: str, name: str) -> str:
    """搜尋字裡的詞如果是標題中某個複合詞的一部分（例如「咖啡」之於「咖啡機」），換成完整的詞。"""
    n = norm(name)
    words = q.split()
    out = []
    for w in words:
        full = next((c for c in COMPOUNDS if w != c and w in c and c in n and c not in q), None)
        out.append(full or w)
    return " ".join(dict.fromkeys(out))


# 耳機的配戴方式：頸掛式、耳掛式、頭戴式和入耳式是不同的商品（頸掛「入耳式」還是頸掛式）
WEAR_STYLES = [
    ("open", ["骨傳導", "氣傳導", "開放式"]),
    ("head", ["頭戴", "耳罩式", "耳罩", "over-ear"]),
    ("neck", ["頸掛", "掛頸", "頸戴", "頸環", "掛脖", "neckband"]),
    ("hook", ["耳掛", "掛耳"]),
    ("inear", ["入耳", "真無線", "tws", "耳塞式", "earbuds"]),
]


def wear_style(s: str) -> str:
    n = norm(s)
    if "earphones" not in categories(s):
        return ""
    # 同時寫「真無線」和「頸掛／耳掛」：賣場把好幾種寫在一起，看不出是哪一種
    if any(w in n for w in ("真無線", "tws")) and any(w in n for k, ws in WEAR_STYLES if k in ("neck", "hook") for w in ws):
        return "mixed"
    return next((k for k, ws in WEAR_STYLES if any(w in n for w in ws)), "")


def materials(s: str) -> set:
    n = norm(s)
    return {m for m in MATERIALS if m in n}


def gender(s: str) -> str:
    n = norm(s)
    if _UNISEX.search(n):
        return "u"
    m, f = bool(_GENDER_M.search(n)), bool(_GENDER_F.search(n))
    return "m" if m and not f else "f" if f and not m else ""


# 常見品牌（網頁沒寫品牌時，從標題認出來）
KNOWN_BRANDS = [
    "sandisk", "kingston", "adata", "transcend", "samsung", "toshiba", "seagate", "wd", "pny", "silicon power", "lexar",
    "apple", "asus", "acer", "msi", "lenovo", "hp", "dell", "sony", "lg", "panasonic", "philips", "xiaomi", "huawei",
    "oppo", "vivo", "realme", "google", "anker", "baseus", "belkin", "ugreen", "logitech", "razer", "jbl", "bose",
    "audio-technica", "sennheiser", "dyson", "tefal", "zojirushi", "tiger", "thermos", "nike", "adidas", "puma",
    "new balance", "asics", "uniqlo", "gu", "zara", "h&m", "muji", "pilot", "uni", "zebra", "pentel", "tombow",
    "stabilo", "faber-castell", "kokuyo", "3m", "kleenex", "nintendo", "garmin", "kinyo", "sampo", "tatung",
    "kolin", "chimei", "heran", "powersync", "uptech", "digifusion", "transcend", "verbatim", "imation", "hiper",
    "aukey", "mophie", "zmi", "photofast", "jsp", "e-books", "kinyo", "tp-link", "d-link", "mercusys",
    "晟碟", "金士頓", "威剛", "創見", "三星", "東芝", "華碩", "宏碁", "微星", "聯想", "索尼", "國際牌", "飛利浦", "小米",
    "華為", "安克", "倍思", "綠聯", "羅技", "雷蛇", "戴森", "特福", "象印", "虎牌", "膳魔師", "耐吉", "愛迪達",
    "無印良品", "百樂", "三菱", "斑馬", "飛龍", "蜻蜓", "國譽", "舒潔", "五月花", "春風", "可麗舒", "任天堂",
    "耐嘉", "聲寶", "大同", "歌林", "奇美", "禾聯", "群加", "登昌恆", "伽利略", "廣穎", "宇瞻",
    "starbucks", "ucc", "louisa", "nespresso", "nescafe", "lavazza", "illy", "星巴克", "路易莎", "伯朗", "西雅圖", "金車",
    "zwilling", "wmf", "kai", "global", "雙人牌", "貝印", "佐竹", "藤次郎", "delonghi", "迪朗奇", "aoc", "viewsonic",
    "benq", "gigabyte", "優派", "明基", "技嘉",
    "統一", "光泉", "味全", "義美", "天仁", "萬歲牌", "台糖", "遠洋", "湖池屋", "維力", "味丹", "康寶", "樂事", "品客",
    "卡迪那", "可果美", "桂格", "雀巢", "初鹿", "瑞穗", "林鳳營", "福樂", "金蘭", "新東陽", "同榮", "老騾子", "張君雅",
    "盛香珍", "華元", "掬水軒", "健康時刻", "池上", "三好米", "中興米", "和秋", "曾拌麵", "老媽拌麵", "大同醬油",
    "pop mart", "popmart", "泡泡瑪特", "stanley", "glolux", "火星計畫", "chocozen", "owala", "iwalk",
    "茶裏王", "天福", "京盛宇", "lay's", "pringles", "calbee", "卡樂比", "glico", "固力果", "meiji", "明治",
]


SHOP_TAG = re.compile(r"小鋪|商店|店|館|舖|鋪|屋|坊|生活|職人|驗證|好物|評價|含稅|現貨|發票|免運|代購|直營|授權|購物|"
                      r"otg|接口|速發|快速|熱賣|夏季|冬季|新款|新品|日本|韓國|美國|台灣|公司貨|正品|可選|任選|專區|"
                      r"pchome|momo|蝦皮|露天|yahoo|出貨|批發|訂製|客製|嚴選|精選|優選|必買|網紅|爆款|實拍|特惠|優惠")


def find_brand(title: str) -> str:
    """標題裡最前面出現的品牌；「適用 / for」後面的是說給誰用，不算。"""
    n = re.split(r"\bfor\b|適用|相容|專用", norm(title))[0]
    hits = []
    for b in KNOWN_BRANDS:
        if b.isascii():
            m = re.search(r"(?<![a-z0-9])" + re.escape(b) + r"(?![a-z0-9])", n)
            pos = m.start() if m else -1
        else:
            pos = n.find(b)
            if b == "小米" and re.match(r"小米(?:蘭|粥|酒|椒|麻糬|糕)", n[pos:]):
                pos = -1  # 「小米蘭」「小米粥」不是小米這個牌子
        if pos >= 0:
            hits.append((pos, -len(b), b))
    return min(hits)[2] if hits else ""


def guess_brand(product: dict) -> str:
    """網頁沒有寫品牌時，從標題開頭的【品牌】猜；寫「無品牌」「MIT」的當作沒有品牌。"""
    b = (product.get("brand") or "").strip()
    name = unicodedata.normalize("NFKC", product.get("name", ""))
    if b:
        return "" if NO_BRAND.fullmatch(norm(b)) else b
    known = find_brand(name)
    if known:
        return known
    # 標題開頭的【…】常常是品牌，但也常常是賣場的標語（【現貨】【高評價】【3C驗證】），要排除
    for m in re.finditer(r"[【\[]([^】\]]{2,20})[】\]]", name[:40]):
        # 「和秋x白沙屯聯名款」：聯名款取前面的品牌
        cand = re.split(r"\s*[x×]\s*(?=[\u4e00-\u9fff])|聯名", m.group(1).strip())[0].strip()
        if len(cand) < 2:
            continue
        n = norm(cand)
        if not NO_BRAND.search(n) and not any(w in n for w in NOISE) and not SHOP_TAG.search(n) \
                and not categories(cand) and not SPEC_RE.search(n) and not re.search(r"\d", n):
            return cand
    return latin_lead(name)


def latin_lead(name: str) -> str:
    """標題開頭的英文字（後面接中文）多半是品牌：「itop 機械真空吸盤手機支架」「Raku 真空吸盤…」。
    介面、規格、型號（USB、Type-C、W280NB）不算。"""
    m = re.match(r"\s*([A-Za-z][A-Za-z&'\-]{1,14})(?:\s+[A-Za-z][A-Za-z&'\-]{1,14})?\s*(?=[\u4e00-\u9fff])",
                 strip_tags(name))
    if not m:
        return ""
    w = m.group(1).lower()
    if w in GENERIC_LATIN or w in VARIANTS or categories(w) or SHOP_TAG.search(w) or NO_BRAND.search(w) or len(w) < 3:
        return ""
    return m.group(1)


def key_spec(name: str) -> str:
    """最能代表這個商品的規格（例如隨身碟的 64GB、行動電源的 10000mAh），原本的寫法。"""
    n = _SIZE_RANGE.sub(" ", norm(name))
    found = {}
    for v, u in SPEC_RE.findall(n):
        found.setdefault(u, v)
    for u in SPEC_PRIORITY:
        if u in found:
            return f"{found[u]}{u}"
    return ""


def _category_word(name: str) -> str:
    n = _FOR_RE.sub(" ", norm(name))
    mc = main_category(name)
    cw = [w for w, c, lv in _CAT_WORDS if c in mc and w in n]
    cw.sort(key=lambda w: w.isascii())  # 台灣網站用中文種類名搜比較準（「行動電源」優先於「power bank」）
    return cw[0] if cw else ""


MAX_QUERIES = 6
# 功能、介面關鍵字：跟種類一起搜，找到標題寫法不同的同類商品（例如「usb 讀卡機」「sd卡 tf卡 讀卡機」）
FEATURES = ["type-c", "usb-c", "usb", "lightning", "sd卡", "tf卡", "microsd", "cf卡", "雙頭", "雙槽", "多合一", "otg",
            "藍牙", "無線", "有線", "磁吸", "快充", "降噪", "電競", "機械式", "靜音", "折疊", "防水", "大容量", "迷你"]


def features(name: str) -> list:
    n = norm(name)
    found = [f for f in FEATURES if re.search(r"(?<![a-z])" + re.escape(f) + r"(?![a-z])", n) if f.isascii()] + \
            [f for f in FEATURES if not f.isascii() and f in n]
    found.sort(key=n.find)
    if "usb" in found and ("type-c" in found or "usb-c" in found):
        found.remove("usb")
    return found


def core_query(name: str) -> str:
    """最寬鬆的核心關鍵字（例如「usb 讀卡機」「隨身碟」）：名稱太詳細時有些網站會搜不到東西，先用核心詞搜一定有結果。"""
    name = strip_tags(name)
    cat = _category_word(name)
    feats = features(name)
    if cat:
        return " ".join(feats[:1] + [cat])
    if feats:
        return feats[0]
    words = clean_name(name).split()
    return " ".join(words[:2])


def domain_queries(name: str, brand: str) -> list:
    """大家搜這類商品時在意的組合：
    螢幕：尺寸＋刷新率＋解析度；咖啡豆：品牌＋產地＋烘焙度、產地＋風味；刀具：產地＋材質＋刀型＋長度"""
    cats = main_category(name)
    cat = _category_word(name)
    sp = specs(name)
    b = norm(brand).split(" ")[0] if brand else ""
    out = []
    if "monitor" in cats:
        hz = f"{int(max(sp['hz']))}hz" if sp.get("hz") else ""
        res = RES_NAMES.get(resolution(name), "").lower()
        size = f"{min(sp['吋']):g}吋" if sp.get("吋") else ""
        out += [" ".join(x for x in (size, hz, res, "螢幕") if x), " ".join(x for x in (hz, res, "螢幕") if x)]
    elif cats & COFFEE:
        n = norm(name)
        org = sorted(origins(name), key=lambda o: (n.find(o) < 0, -len(o), o in ("衣索比亞", "印尼", "牙買加"), o))[:2]  # 產區（耶加雪菲）比國家優先
        rs = next((w for k, ws in ROASTS if k == roast(name) for w in ws if w in n), "")
        fl = [f for f in FLAVORS if f in n][:2]
        out += [" ".join(x for x in [b] + org[:1] + [rs, cat] if x), " ".join(x for x in org[:1] + fl + [cat] if x)]
    elif "powerbank" in cats and sp.get("mah"):
        out += [" ".join(x for x in (b, f"{int(max(sp['mah']))}mah", cat) if x)]
    elif cats & KNIVES:
        n = norm(name)
        org = [o for o in ORIGINS if o in n][:1]
        mat = sorted(materials(name), key=n.find)[:1]
        cm = f"{min(sp['cm']):g}cm" if sp.get("cm") else ""
        out += [" ".join(x for x in org + mat + [cat, cm] if x), " ".join(x for x in org + [cat] if x)]
    return [q for q in dict.fromkeys(out) if q and q != cat and len(q.split()) >= 2]


def build_queries(product: dict) -> list:
    """把標題拆成幾組關鍵字分開搜尋（最精準的放前面），找到寫法不一樣的同款或同類商品：
    有品牌：①品牌＋型號＋種類 ②只用型號 ③品牌＋種類＋主要規格 ④種類＋功能（例如「usb 讀卡機」）⑤商品名稱
    沒有品牌：①種類＋材質／款式／顏色／規格（例如「純棉 素面 短袖 t恤 白」）②種類＋功能 ③商品名稱"""
    brand = guess_brand(product)
    name = strip_tags(product.get("name", ""))
    product = {**product, "brand": brand, "name": name}
    cat = _category_word(name)
    spec = key_spec(name)
    old = _build_queries_by_name(product)
    qs = []
    if brand:
        b = norm(brand).split(" ")[0]
        codes = model_codes(name) | (model_codes(product.get("model", "")) if isinstance(product.get("model"), str) else set())
        if codes and old:
            qs.append(old[0])  # 品牌＋型號
            # 只用型號搜：有些賣家標題沒寫品牌
            raw = [w for w in LATIN_RE.findall(norm(name)) if re.sub(r"[\-./]", "", w) in codes]
            if raw:
                m = max(raw, key=len)
                # 很短的型號（cx4）單獨搜會撞到別的東西：加上種類
                qs.append(f"{m} {cat}" if len(m) <= 4 and cat else m)
        if cat:
            # 衣服、鞋子：男女款不同就是不同商品，搜尋時一起帶上
            g = gender(name) if main_category(name) & CLOTHING else ""
            qs.append(" ".join(x for x in (b, {"m": "男", "f": "女"}.get(g, ""), cat, spec) if x))
    else:
        codes = model_codes(name)
        n = norm(name)
        # 標題裡有型號或英文系列名（例如 M331、DUNK LOW）：多半是有品牌的商品，只是標題沒寫品牌，用名稱搜比較準
        latin = [w for w in re.findall(r"[a-z][a-z\-]{2,}", n) if w not in GENERIC_LATIN]
        if codes or latin:
            qs += old[:1]
        if cat:
            attrs = sorted(materials(name), key=n.find) + sorted({w for g in styles(name) for w in g}, key=n.find)
            g = gender(name)
            color = [c for c in COLORS if not c.isascii() and len(c) == 1 and c + "色" in n][:1]
            words = [w for w in attrs[:3] + ([{"m": "男", "f": "女"}[g]] if g in ("m", "f") else []) + [cat] + color + [spec] if w]
            # 只有種類、男女（例如「男 休閒鞋」）太籠統，不用
            if (attrs or color or spec) and " ".join(words) not in qs:
                qs.append(" ".join(words))
    feats = features(name)
    if cat and feats:
        q = " ".join(feats[:2] + [cat])
        if q not in qs:
            qs.append(q)
    for q in old:
        if q not in qs:
            qs.append(q)
    # 核心詞放最前面：先確定搜得到東西，再用比較詳細的關鍵字找同一款
    core = core_query(name)
    dom = domain_queries(name, brand)
    if dom:
        # 螢幕、咖啡豆、刀具：用大家在意的組合當核心（例如「27吋 144hz fhd 螢幕」）
        core = dom[-1] if "monitor" in main_category(name) else core
        qs = dom + [q for q in qs if q not in dom]
    if core:
        qs = [core] + [q for q in qs if q != core]
    # 刀具的系列名（濃州正宗作）不搜；「咖啡」「馬桶」這類不能單獨搜，接回完整的詞
    out = []
    for q in qs:
        q = re.sub(r"\s+", " ", SEARCH_NOISE.sub(" ", q)).strip()
        # 聯名的「Labubu x Pronounce」：x 不拿去搜
        q = re.sub(r"(?<=[a-z0-9])\s+[x×](?:\s+(?=[a-z])|$)", " ", q).strip()
        q = fix_compounds(q, name)
        if q and q not in out:
            out.append(q)
    return out[:MAX_QUERIES]


def strip_tags(name: str) -> str:
    """拿掉賣場標語的【…】（【現貨】【PChome 24h購物】【3C驗證】），品牌的【SanDisk】保留。"""
    def keep(m):
        n = norm(m.group(1))
        return " " if SHOP_TAG.search(n) or any(w in n for w in NOISE) or NO_BRAND.search(n) else m.group(0)
    return re.sub(r"[【\[]([^】\]]{1,24})[】\]]", keep, unicodedata.normalize("NFKC", name or ""))


def _build_queries_by_name(product: dict) -> list:
    """回傳要拿去各網站搜尋的關鍵字（最精準的放前面）。"""
    name = strip_tags(product.get("name", ""))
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
    s, note, _kind = classify(orig, cand_title, cand_price)
    return s, note


def classify(orig: dict, cand_title: str, cand_price=None) -> tuple[float, str, str]:
    """回傳 (分數, 說明, 種類)。種類：same（相同或相近）/ variant（同品牌同種類，只是容量或規格不同）。"""
    s, note, info = _score(orig, cand_title, cand_price)
    if info.get("variant") and info["base"] >= 0.45:
        # 同品牌、同種類，只差容量：另外分一類列出來，分數放在相同商品後面
        kind = ("variant_cap" if info["cap"] else "variant") + ("" if info["brand"] else "_nb")
        return round(min(info["base"], 0.69) * 0.95, 3), note, kind
    if s < 0.45 and (info.get("samebrand") or info.get("samecat")) and not info.get("low_price"):
        # 同品牌別的型號（KINYO KCR-213）、同種類別的品牌（創見讀卡機）：另外分一類列出來參考
        return 0.45, note, "samebrand" if info.get("samebrand") else "samecat"
    return s, note, "same"


def _color_text(n: str) -> str:
    # 「藍牙」的藍、「咖啡豆」的咖啡不是顏色
    # 「925純銀」「K金」是材質不是顏色
    return re.sub(r"藍[牙芽]|咖啡(?!色)|純銀|925銀|銀飾|銀(?=項鍊|項鏈|手鍊|手鏈|耳環|戒指|手環)|\d*k金|黃金|白金|紅外線|紫外線|美白|白板|黑板|紅酒|白酒|紅包|黑膠|藍光|綠茶|紅茶|黑糖|白鐵|黑科技|白噪音|灰塵|粉塵|粉底|蜜粉|奶粉|麵粉", "", n)


def _score(orig: dict, cand_title: str, cand_price=None):
    o_name = orig.get("name", "")
    notes = []
    a, b = tokens(o_name), tokens(cand_title)
    if not a or not b:
        return 0.0, "", {}
    brand = guess_brand(orig)
    coverage = len(a & b) / len(a)
    ratio = SequenceMatcher(None, clean_name(o_name), clean_name(cand_title)).ratio()
    s = 0.7 * coverage + 0.3 * ratio
    if len(a) < 3:  # 原商品名稱太短（只有幾個字），比對結果不可靠
        s *= 0.5

    oc = model_codes(o_name) | (model_codes(orig.get("model", "")) if isinstance(orig.get("model"), str) else set())
    cc = model_codes(cand_title)
    model_hit = bool(oc & cc)
    if model_hit and all(len(c) <= 4 for c in oc & cc):
        # 「CX4」這種很短的型號很常撞名（修正帶 CX4 vs 汽車 CX4）：種類也要一樣才算
        mo, mc_ = main_category(o_name), main_category(cand_title)
        if mo and not (mo & mc_):
            model_hit = False
            cc = cc - oc
    if oc:
        if model_hit:
            s = min(1.0, s + 0.35)
        elif cc:
            s *= 0.55
            notes.append(t("n_model"))

    on, cn = norm(o_name), norm(cand_title)
    forms = brand_forms(brand) or (brand_forms(clean_name(o_name).split(" ")[0])
                                   if " " in clean_name(o_name) and orig.get("brand") is None else set())
    brand_hit = bool(forms) and any(f in cn for f in forms)
    if forms and not model_hit and not brand_hit:
        s *= 0.6
        notes.append(t("n_brand"))

    # 材質、款式、性別（衣服、日用品；沒有品牌的商品主要靠這些）
    om, cm = materials(o_name), materials(cand_title)
    if om and cm and not (om & cm):
        s *= 0.7
        notes.append(t("n_material", m="、".join(sorted(cm))))
    ost, cst = styles(o_name), styles(cand_title)
    style_diff = [sorted(c)[0] for o, c in zip(ost, cst) if o and c and not (o & c)]
    if style_diff:
        s *= 0.75
        notes.append(t("n_style", s="、".join(style_diff)))
    near0 = []
    # 衣服、鞋子的貨號：Puma「310152-01」前 6 碼是鞋款、後 2 碼是配色；賣場貨號「#3849」
    if (main_category(o_name) | main_category(cand_title)) & CLOTHING:
        oa, ca = article_codes(o_name), article_codes(cand_title)
        if oa and ca:
            if oa & ca:
                model_hit = True
                s = min(1.0, s + 0.3)
            elif {x[:6] for x in oa} & {x[:6] for x in ca}:
                near0.append(t("n_colorway"))
            else:
                s *= 0.55
                notes.append(t("n_model"))
    oi, ci = set(re.findall(r"#\s?(\d{3,6})(?!\d)", o_name)), set(re.findall(r"#\s?(\d{3,6})(?!\d)", cand_title))
    if oi and ci:
        if oi & ci:
            model_hit = True
            s = min(1.0, s + 0.3)
        elif not model_hit:
            s *= 0.55
            notes.append(t("n_model"))
    ow, cw = wear_style(o_name), wear_style(cand_title)
    if ow and cw and ow != cw:
        if "mixed" in (ow, cw):
            s = min(s * 0.8, 0.69)  # 看不出是哪一種：最多算「相近」
            notes.append(t("n_wear_mixed"))
        else:
            s *= 0.5
            notes.append(t("n_wear", s=t("wear_" + cw)))
    og, cg = gender(o_name), gender(cand_title)
    if og in ("m", "f") and cg in ("m", "f") and og != cg:
        s *= 0.4
        notes.append(t("n_gender"))
    if not forms:
        shared = len(om & cm) + sum(len(o & c) for o, c in zip(ost, cst))
        s = min(1.0, s + 0.05 * min(shared, 3))

    # 「藍牙」「藍芽」的藍不是顏色
    food = bool((main_category(o_name) | main_category(cand_title)) & FOOD)
    # 食物不看顏色（白米、紅燒、黑糖的顏色字不是顏色）
    o_col = set() if food else {c for c in COLORS if c in _color_text(on)}
    c_col = set() if food else {c for c in COLORS if c in _color_text(cn)}
    o_col.discard("鈦"); c_col.discard("鈦")
    if o_col and c_col and not (o_col & c_col):
        s *= 0.8
        notes.append(t("n_color"))
        s = min(s, 0.69)  # 同款不同色：算「相近」
    elif len(o_col) >= 2 and len(c_col) >= 2 and o_col != c_col and not model_hit and t("n_colorway") not in near0:
        near0.append(t("n_colorway"))  # 黑灰 vs 黑白：配色不同

    ov = {t for t in LATIN_RE.findall(on) if t in VARIANTS} | {w for w in VARIANTS if not w.isascii() and w in on}
    cv = {t for t in LATIN_RE.findall(cn) if t in VARIANTS} | {w for w in VARIANTS if not w.isascii() and w in cn}
    if ov != cv and (ov | cv) - {"x", "s", "e"}:
        s *= 0.75
        notes.append(t("n_version"))

    os_, cs = specs(o_name), specs(cand_title)
    o_cat0, c_cat0 = main_category(o_name), main_category(cand_title)
    both = o_cat0 & c_cat0
    # 福利品、展示品、二手：跟全新的不是同一個價格基準，最多算「相近」
    oc_, cc_ = CONDITION_RE.search(on), CONDITION_RE.search(cn)
    if bool(oc_) != bool(cc_):
        near0.append(t("n_condition", s=(cc_ or oc_).group(0)))
    near = near0  # 不算「不同規格」，但最多只算「相近」的差異（螢幕尺寸、刀長差一點）
    mon_match = False
    if both & {"monitor"}:
        # 刷新率、解析度都寫了而且一樣：就算型號不同也是「相近」的螢幕
        mon_match = bool(resolution(o_name) and resolution(o_name) == resolution(cand_title) and
                         os_.get("hz") and cs.get("hz") and os_["hz"] & cs["hz"])
        # 螢幕：刷新率和解析度一樣才算同一類；尺寸不同算相近
        orr, crr = resolution(o_name), resolution(cand_title)
        if orr and crr and orr != crr:
            s *= 0.4
            notes.append(t("n_resolution", s=RES_NAMES[crr]))
        for u in ("吋", "寸"):
            if u in os_ and u in cs and not (os_[u] & cs[u]):
                near.append(t("n_size", s="/".join(_fmt_spec(v, "吋") for v in sorted(cs[u]))))
            os_.pop(u, None); cs.pop(u, None)
        if "hz" in os_ and "hz" in cs and not (os_["hz"] & cs["hz"]):
            s *= 0.4
            notes.append(t("n_hz", s="/".join(f"{v:g}Hz" for v in sorted(cs["hz"]))))
        os_.pop("hz", None); cs.pop("hz", None)
    if both & KNIVES:
        # 刀長差 3cm 以內算相近（17cm 和 18cm 的三德刀）
        if "cm" in os_ and "cm" in cs and not (os_["cm"] & cs["cm"]):
            if min(abs(a - b) for a in os_["cm"] for b in cs["cm"]) <= 3:
                near.append(t("n_length", s="/".join(_fmt_spec(v, "cm") for v in sorted(cs["cm"]))))
                os_.pop("cm"); cs.pop("cm")
    if both & (KNIVES | COFFEE):
        oo, co = origins(o_name), origins(cand_title)
        if oo and co and not (oo & co):
            s *= 0.6
            notes.append(t("n_origin", s="、".join(sorted(co))))
    if both & FOOD:
        # 口味不同（紅燒鰻 vs 豆豉紅燒鰻、海苔鹽 vs 唐辛子）：最多算「相近」
        of, cf = food_flavors(o_name), food_flavors(cand_title)
        if cf - of:
            near.append(t("n_flavor", s="、".join(sorted(cf - of))))
    if "rice" in both:
        # 越光米 vs 長秈米 vs 只寫「白米」：品種不同最多算「相近」
        vo, vc = rice_variety(o_name), rice_variety(cand_title)
        if vo != vc:
            near.append(t("n_variety", s="、".join(sorted(vc ^ vo)) or "-"))
    if both & COFFEE:
        ro, rc = roast(o_name), roast(cand_title)
        if ro and rc and ro != rc:
            s *= 0.7
            notes.append(t("n_roast"))
    # 一邊寫「225g x4包」、另一邊只寫「225g/包」：另一邊是 1 包
    for a_, b_ in ((os_, cs), (cs, os_)):
        if "入" in a_ and not (b_.keys() & COUNT_KEYS) and (a_.keys() & b_.keys() & {"g", "ml"}):
            b_["入"] = {1.0}
        elif a_ is cs and (cs.keys() & COUNT_KEYS) and not (os_.keys() & COUNT_KEYS) \
                and max(max(cs[k]) for k in cs.keys() & COUNT_KEYS) > 1 and re.search(r"\d+\s*(?:入|包)\s*組|[(（]\s*\d+\s*(?:入|包)\s*[)）]", cand_title):
            # 原商品沒寫數量、對方寫「【10入組】」「(15包)」：原商品當成 1 包
            k = sorted(cs.keys() & COUNT_KEYS)[0]
            os_[k] = {1.0}
    # 「16/箱」vs「40包/箱」、「3罐」vs「3入」：兩邊數量的寫法不同時，當成同一種「入」來比
    ok_, ck_ = os_.keys() & COUNT_KEYS, cs.keys() & COUNT_KEYS
    if ok_ and ck_ and not (ok_ & ck_):
        ov = set().union(*(os_.pop(k) for k in ok_))
        cv = set().union(*(cs.pop(k) for k in ck_))
        os_["入"], cs["入"] = ov, cv
    # 數量（入、罐、盒…）看最大的那個：「100gx3罐/組 x16組 共48罐」是整箱，不是 3 罐
    diff = [u for u in os_ if u in cs and (max(os_[u]) != max(cs[u]) if u in COUNT_KEYS else not (os_[u] & cs[u]))]
    before_spec = s
    if diff:
        s *= 0.6
        cap = all(u in CAPACITY_UNITS for u in diff)
        notes.append(t("n_capacity" if cap else "n_spec", s="、".join(
            "/".join(_fmt_spec(v, u) for v in sorted(cs[u])) for u in diff)))
    notes.extend(near)

    # 原商品標題裡的英文系列名（例如 PISCES、LAUNCH）對方沒有：最多算「相近」
    series = {w for w in re.findall(r"(?<![a-z0-9])[a-z]{4,}(?![a-z0-9])", on)
              if w not in GENERIC_LATIN and w not in VARIANTS and not categories(w) and w not in forms}
    if series and not model_hit and not any(w in cn for w in series) and s >= 0.7:
        s = 0.69
        notes.append(t("n_series"))

    o_cat, c_cat = main_category(o_name), main_category(cand_title)
    cat_diff = bool(o_cat and c_cat and not (o_cat & c_cat))
    if cat_diff:
        # 種類不同（例如行動電源 vs 充電線），名稱再像、型號再像都不是同一個商品
        s *= 0.3
        notes.append(t("n_category"))

    acc = [w for w in ACCESSORY if w in cn and w not in on]
    # 兩邊是同一種商品時（例如都是行動電源），標題裡的「附充電線」只是贈品，不算配件
    acc_hit = bool(acc and not cat_diff and not (o_cat & c_cat))
    if acc_hit:
        s *= 0.3
        notes.append(t("n_accessory"))

    op = orig.get("price")
    # 只是容量比較小（64GB vs 256GB）時便宜很多是正常的，不算價格異常
    low_price = bool(op and cand_price and cand_price < op * 0.3) and not (diff and all(u in CAPACITY_UNITS for u in diff))
    if low_price:
        s *= 0.5
        notes.append(t("n_price"))
    counted = cs.keys() & {"抽", "包", "入", "片", "張", "捲", "顆", "罐", "瓶", "件", "組"}
    if op and cand_price and cand_price > op * 3 and not diff and not (counted & os_.keys()):
        # 價格是原商品的好幾倍：多半是多入組、套組或整箱（標題寫得出數量的，單價會另外算）
        s *= 0.85 if counted else 0.75
        notes.append(t("n_bundle"))
    # 型號、品牌、種類都一樣，其他也沒有不同：標題寫得再短也是同一個商品
    other_brand = find_brand(cand_title)
    if model_hit and (brand_hit or not forms or not other_brand) and not notes and (not o_cat or o_cat & c_cat):
        s = max(s, 0.75)
    # 商品名稱主體（「紅色系唯美短款美甲貼片」）整段一樣，後面只是少了賣家堆的關鍵字：算相同
    head = next((w for w in clean_name(o_name).split(" ") if len("".join(CJK_RE.findall(w))) >= 6), "")
    if (head and head in clean_name(cand_title) and (brand_hit or not forms)
            and not notes and not near and (not o_cat or o_cat & c_cat) and not (oc and cc and not model_hit)):
        s = max(s, 0.75)
    if mon_match and not (forms and not brand_hit) and not cat_diff and not acc_hit:
        s = max(s, 0.5 if near else 0.6)  # 同尺寸排在前面
    if not forms and not oc and not model_hit and s >= 0.7 and len(clean_name(o_name).replace(" ", "")) <= 8:
        # 「厚底 運動拖鞋」這種很短、沒品牌沒型號的名稱：同類商品很多，不能說是同一款
        s = 0.69
        notes.append(t("n_generic"))
    if both & CLOTHING and not model_hit and not brand_hit:
        # 原商品寫了領口、版型（圓領、落肩、直筒），對方沒寫：可能是別款，最多算「相近」
        miss = [sorted(o)[0] for o, c in zip(ost[1:4], cst[1:4]) if o and not c]
        if miss:
            near.append(t("n_style_missing", s="、".join(miss)))
            notes.append(near[-1])
    if near or (mon_match and not model_hit):
        s = min(s, 0.69)
    # 備註開頭寫出「哪些地方相同」：完全相同 / 品牌相同、型號相同、種類相同、容量相同…
    same_parts = []
    if brand_hit:
        same_parts.append("brand")
    if model_hit:
        same_parts.append("model")
    if o_cat and c_cat and o_cat & c_cat:
        same_parts.append("category")
    shared = [u for u in os_ if u in cs]
    if shared and not diff:
        same_parts.append("capacity" if all(u in CAPACITY_UNITS for u in shared) else "spec")
    if mon_match and "spec" not in same_parts:
        same_parts.append("spec")
    if o_col and c_col and o_col & c_col and t("n_colorway") not in near:
        same_parts.append("color")
    if om and cm and om & cm:
        same_parts.append("material")
    rel = ""
    if (model_hit or (brand_hit and "category" in same_parts)) and not notes and s >= 0.7:
        rel = t("rel_exact")
    elif same_parts:
        rel = t("rel_same", s="、".join(t("rel_" + x) for x in same_parts))
    if rel:
        notes.insert(0, rel)
    info = {"rel": rel, "low_price": low_price}
    if o_cat and c_cat and o_cat & c_cat and not acc_hit and not model_hit:
        if forms and brand_hit:
            info["samebrand"] = True    # 同品牌、同種類、別的型號
        elif forms:
            info["samecat"] = True      # 同種類、別的品牌
    if diff and not (oc and cc and not model_hit) and (brand_hit or model_hit or not forms) and not cat_diff and not acc_hit and (o_cat & c_cat or not o_cat):
        # 只差容量／規格：不扣規格分數另外算一個基本分，用來分類成「不同容量」
        info.update({"variant": True, "base": before_spec, "cap": all(u in CAPACITY_UNITS for u in diff),
                     "brand": brand_hit or model_hit})
        if low_price and not all(u in CAPACITY_UNITS for u in diff):
            info["base"] *= 0.5
    return round(s, 3), "; ".join(notes), info
