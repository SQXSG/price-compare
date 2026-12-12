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

SEEDS = ["Stanley 冰霸杯", "LABUBU", "氣炸鍋", "筋膜槍", "頸掛風扇", "Dyson 吹風機", "杜拜巧克力"]
out = []
for seed in SEEDS:
    origs = []
    for site in ("PChome 24h",):
        try:
            r = shops.SHOPS[site][0](seed)
            r = [x for x in r if x.get("price")]
            if r:
                origs.append(r[1] if len(r) > 1 else r[0])
        except Exception as e:
            print("seed search fail", site, seed, e)
    for o in origs:
        page = {"url": o["url"], "title": o["title"], "html": "", "meta": {}, "text": "", "fetch_error": "", "hint": {},
                "jsonld": [{"@type": "Product", "name": o["title"], "offers": {"price": str(o["price"])}}]}
        logs = []
        t0 = time.time()
        try:
            res = compare_free.compare(page, log=logs.append, bridge=None,
                                       sites={"PChome 24h", "Yahoo購物中心", "露天拍賣", "東森購物"})
        except Exception as e:
            print("compare fail", e); traceback.print_exc(); continue
        prod = res["product"]
        print(f"\n##### [{seed}] 原商品（{o['site']}）：{prod['name']}  ${prod['price']}  品牌猜測：{matcher.guess_brand(prod) or '-'}")
        print("  關鍵字：", matcher.build_queries(prod))
        print("  結論：", res["summary"], f"（{time.time()-t0:.0f} 秒）")
        for x in sorted(res["offers"], key=lambda x: (x.get("group") == "variant", x["site"])):
            print(f"   [{x['match']}] {x['site']} ${x.get('price')}  {x['title'][:60]}  | {x.get('note','')}")
        print("  沒結果：", res["link_reasons"])
        print("  錯誤紀錄：", [l for l in logs if "東森" in l or "Error" in l or "失敗" in l])
        out.append({"seed": seed, "orig": o, "prod": {k: prod[k] for k in ("name", "price", "brand", "model")},
                    "queries": matcher.build_queries(prod), "summary": res["summary"],
                    "offers": [{k: x.get(k) for k in ("site", "title", "price", "match", "group", "note", "url", "unit_price", "unit_pct")}
                               for x in res["offers"]], "reasons": res["link_reasons"]})
        time.sleep(1)
json.dump({"cases": out, "rec": REC}, open("probe_data.json", "w", encoding="utf-8"), ensure_ascii=False)
# food fix
# food rerun 3
# food rerun 4
# student 1
# student 2
# student 3
# apparel 1
# apparel 2
# apparel 3
# viral 1
# viral 2
# viral 3
