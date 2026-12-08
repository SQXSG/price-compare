"""暫時的診斷：用 PChome、Yahoo、露天、東森的真實搜尋結果測試新的搜尋邏輯。"""
import json, os, sys, tempfile, time, traceback
sys.path.insert(0, "app"); os.environ["APPDATA"] = tempfile.mkdtemp()
import shops, compare_free, matcher

REC = {}
for name, (fn, dom) in list(shops.SHOPS.items()):
    def wrap(q, fn=fn, name=name):
        try:
            r = fn(q)
        except Exception as e:
            REC[f"{name}|{q}"] = {"error": type(e).__name__}
            raise
        REC[f"{name}|{q}"] = r
        return r
    shops.SHOPS[name] = (wrap, dom)

SEEDS = ["SanDisk 隨身碟 64GB", "金士頓 隨身碟 128GB", "創見 隨身碟 256GB", "microSD 記憶卡 64GB", "小米 行動電源",
         "Anker 行動電源 10000mAh", "斑馬 原子筆", "uni 自動鉛筆 0.5", "中性筆 0.5 黑", "筆記本 A5",
         "adidas 帽T", "素面 帽T 男", "條紋 襯衫 女", "素面 純棉 T恤", "牛仔褲 男 直筒",
         "膳魔師 保溫杯 350ml", "保溫瓶 500ml 不鏽鋼", "舒潔 抽取式衛生紙", "國際牌 吹風機", "iPhone 15 保護殼", "羅技 滑鼠 無線"]
out = []
for seed in SEEDS:
    origs = []
    for site in ("PChome 24h", "露天拍賣"):
        try:
            r = shops.SHOPS[site][0](seed)
            r = [x for x in r if x.get("price")]
            if r:
                origs.append(r[0])
        except Exception as e:
            print("seed search fail", site, seed, e)
    for o in origs:
        page = {"url": o["url"], "title": o["title"], "html": "", "meta": {}, "text": "", "fetch_error": "", "hint": {},
                "jsonld": [{"@type": "Product", "name": o["title"], "offers": {"price": str(o["price"])}}]}
        logs = []
        try:
            res = compare_free.compare(page, log=logs.append, bridge=None,
                                       sites={"PChome 24h", "Yahoo購物中心", "露天拍賣", "東森購物"})
        except Exception as e:
            print("compare fail", e); traceback.print_exc(); continue
        prod = res["product"]
        print(f"\n##### [{seed}] 原商品（{o['site']}）：{prod['name']}  ${prod['price']}  品牌猜測：{matcher.guess_brand(prod) or '-'}")
        print("  關鍵字：", matcher.build_queries(prod))
        print("  結論：", res["summary"])
        for x in sorted(res["offers"], key=lambda x: (x.get("group") == "variant", x["site"])):
            print(f"   [{x['match']}] {x['site']} ${x.get('price')}  {x['title'][:60]}  | {x.get('note','')}")
        print("  沒結果：", res["link_reasons"])
        out.append({"seed": seed, "orig": o, "queries": matcher.build_queries(prod)})
        time.sleep(1)
json.dump({"cases": out, "rec": REC}, open("probe_data.json", "w", encoding="utf-8"), ensure_ascii=False)
