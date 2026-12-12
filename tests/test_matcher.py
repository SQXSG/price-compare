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


def cls(orig, title, price=None):
    return M.classify(orig, title, price)


def test_brand_first_queries():
    q = M.build_queries({"name": "【SanDisk 晟碟】Ultra Luxe USB 3.2 隨身碟 64GB", "brand": ""})
    assert q[0] == "usb 隨身碟" and q[1] == "sandisk 隨身碟 64gb", q
    # 賣場標語不是品牌
    for n in ["【3C驗證】ANKER安克MagGo超薄磁吸行動電源10000mAh A1664", "【MR3C】含稅公司貨 SanDisk Ultra Luxe 64GB SDDDC4 隨身碟"]:
        assert M.guess_brand({"name": n, "brand": ""}) in ("anker", "sandisk"), n
    assert M.guess_brand({"name": "【現貨速發】彈性牛仔褲男 直筒", "brand": ""}) == ""
    # 介面規格、多容量不是型號
    assert M.model_codes("Kingston 128GB USB3.2 Gen1 8g16g32g64g128gb R99N") == set()


def test_unbranded_queries_use_attributes():
    q = M.build_queries({"name": "素面 純棉 短袖 圓領 T恤 男 白色", "brand": ""})
    assert q[0] == "t恤" and q[1].startswith("純棉 素面") and "白" in q[1], q
    q = M.build_queries({"name": "中性筆 0.5mm 黑色 12支入", "brand": ""})
    assert q[:2] == ["中性筆", "中性筆 黑 0.5mm"], q
    # 標題有型號或英文系列名，就算沒寫品牌也先用名稱搜
    assert M.build_queries({"name": "M331 無線靜音滑鼠(黑)", "brand": ""})[1] == "m331 滑鼠"


def test_capacity_variants():
    o = {"name": "SanDisk Ultra Luxe 64GB SDDDC4 隨身碟", "brand": "SanDisk", "price": 490}
    assert cls(o, "SanDisk SDDDC4 Ultra Luxe USB Type C+A 64G 雙用隨身碟", 490)[2] == "same"
    s_, note, kind = cls(o, "SanDisk SDDDC4 Ultra Luxe USB Type C+A 128G 雙用隨身碟", 700)
    assert kind == "variant_cap" and "128GB" in note and s_ < SAME
    assert "2TB" in cls(o, "SanDisk 2TB Ultra Luxe SDDDC4 USB3.2 隨身碟", 7450)[1]
    # 別的品牌或別的型號不算「同品牌不同容量」
    assert cls(o, "Kingston 128GB 隨身碟", 400)[2] == "samecat"  # 只列在「同類・其他品牌」
    ko = {"name": "DataTraveler SE9 G3 128GB USB3.2 隨身碟(DTSE9G3/128GB)", "brand": "Kingston", "price": 826}
    assert cls(ko, "金士頓 Kingston DTXM 256G DataTraveler Exodia M USB3.2 256GB", 746)[0] < SIMILAR


def test_clothing_attributes():
    o = {"name": "素面 純棉 短袖 圓領 T恤 男 白色", "brand": "", "price": 199}
    assert cls(o, "純棉素面圓領短袖T恤 男 白", 199)[0] >= SAME
    assert "印花" in cls(o, "印花 純棉 短袖T恤 男 白色", 199)[1]
    assert "聚酯" in cls(o, "素面 聚酯 短袖 T恤 白", 199)[1]
    assert cls(o, "素面 純棉 短袖 T恤 女 白", 199)[0] < SIMILAR


def test_bundle_note():
    o = {"name": "M331 無線靜音滑鼠(黑)", "brand": "Logitech", "price": 599}
    n = cls(o, "M331 無線靜音滑鼠(黑) 5入組", 3412)[1]
    assert "多入" in n or "5入" in n, n



