"""暫時的診斷：用真的瀏覽器打開各網站搜尋頁，跑擴充的 readResults，並列出頁面載入的 JSON 介面。"""
import json, re, sys, time
from urllib.parse import quote
from playwright.sync_api import sync_playwright

src = open("extension/search.js", encoding="utf-8").read()
fn = re.search(r"\nfunction readResults\(max\) \{.*?\n\}\n", src, re.S).group(0)
Q = "USB 隨身碟 64GB"
SITES = {
    "博客來": "https://search.books.com.tw/search/query/key/{q}/cat/all",
    "friDay": "https://ec-w.shopping.friday.tw/aisearch?keyword={q}",
    "東森": "https://www.etmall.com.tw/Search?keyword={q}",
    "樂天": "https://www.rakuten.com.tw/search/{q}/",
}
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(locale="zh-TW", viewport={"width": 1280, "height": 900})
    for name, tpl in SITES.items():
        pg = ctx.new_page()
        apis = []
        def on_resp(r, apis=apis):
            ct = r.headers.get("content-type", "")
            if "json" in ct and r.request.resource_type in ("xhr", "fetch"):
                try:
                    body = r.text()[:300]
                except Exception:
                    body = "?"
                apis.append((r.request.method, r.url[:220], r.status, body.replace("\n", " ")))
        pg.on("response", on_resp)
        print(f"\n===== {name}")
        try:
            pg.goto(tpl.format(q=quote(Q)), timeout=30000, wait_until="domcontentloaded")
        except Exception as e:
            print("goto error", e)
        res = None
        for i in range(15):
            time.sleep(1)
            try:
                res = pg.evaluate(f"({fn.strip()})(10)")
            except Exception as e:
                res = {"err": str(e)[:200]}
                continue
            if res.get("items") and len(res["items"]) >= 5:
                break
        print("final url:", pg.url, "title:", pg.title()[:80])
        print(json.dumps(res, ensure_ascii=False)[:3500])
        print("-- json apis:")
        for a in apis[:25]:
            print("  ", a)
        try:
            html = pg.content()
            print("-- html len", len(html))
            for m in re.findall(r'href="([^"]{5,140})"', html)[:80]:
                print("   link", m)
        except Exception:
            pass
        pg.close()
    b.close()
