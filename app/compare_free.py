"""免金鑰比價：辨識原商品 → 到各網站搜尋 → 比對是否同一商品 → 整理成結果。"""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import matcher
import product as productmod
import shops
from i18n import t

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
            log(t("site_fail", site=name, e=type(e).__name__))
            return []
        for it in items:
            if not it.get("title") or it["url"].rstrip("/") == prod["url"].rstrip("/"):
                continue
            s, note = matcher.score(prod, it["title"], it.get("price"))
            if s >= SIMILAR and (it["url"] not in best or best[it["url"]]["_score"] < s):
                best[it["url"]] = {**it, "_score": s, "note": note,
                                   "match": t("same") if s >= SAME else t("similar"), "_same": s >= SAME, "currency": "TWD", "in_stock": None}
        # 第一個關鍵字已經找到「相同」商品，就不用再試下一個
        if any(v["_same"] for v in best.values()):
            break
    ranked = sorted(best.values(), key=lambda v: (-v["_score"], v.get("price") or 1e12))
    return ranked[:PER_SITE]


def compare(page: dict, log=print) -> dict:
    prod = productmod.extract(page)
    if not prod["name"]:
        site = productmod.browser_only(page["url"])
        if site:
            raise CompareError(t("err_browser_only", site=site))
        raise CompareError(t("err_no_name"))
    if not prod["price"]:
        log(t("no_price_warn"))
    queries = matcher.build_queries(prod)
    log(t("identified", name=prod["name"]))
    log(t("keywords", q=" / ".join(queries)))

    with ThreadPoolExecutor(max_workers=len(shops.SHOPS)) as ex:
        futs = {name: ex.submit(_search_site, name, fn, queries, prod, log)
                for name, (fn, _domain) in shops.SHOPS.items()}
        offers = []
        for name, f in futs.items():
            found = f.result()
            log(t("site_found", site=name, n=len(found)))
            offers.extend(found)
    for o in offers:
        o.pop("_score", None)
        o["_same"] = o.pop("_same", False)

    same = [o for o in offers if o["_same"] and o.get("price")]
    if same:
        best = min(same, key=lambda o: o["price"])
        if prod["price"]:
            d = best["price"] - prod["price"]
            if d < 0:
                summary = t("sum_cheaper", site=best["site"], d=f"{-d:,.0f}")
            elif d == 0:
                summary = t("sum_same", site=best["site"])
            else:
                summary = t("sum_orig_best", site=best["site"], d=f"{d:,.0f}")
        else:
            summary = t("sum_lowest", site=best["site"], p=f"{best['price']:,.0f}")
    elif offers:
        summary = t("sum_similar_only")
    else:
        summary = t("sum_none")
    for o in offers:
        o.pop("_same", None)
    links = {name: tpl.format(q=quote(queries[0])) for name, tpl in shops.BROWSER_SEARCH.items()}
    return {"product": prod, "offers": offers, "summary": summary, "search_links": links}