def test_split_queries_and_relations():
    p = {"name": "KINYO USB 3.2 Gen1 雙頭雙槽高速讀卡機 SD卡/TF卡/手機讀卡/行車紀錄器(KCR-220)", "brand": "", "price": 399}
    assert M.main_category(p["name"]) == {"cardreader"}
    q = M.build_queries(p)
    assert q[:4] == ["usb 讀卡機", "kinyo kcr-220 讀卡機", "kcr-220", "kinyo 讀卡機"], q  # 核心詞先搜
    assert any("讀卡機" in x and "usb" in x for x in q), q
    s_, note, kind = cls(p, "KINYO KCR-220 USB3.2 雙頭讀卡機", 350)
    assert kind == "same" and s_ >= SAME and note.startswith("完全相同")
    assert cls(p, "KCR-220 雙頭讀卡機 SD/TF", 350)[0] >= SAME
    assert cls(p, "KINYO 讀卡機 KCR-213", 299)[2] == "samebrand"
    assert cls(p, "Transcend 創見 RDF5 USB3.1 讀卡機", 450)[2] == "samecat"
    assert cls(p, "SanDisk 64GB microSD 記憶卡", 300)[0] < SIMILAR



def test_probe_1211():
    # 1.6kgx6 是數量，不是型號：洗衣粉不能因為「1.6kgx6」就算完全相同
    assert M.model_codes("超濃縮洗衣精補充包_箱購1.6kgx6(多款任選)") == set()
    p = {"name": "白蘭 含熊寶貝馨香精華超濃縮洗衣精補充包_箱購1.6kgx6(多款任選)", "price": 479, "brand": ""}
    assert M.classify(p, "水晶肥皂洗衣粉體1.6kgX6盒", 928)[0] < 0.45
    # 開頭的英文字當品牌：別的品牌同種類 → 同類商品，不是相近
    p = {"name": "itop 機械真空吸盤手機支架 720度三軸旋轉折疊 汽車用磁吸手機架", "price": 379, "brand": ""}
    assert M.guess_brand(p) == "itop"
    assert M.classify(p, "Raku 真空吸盤手機支架 多角度折疊伸縮 汽車用磁吸手機架", 159)[2] == "samecat"
    assert M.guess_brand({"name": "USB 讀卡機"}) == "" and M.guess_brand({"name": "W280NB PRO 藍牙耳機"}) == ""
    # 沒有種類時不要用「line friends」當核心詞
    assert M.core_query("LINE FRIENDS 莎莉限定聯名音波電動牙刷 HX2482") == "電動牙刷"
    # 箱購 1.6kgx6 和 1.6kgX3包 數量不同，不是相同商品
    p = {"name": "含熊寶貝馨香精華超濃縮洗衣精補充包_箱購1.6kgx6(多款任選)", "price": 479, "brand": ""}
    assert M.classify(p, "含熊寶貝馨香精華超濃縮洗衣精補充包_1.6kgX3包(7款任選)", 255)[2].startswith("variant")
    # 電動牙刷架不是電動牙刷
    q = {"name": "LINE FRIENDS 莎莉限定聯名音波電動牙刷 HX2482", "price": 2890, "brand": ""}
    assert M.classify(q, "新款智能殺菌烘乾電動牙刷架無痕壁掛式", 957)[0] < 0.2
    # 耳機：頸掛式和真無線入耳式不同；頸掛「入耳式」算頸掛式
    e = {"name": "EDIFIER W280NB PRO 頸掛入耳式藍牙耳機", "price": 1190, "brand": ""}
    assert M.wear_style(e["name"]) == "neck"
    s1, n1, _ = M.classify(e, "EDIFIER W280NB Pro 頸掛式無線抗噪耳機黑色", 1190)
    s2, n2, _ = M.classify(e, "EDIFIER W280NB Pro 真無線入耳式藍牙耳機", 1490)
    assert s1 >= 0.45 and s2 < s1 and "入耳式" in n2, (s1, s2, n2)
    s3, n3, _ = M.classify(e, "漫步者W280NB Pro真無線主動降噪入耳式藍牙耳機頸掛脖", 1739)
    assert 0.45 <= s3 < 0.7 and "矛盾" in n3
    assert "顏色" not in s1.__class__.__name__ and "顏色" not in n1  # 藍牙的「藍」不是顏色


