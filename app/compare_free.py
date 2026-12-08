"""免金鑰比價：辨識原商品 → 到各網站搜尋 → 比對是否同一商品 → 整理成結果。"""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import matcher
import product as productmod
import shops

SAME, SIMILAR = 0.70, 0.45
PER_SITE = 3


class CompareError(Exception):
    pass


def _search_site(name, fn, queries, prod, log):
    best = {}
    for q in queries:
        try:
            items = fn(q)
        except Exception as e:  # 單一網站失敗不影響其他網站
            log(f"{name} 搜尋失敗（{type(e).__name__}）")
            return []
        for it in items:
            if not it.get("title") or it["url"].rstrip("/") == prod["url"].rstrip("/"):
                continue
            s, note = matcher.score(prod, it["title"], it.get("price"))
            if s >= SIMILAR and (it["url"] not in best or best[it["url"]]["_score"] < s):
                best[it["url"]] = {**it, "_score": s, "note": note,
                                   "match": "相同" if s >= SAME else "相近", "currency": "TWD", "in_stock": None}
        # 第一個關鍵字已經找到「相同」商品，就不用再試下一個
        if any(v["match"] == "相同" for v in best.values()):
            break
    ranked = sorted(best.values(), key=lambda v: (-v["_score"], v.get("price") or 1e12))
    return ranked[:PER_SITE]


def compare(page: dict, log=print) -> dict:
    prod = productmod.extract(page)
    if not prod["name"]:
        site = productmod.browser_only(page["url"])
        if site:
            raise CompareError(f"{site} 不讓程式直接讀取。請在瀏覽器打開這個商品頁，點擴充圖示「送這個網頁去比價」")
        raise CompareError("讀不到商品名稱。這個網站可能需要登入或擋程式讀取，請改用瀏覽器擴充傳送")
    if not prod["price"]:
        log("⚠ 原網頁讀不到價格，仍會搜尋其他網站")
    queries = matcher.build_queries(prod)
    log(f"辨識商品：{prod['name']}")
    log("搜尋關鍵字：" + "、".join(queries))

    with ThreadPoolExecutor(max_workers=len(shops.SHOPS)) as ex:
        futs = {name: ex.submit(_search_site, name, fn, queries, prod, log)
                for name, (fn, _domain) in shops.SHOPS.items()}
        offers = []
        for name, f in futs.items():
            found = f.result()
            log(f"{name}：找到 {len(found)} 筆")
            offers.extend(found)
    for o in offers:
        o.pop("_score", None)

    same = [o for o in offers if o["match"] == "相同" and o.get("price")]
    if same:
        best = min(same, key=lambda o: o["price"])
        if prod["price"]:
            d = best["price"] - prod["price"]
            summary = (f"{best['site']} 最便宜，比原網站{'便宜' if d < 0 else '貴'} {abs(d):,.0f} 元"
                       if d else f"{best['site']} 與原網站同價")
            if d > 0:
                summary = f"原網站最便宜；其他網站最低是 {best['site']}，貴 {d:,.0f} 元"
        else:
            summary = f"其他網站最低價：{best['site']} {best['price']:,.0f} 元"
    elif offers:
        summary = "沒找到完全相同的商品，列出相近商品供參考"
    else:
        summary = "其他網站沒有找到相同或相近的商品"
    links = {name: tpl.format(q=quote(queries[0])) for name, tpl in shops.BROWSER_SEARCH.items()}
    return {"product": prod, "offers": offers, "summary": summary, "search_links": links}
