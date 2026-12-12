"""免金鑰比價：辨識原商品 → 到各網站搜尋 → 比對是否同一商品 → 整理成結果。"""
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import quote

import matcher
import unitprice
import product as productmod
import scraper
import shops
from i18n import t

SAME, SIMILAR = 0.70, 0.45
PER_SITE = 3
VARIANTS_PER_SITE = 2


class CompareError(Exception):
    pass


class NeedLogin(Exception):
    """網站要求登入或驗證（交給使用者在瀏覽器處理）"""


class SearchResult(list):
    """搜尋結果；empty=True 表示網站明確說「查無商品」（不是讀不到）。"""
    empty = False


class NoExtension(Exception):
    """擴充沒有回應（沒裝、瀏覽器沒開或逾時）"""


_s2t = None


def to_traditional(s: str) -> str:
    """淘寶的簡體標題轉成台灣繁體用語（鼠標→滑鼠），比對才準。"""
    global _s2t
    try:
        if _s2t is None:
            from opencc import OpenCC
            _s2t = OpenCC("s2twp")
        return _s2t.convert(s)
    except Exception:  # 沒有安裝轉換套件時照原樣比對
        return s


def save_debug(site, q, debug):
    """擴充讀不到商品時，把頁面摘要存起來（之後可以用來修正讀取規則）。"""
    try:
        import json, re
        from config import config_dir
        d = config_dir() / "ext_debug"
        d.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w-]+", "_", site)
        (d / f"{name}.json").write_text(json.dumps({"site": site, "query": q, **debug}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    except Exception:
        pass


def ext_searcher(bridge, site, tpl, domain):
    """把「請擴充搜尋」包成跟其他網站一樣的搜尋函式。"""
    domains = domain if isinstance(domain, tuple) else (domain,)
    cur = shops.OVERSEAS.get(site)
    if cur:
        import fx

    def fn(q):
        r = bridge.search(site, tpl.format(q=quote(q)))
        if r.get("status") == "login":
            raise NeedLogin()
        if r.get("status") != "ok":
            raise NoExtension()
        if not r.get("items") and r.get("debug"):
            save_debug(site, q, r["debug"])
        out = SearchResult()
        out.empty = bool(r.get("empty"))
        rate = fx.rate(cur) if cur else None
        for it in (r.get("items") or [])[:20]:
            url = str(it.get("url", ""))
            if not url.startswith("https://") or not any(d in url.split("/")[2] for d in domains):
                continue
            title = str(it.get("title", ""))[:300]
            price = productmod.to_price(it.get("price"))
            item = {"site": site, "title": title, "price": price, "url": url}
            if cur:
                # 海外網站：標題轉繁體、價格換成台幣，備註寫原本的價格（不含運費、關稅）
                item.update(site=t("overseas_site", s=site), title=to_traditional(title), overseas=True,
                            price=round(price * rate[0]) if price else None,
                            extra_note=t("overseas_note", p=f"{price:g}" if price else "?", c=cur,
                                         approx=t("fx_approx") if rate[1] else ""))
            out.append(item)
        return out
    return fn


def _related(prod, title, s, price=None) -> bool:
    # 只看種類，不用價格篩選：同一種東西價差本來就可能很大（菜刀、紅酒）
    oc, cc = matcher.main_category(prod["name"]), matcher.main_category(title)
    if oc:
        return bool(oc & cc)
    return s >= 0.3


def _search_site(name, fn, queries, prod, log, failed, ext=False):
    """failed[name] 記錄沒有結果的原因：login / none（擴充沒回應）/ error / unread（讀不到商品）/ nomatch（沒有相同商品）"""
    best, raw, others, empty = {}, 0, {}, 0
    # 每組關鍵字都搜，合併結果（瀏覽器擴充每搜一次要開一個分頁，最多搜 3 組）
    for q in queries[:3] if ext else queries:
        try:
            items = fn(q)
        except NeedLogin:
            log(t("ext_login", site=name))
            failed[name] = "login"
            return []
        except NoExtension:
            log(t("ext_none", site=name))
            failed[name] = "none"
            return []
        except Exception as e:  # 單一網站失敗不影響其他網站
            failed[name] = "error"
            log(t("site_fail", site=name, e=type(e).__name__))
            return []
        raw += len(items)
        empty += bool(getattr(items, "empty", False))
        for it in items:
            if not it.get("title") or it["url"].rstrip("/") == prod["url"].rstrip("/"):
                continue
            s, note, kind = matcher.classify(prod, it["title"], it.get("price"))
            note = "; ".join(x for x in (note, it.get("extra_note", "")) if x)
            if s < SIMILAR:
                # 不相符的也先記下來：整個網站都沒有相符的商品時，列出最接近的幾筆讓使用者參考。
                # 只留同一種類的東西（搜「LINE FRIENDS 電動牙刷」搜到的電腦包、玩偶不列）
                if not _related(prod, it["title"], s, it.get("price")):
                    continue
                if it["url"] not in others or others[it["url"]]["_score"] < s:
                    others[it["url"]] = {**it, "_score": s, "note": note, "match": t("other_result"), "group": "other",
                                         "_same": False, "currency": "TWD", "in_stock": it.get("in_stock")}
                continue
            if it["url"] not in best or best[it["url"]]["_score"] < s:
                group = ("variant" if kind.startswith("variant") else kind if kind in ("samebrand", "samecat")
                         else "same" if s >= SAME else "similar")
                label = t(kind) if group in ("variant", "samebrand", "samecat") else t(group)
                best[it["url"]] = {**it, "_score": s, "note": note, "match": label, "group": group,
                                   "_same": group == "same", "currency": "TWD", "in_stock": it.get("in_stock")}
    ranked = sorted(best.values(), key=lambda v: (-v["_score"], v.get("price") or 1e12))
    if not ranked:
        failed[name] = "nomatch" if raw else "empty" if empty else "unread"
        if others:
            # 有搜到東西但沒有相符的：照樣列出最接近的 2 筆，備註寫哪裡不同（也保留「在瀏覽器看」連結）
            return sorted(others.values(), key=lambda v: -v["_score"])[:VARIANTS_PER_SITE]
    # 每個網站：相同／相近的最多 3 筆，同品牌不同容量的另外最多 2 筆
    main = [v for v in ranked if v["group"] in ("same", "similar")][:PER_SITE]
    by_price = lambda g: sorted((v for v in ranked if v["group"] == g), key=lambda v: v.get("price") or 1e12)
    return main + by_price("variant")[:VARIANTS_PER_SITE] + by_price("samebrand")[:VARIANTS_PER_SITE] + \
        by_price("samecat")[:VARIANTS_PER_SITE]


def google_candidates(bridge, prod, on, log) -> list:
    """用 Google 搜尋商品名稱（在使用者的瀏覽器），回傳第一頁裡支援的購物網站商品頁 [(網站, 網址)]。
    Google 要求驗證時跟其他網站一樣把分頁交給使用者，不會自動繞過。"""
    q = re.sub(r"\s+", " ", matcher.strip_tags(prod["name"])).strip()[:80]
    r = bridge.search(shops.GOOGLE, shops.GOOGLE_URL.format(q=quote(q)), kind="google")
    if r.get("status") == "login":
        log(t("google_login"))
        return []
    if r.get("status") != "ok":
        return []
    out, seen = [], {shops.url_key(prod["url"])}
    for it in r.get("items") or []:
        url = str(it.get("url", ""))
        site = shops.product_site(url)
        if site and on(site) and shops.url_key(url) not in seen:
            seen.add(shops.url_key(url))
            out.append((site, url))
    log(t("google_found", n=len(out)))
    return out


def google_check(bridge, prod, site, url):
    """進入 Google 找到的商品頁，讀出名稱和價格後再比對一次；相符才回傳結果。"""
    r = bridge.search(site, url, type="page")
    if r.get("status") != "ok" or not isinstance(r.get("page"), dict):
        return None
    final = str(r["page"].get("url") or url)
    p = productmod.extract(scraper.page_from_ext(final if final.startswith("https://") else url, r["page"]))
    if not p["name"]:
        return None
    s, note, kind = matcher.classify(prod, p["name"], p["price"])
    if s < SIMILAR:
        return None
    group = ("variant" if kind.startswith("variant") else kind if kind in ("samebrand", "samecat")
             else "same" if s >= SAME else "similar")
    label = t(kind) if group in ("variant", "samebrand", "samecat") else t(group)
    item = {"site": site, "title": p["name"][:300], "price": p["price"], "url": url}
    if site in shops.OVERSEAS:
        return None  # 海外商品頁的價格幣別不一定，先不列
    note = "; ".join(x for x in (note, t("google_note")) if x)
    return {**item, "_score": s, "note": note, "match": label, "group": group,
            "_same": group == "same", "currency": "TWD", "in_stock": None}


LOW_LOAD_SITES = 3  # 低強度搜索：一次最多同時查幾個網站


def compare(page: dict, log=print, bridge=None, sites=None, progress=None, low_load=False) -> dict:
    """sites：要搜尋的網站名稱（設定裡勾選的）；None = 全部。
    low_load：低強度搜索，一次最多同時查 LOW_LOAD_SITES 個網站（搜尋時間變長，搜到的東西一樣）。
    progress(phase, done, total)：給畫面顯示「請稍候」進度用。"""
    progress = progress or (lambda *a: None)
    on = (lambda name: True) if sites is None else (lambda name: name in sites)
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

    # momo、蝦皮交給瀏覽器擴充搜尋（原商品就在那個網站時也要搜，才找得到其他賣家）
    ext_sites = {}
    if bridge is not None:
        for name, tpl in shops.BROWSER_SEARCH.items():
            if on(name):
                ext_sites[name] = ext_searcher(bridge, name, tpl, shops.BROWSER_DOMAINS[name])
        if ext_sites:
            log(t("ext_searching", sites="、".join(ext_sites)))
    failed = {}
    workers = LOW_LOAD_SITES if low_load else len(shops.SHOPS) + len(ext_sites) + 1
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {name: ex.submit(_search_site, name, fn, queries, prod, log, failed)
                for name, (fn, _domain) in shops.SHOPS.items() if on(name)}
        futs.update({name: ex.submit(_search_site, name, fn, queries, prod, log, failed, True)
                     for name, fn in ext_sites.items()})
        # Google：搜尋商品名稱，第一頁有支援的購物網站商品頁就進去看（跟其他網站一起搜）
        gfut = ex.submit(google_candidates, bridge, prod, on, log) if bridge is not None and on(shops.GOOGLE) else None
        done = [0]
        progress("searching", 0, len(futs))

        def _one_done(_f):
            done[0] += 1
            progress("searching", done[0], len(futs))
        for f in futs.values():
            f.add_done_callback(_one_done)
        offers = []
        for name, f in futs.items():
            found = f.result()
            if failed.get(name) not in ("login", "none", "error"):
                log(t("site_found", site=name, n=len(found)))
            offers.extend(found)
        cands = gfut.result() if gfut else []
    have = {shops.url_key(o["url"]) for o in offers}
    cands = [c for c in cands if shops.url_key(c[1]) not in have][:shops.GOOGLE_PAGES]
    if cands:
        progress("checking", 0, len(cands))
        with ThreadPoolExecutor(max_workers=min(3, LOW_LOAD_SITES)) as ex:
            gf = [ex.submit(google_check, bridge, prod, site, url) for site, url in cands]
            added = 0
            for i, f in enumerate(gf):
                try:
                    o = f.result()
                except Exception:
                    o = None
                progress("checking", i + 1, len(cands))
                if o and shops.url_key(o["url"]) not in have:
                    have.add(shops.url_key(o["url"]))
                    offers.append(o)
                    added += 1
                    # 這個網站本來沒找到：Google 找到了，就不用再顯示「在瀏覽器搜尋」那列
                    if failed.get(o["site"]) in ("unread", "empty", "nomatch"):
                        failed.pop(o["site"], None)
                        offers[:] = [x for x in offers if not (x["site"] == o["site"] and x.get("group") == "other")]
        log(t("google_added", n=added))
    progress("organizing", len(futs), len(futs))
    for o in offers:
        o.pop("_score", None)
        o["_same"] = o.pop("_same", False)

    unitprice.annotate({"product": prod, "offers": offers})
    # 海外價格沒算運費、關稅，「最便宜」只從台灣網站選
    same = [o for o in offers if o["_same"] and o.get("price") and not o.get("overseas")]
    # 包裝數量不同時（例如整箱 vs 一袋），用單價找最便宜
    unit_same = [o for o in same if o.get("unit_pct") is not None]
    if unit_same and prod["price"] and any(
            unitprice.quantity(o["title"]) != unitprice.quantity(prod["name"]) for o in unit_same):
        best = min(unit_same, key=lambda o: o["unit_price"])
        u = unitprice.fmt_unit(best["unit_price"], best["unit"])
        pct = best["unit_pct"]
        summary = (t("sum_unit_cheaper", site=best["site"], u=u, p=f"{-pct:.0f}") if pct < -0.5
                   else t("sum_unit_orig_best", u=unitprice.fmt_unit(prod["unit_price"], prod["unit"])))
    elif same:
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
    elif any(o.get("group") != "other" for o in offers):
        summary = t("sum_similar_only")
    else:
        summary = t("sum_none")
    for o in offers:
        o.pop("_same", None)
    # 沒有結果的網站（沒裝擴充、要登入、讀不到、沒有相同商品）保留「在瀏覽器搜尋」連結，並註明原因
    links, reasons = {}, {}
    for name, tpl in shops.SEARCH_PAGES.items():
        if not on(name):
            continue
        if name in failed:
            reasons[name] = failed[name]
        elif name in shops.BROWSER_SEARCH and name not in ext_sites:
            reasons[name] = "none"
        else:
            continue
        links[name] = tpl.format(q=quote(queries[0]))
    return {"product": prod, "offers": offers, "summary": summary, "search_links": links, "link_reasons": reasons}