def test_probe_1211_b():
    # 「0.5ms」「144Hz」不是型號：不同型號的螢幕不能算完全相同
    o = {"name": "27B36XE 電腦螢幕 27吋 144Hz FHD 0.5ms IPS 護眼螢幕 電競螢幕", "price": 2788, "brand": ""}
    assert M.model_codes(o["name"]) == {"27b36xe"}
    assert M.classify(o, "PHILIPS 飛利浦 27M2N2500NF 27型IPS 2K 144Hz電競螢幕", 3888)[0] < 0.45
    assert M.classify(o, "AOC 27B36XE 27型 IPS FHD 144Hz 電競螢幕(0.5ms/HDMI)", 2677)[0] >= 0.7
    assert M.main_category("台灣製 27吋 抗藍光液晶螢幕護目鏡 NEW系列") == {"screen_filter"}
    # 咖啡豆 225g x4包 vs 單包；「咖啡」不是顏色；濾掛式不是咖啡豆
    o = {"name": "冠軍監修(甘醇橙香/蜜柑堅果/醇香果調)咖啡豆(225g/包)x4包", "price": 799, "brand": ""}
    s, n, k = M.classify(o, "冠軍監修(蜜柑堅果/甘醇橙香/醇香果調)咖啡豆 225g/包", 288)
    assert k.startswith("variant") and "顏色" not in n, (s, n, k)
    assert M.classify(o, "UCC冠軍監修濾掛式咖啡系列(甘醇橙香/醇香果調)(10入/盒)", 245)[0] < 0.45
    # 刀具：三德刀 vs 菜切刀、水果刀是不同種類；「佐竹」的竹不是材質；不同系列最多相近
    o = {"name": "【佐竹產業】日本製 一體成型 PISCES不鏽鋼三德廚刀 17cm 三德刀/菜刀", "price": 599, "brand": ""}
    assert M.core_query(o["name"]) == "三德廚刀"
    assert M.classify(o, "【佐竹產業】日本製 一體成型 PISCES不鏽鋼菜切廚刀 16cm 菜刀", 699)[0] < 0.45
    assert M.classify(o, "【佐竹產業】日本製 一體成型 PISCES不鏽鋼水果刀 13.5cm", 649)[0] < 0.45
    assert M.materials("佐竹產業 三德刀") == set()
    assert M.classify(o, "【佐竹產業】日本製 一體成型濃州正宗作 不鏽鋼三德廚刀 17cm 三德刀/菜刀", 800)[0] < 0.7
    # 行動電源只寫 10000 也算 10000mAh
    assert M.specs("自帶線行動電源 10000 口袋版") == {"mah": {10000.0}}



