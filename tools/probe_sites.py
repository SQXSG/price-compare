"""暫時的診斷 2：friDay 正確的搜尋網址、東森搜尋結果的 JSON 能不能由程式直接讀。"""
import json, re, time, urllib.request
from urllib.parse import quote
from playwright.sync_api import sync_playwright

src = open("extension/search.js", encoding="utf-8").read()
fn = re.search(r"\nfunction readResults\(max\) \{.*?\n\}\n", src, re.S).group(0)
Q = "USB 隨身碟 64GB"

print("===== 東森 JSON")
url = "https://www.etmall.com.tw/Search/Get?Keyword=" + quote(Q)
try:
    req = urllib.request.Request(url, headers={"User-Agent": "PriceCompare/1.3", "Accept": "application/json"})
    body = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    print(url, "->", len(body), body[:1500])
except Exception as e:
    print(url, "ERR", e)

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(locale="zh-TW", viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    print("\n===== friDay")
    for home in ["https://shopping.friday.tw/", "https://ec-w.shopping.friday.tw/"]:
        try:
            pg.goto(home, timeout=30000, wait_until="domcontentloaded")
            time.sleep(6)
            print(home, "->", pg.url, pg.title()[:60])
            print(" inputs", pg.evaluate("() => [...document.querySelectorAll('input')].map(i => [i.type, i.name, i.id, i.placeholder].join('|')).slice(0,10)"))
            print(" forms", pg.evaluate("() => [...document.querySelectorAll('form')].map(f => f.action + ' ' + f.method)"))
            print(" links", pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href).filter(h => /search|keyword|product|pid/i.test(h)).slice(0,20)"))
            box = pg.query_selector("input[type=search], input[placeholder], input[type=text]")
            if box:
                box.fill(Q); box.press("Enter"); time.sleep(8)
                print(" after search url:", pg.url)
                print(" read:", json.dumps(pg.evaluate(f"({fn.strip()})(10)"), ensure_ascii=False)[:2500])
        except Exception as e:
            print(home, "ERR", str(e)[:300])
    b.close()