def test_v138_domain():
    # 螢幕：刷新率、解析度不同就不是同一類；只差尺寸算相近；「144」「27型」是省略的單位
    o = {"name": "27B36XE 電腦螢幕 27吋 144Hz FHD 0.5ms IPS 護眼螢幕", "price": 2788, "brand": ""}
    assert M.specs("AOC 24B36XE 24型 144 FHD 電競螢幕") == {"吋": {24.0}, "hz": {144.0}}
    assert M.classify(o, "AOC 27G4 27型 180Hz FHD 電競螢幕", 3990)[0] < 0.45
    assert M.classify(o, "PHILIPS 27M2N2500NF 27型 2K 144Hz 電競螢幕", 3888)[0] < 0.45
    a = M.classify(o, "ASUS VG279 27吋 144 FHD IPS 電競螢幕", 3500)[0]
    b, note, _ = M.classify(o, "AOC 24B36XE 24型 144 FHD 電競螢幕", 2288)
    assert 0.45 <= b < a < 0.7 and "尺寸不同" in note
    assert M.build_queries(o)[:2] == ["144hz fhd 螢幕", "27吋 144hz fhd 螢幕"]
    # 刀具：刀型分開；長度差一點算相近；產地、材質；系列名不搜
    k = {"name": "【佐竹產業】日本製 一體成型 PISCES不鏽鋼三德廚刀 17cm 三德刀/菜刀", "price": 599, "brand": ""}
    assert M.classify(k, "中式菜刀 不鏽鋼 日本製", 500)[0] < 0.2
    assert "長度不同" in M.classify(k, "【佐竹產業】日本製 一體成型 PISCES不鏽鋼三德廚刀 18cm", 650)[1]
    assert "產地不同" in M.classify(k, "德國 不鏽鋼 三德刀 17cm", 1200)[1]
    qs = M.build_queries({"name": "【佐竹產業】日本製 濃州正宗作大馬士革鋼三德廚刀 17cm", "brand": ""})
    assert not any("正宗" in q for q in qs) and "日本 大馬士革鋼 三德廚刀 17cm" in qs
    # 咖啡豆：品牌、產地、烘焙度、風味
    c = {"name": "Starbucks 衣索比亞 耶加雪菲 淺焙 咖啡豆 250g 花香 柑橘", "price": 450, "brand": ""}
    qs = M.build_queries(c)
    assert "starbucks 耶加雪菲 淺焙 咖啡豆" in qs and "耶加雪菲 花香 柑橘 咖啡豆" in qs
    n = M.classify(c, "星巴克 哥倫比亞 中焙 咖啡豆 250g", 400)[1]
    assert "產地不同" in n and "烘焙度不同" in n
    # 複合詞不拆開
    assert M.fix_compounds("咖啡 推薦", "全自動義式咖啡機") == "義式咖啡機 推薦"
    assert M.build_queries({"name": "強力 馬桶塞 加長", "brand": ""})[0] == "馬桶塞"
    assert M.main_category("全自動義式咖啡機") == {"coffee_machine"}
    # 行動電源：10000 = 10000mAh
    assert "10000mah 行動電源" in M.build_queries({"name": "自帶線行動電源 10000 口袋版", "brand": ""})



def test_food_1212():
    # 數量：「*16/箱」「三入組」
    o = {"name": "【和秋x白沙屯聯名款】增量30% 麻醬麵*16/箱(網紅推薦)", "price": 1280, "brand": ""}
    assert M.guess_brand(o) == "和秋" and M.build_queries(o)[0] == "麻醬麵"
    assert M.classify(o, "【和秋x白沙屯聯名款】增量30% 麻醬麵*12/箱", 1280)[2].startswith("variant")
    r = {"name": "鴨間稻有機越光白米3kg", "price": 490, "brand": ""}
    assert M.classify(r, "鴨間稻有機越光白米-三入組(3kg/包)", 1426)[2].startswith("variant")
    # 口味不同最多相近；食物不看顏色
    e = {"name": "紅燒鰻100gx3罐", "price": 129, "brand": ""}
    s1, n1, _ = M.classify(e, "豆豉紅燒鰻(100gX3罐)", 139)
    assert s1 < 0.7 and "口味不同" in n1 and "顏色" not in n1
    assert M.classify(e, "遠洋牌紅燒鰻 100Gx3罐", 129)[0] >= 0.7
    # 〔〕括號
    assert "〔" not in " ".join(M.build_queries({"name": "休閒盒裝堅果x1盒 〔綜合纖果36g x5包/盒〕", "brand": ""}))


def test_food_1212_b():
    e = {"name": "紅燒鰻100gx3罐", "price": 129, "brand": ""}
    # 罐、入、「100G/3罐」「3罐1組」都是同一個數量
    for c in ["紅燒鰻魚100g*3罐", "遠洋牌 紅燒鰻(100G/3罐)", "任-台糖 紅燒鰻(100g/罐;3罐1組)", "遠洋 紅燒鰻(100gx3入)"]:
        assert "容量不同" not in M.classify(e, c, 129)[1], c
    for c in ["【台糖】紅燒鰻x16組/箱_共48罐(100gx3罐/組)_整箱出貨", "紅燒鰻100g*24罐", "豆鼓紅燒鰻-易開罐 (6入/100g)", "新東陽紅燒鰻100g"]:
        assert "容量不同" in M.classify(e, c, 129)[1], c
    # x1盒 vs x12盒
    n = {"name": "休閒盒裝堅果x1盒 〔綜合纖果36g x5包/盒｜海苔杏仁小魚24g x5包/盒〕隨手包", "price": 169, "brand": ""}
    assert M.classify(n, "休閒盒裝堅果x12盒 〔綜合纖果36g x5包/盒｜海苔杏仁小魚24g x5包/盒〕隨手包", 1739)[2].startswith("variant")
    # 「期間限定*45g」不是 45 入
    assert "入" not in M.specs("湖池屋 期間限定*45g")
    # 16/箱 vs 40包/箱
    o = {"name": "【和秋】麻醬麵*16/箱", "price": 1280, "brand": ""}
    assert "容量不同" in M.classify(o, "【和秋】麻醬香拌麵-40包/箱", 1800)[1]
    # 打蛋器不是麵
    assert M.main_category("打蛋器商用卸麻醬麵糊電動攪拌器") == {"kitchen_tool"} or "noodles" not in M.main_category("打蛋器商用卸麻醬麵糊電動攪拌器")
    # 米的品種不同最多相近
    r = {"name": "鴨間稻有機越光白米3kg", "price": 490, "brand": ""}
    for c in ["鴨間稻有機白米3kg", "鴨間稻有機長秈白米3kg", "鴨間稻有機香米白米3kg"]:
        s, notes, _ = M.classify(r, c, 400)
        assert s < 0.7 and "品種不同" in notes, (c, s, notes)
    assert M.classify(r, "【禾掌屋】鴨間稻有機越光白米3kg", 490)[0] >= 0.7


def test_student_1212():
    o = {"name": "日本阿發軟墊a-gel第4代自動旋轉不斷芯KURU TOGA自動鉛筆M5-858GG(0.5mm筆芯)", "price": 378, "brand": ""}
    assert M.main_category(o["name"]) == {"pen"} and M.main_category("自動鉛筆筆芯 0.5mm HB") == {"refill"}
    b = "大學生通勤商務書包 抗震減壓透氣背墊 防刮防潑水雙肩包 大容量多隔層 17吋平板筆電後背包"
    assert M.main_category(b) == {"bag"} and "平板" not in M.build_queries({"name": b, "brand": ""})[0]
    m = {"name": "MONO CT-CX 大容量修正帶 12米長 (CX4/CX5/CX6 )", "price": 130, "brand": ""}
    assert "cx4" not in M.build_queries(m)
    assert M.classify(m, "馬自達昂克賽拉翻毛皮檔位套CX4/CX5檔把套CX8檔桿套", 258)[0] < 0.45
    assert M.classify(m, "TOMBOW蜻蜓 MONO CT-CX 大容量修正帶 12米長(CX4/CX5/CX6 三種可選)", 98)[0] >= 0.7
    assert M.main_category("大開口大容量筆袋 多功能鉛筆盒 修正帶/長尺收納") == {"pencil_case"}
    p = {"name": "B5活頁紙(大格內頁)26孔/80頁(DALL08008)", "price": 63, "brand": ""}
    assert "10入" in M.classify(p, "【10入組】Double A B5活頁紙26孔/80頁(大格內頁)", 680)[1]
    assert "60頁" in M.classify(p, "B5可撕式活頁紙26孔/60頁(1包)", 65)[1]
    # PD040 是型號（PD3.0、PD20W 才是快充規格）
    l = {"name": "酷雅 66140 LED護眼檯燈-皓月白(PD040)", "price": 1399, "brand": ""}
    assert M.model_codes(l["name"]) == {"pd040"} and not M.model_codes("PD3.0 PD20W 充電頭")
    assert M.classify(l, "Philips 飛利浦 66239 品昊 LED護眼檯燈(PD049)", 1800)[0] < 0.45


def test_apparel_1212():
    sh = {"name": "慢跑鞋 Darter Pro 男鞋 女鞋 黑 灰 基本款 輕量 緩震 運動鞋 31015219", "price": 1580, "brand": ""}
    s, n, _ = M.classify(sh, "慢跑鞋 Darter Pro 男鞋 黑 白 基本款 輕量 緩震 運動鞋 310152-01", 1380)
    assert s < 0.7 and "配色不同" in n
    assert M.classify(sh, "慢跑鞋 Darter Pro Archive 男鞋 米色 灰 運動鞋 310974-03", 1580)[0] < 0.45
    assert M.classify(sh, "Puma 慢跑鞋 Darter Pro 男鞋 女鞋 黑 灰 基本款 輕量 緩震 運動鞋 31015219", 1469)[0] >= 0.7
    assert M.classify({"name": "厚底 運動拖鞋", "price": 699, "brand": ""}, "VERVE穩定厚底透氣雙帶運動拖鞋 女鞋", 790)[0] < 0.7
    top = {"name": "女裝 圓領落肩短袖上衣 (多色任選)", "price": 387, "brand": ""}
    assert M.classify(top, "女裝 超輕量涼感拼接短袖上衣 (多色任選)", 300)[0] < 0.7
    assert M.classify(top, "GIORDANO 女裝 圓領落肩短袖上衣 (多色任選)", 387)[0] >= 0.7
    j = {"name": "熱銷印刷小Logo保暖飛行夾克外套-黑色", "price": 3512, "brand": ""}
    assert M.classify(j, "TOMMY 熱銷印刷小Logo保暖飛行夾克外套-卡其色", 3091)[0] < 0.7
    p = {"name": "工作褲 牛仔工作褲 側袋牛仔褲 直筒工作褲 彈力 口袋款 M-4L 2色 現貨 #3849", "price": 399, "brand": ""}
    assert not M.model_codes(p["name"]) and not M.specs(p["name"]) and " 4l" not in " ".join(M.build_queries(p)[:2])
    assert M.classify(p, "台灣現貨 牛仔褲 直筒牛仔褲 牛仔長褲 彈力 水洗 2色 M-4L#3760", 399)[0] < 0.45
    assert M.classify(p, "工作褲 牛仔工作褲 牛仔褲 丹寧 彈力 口袋款 M-4L 多色 現貨【NoMorre】#3849", 399)[0] >= 0.7
    assert "顏色" not in M.classify({"name": "純銀項鍊 十字架 925純銀 PN8068", "price": 1980, "brand": ""},
                                   "維克維娜 簡約十字架925純銀項鍊", 1599)[1]
    assert M.build_queries({"name": "【Dc】紅色系唯美短款美甲貼片 24入/盒 凝膠美甲", "brand": ""})[0] == "美甲貼片"
    # 名稱主體一樣、只是少了賣家堆的關鍵字：相同；指甲銼不是美甲貼片
    nl = {"name": "【Dc】紅色系唯美短款美甲貼片 24入/盒 凝膠美甲 立體美甲 美甲片 穿戴甲片 甲片貼", "price": 249, "brand": ""}
    assert M.classify(nl, "【PChome 24h購物】【Dc】紅色系唯美短款美甲貼片 凝膠美甲 24入/盒 R99N", 249)[0] >= 0.7
    assert M.classify(nl, "日本 Cupica 嬰兒指甲銼 (7片) 磨甲片", 139)[0] < 0.45


def test_viral_1213():
    lb = {"name": "Labubu x Pronounce 公仔 小米蘭 潮流 潮玩 拉布布 PPMT-2409-0080", "price": 3980, "brand": ""}
    assert M.guess_brand(lb) != "小米" and not any(q.endswith(" x") or "小米 " in q for q in M.build_queries(lb))
    assert M.main_category("Chocozen 杜拜開心果巧克力 65g") == {"chocolate"} and M.main_category("巧克力開心果 200g") == {"nuts"}
    assert M.build_queries({"name": "Booster MINI 2肌肉放鬆強力迷你筋膜槍", "brand": ""})[0] != "迷你"
    d = {"name": "HD17 Supersonic r 精準造型 輕量吹風機 雲霧紫", "price": 14900, "brand": ""}
    s1, n1, _ = M.classify(d, "HD17 Supersonic r 精準造型 輕量吹風機 雲霧紫【福利品】", 8999)
    assert s1 < 0.7 and "福利品" in n1
    assert M.classify(d, "【超值福利品】Dyson Supersonic r HD17 精準造型 輕量吹風機 粉霧玫瑰", 8999)[0] < 0.7
    assert M.classify(d, "Dyson Supersonic r HD17 精準造型 輕量吹風機 雲霧紫", 14900)[0] >= 0.7


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
