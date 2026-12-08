"""暫時的診斷 3：東森 JSON 的商品欄位；friDay 等頁面穩定後的搜尋框。"""
import json, re, time, urllib.request
from urllib.parse import quote
from playwright.sync_api import sync_playwright
Q = "USB 隨身碟 64GB"
url = "https://www.etmall.com.tw/Search/Get?Keyword=" + quote(Q)
req = urllib.request.Request(url, headers={"User-Agent": "PriceCompare/1.3", "Accept": "application/json"})
d = json.loads(urllib.request.urlopen(req, timeout=20).read())
ps = d["SearchProductResult"]["products"]
print("count", len(ps))
print(json.dumps(ps[0], ensure_ascii=False))
for x in ps[:5]:
    print({k: v for k, v in x.items() if re.search(r"price|Price|title|pageLink|Stock|stock", k)})

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    pg = b.new_page(locale="zh-TW")
    try:
        pg.goto("https://ec-w.shopping.friday.tw/", timeout=30000, wait_until="commit")
    except Exception as e:
        print("goto", str(e)[:200])
    for i in range(6):
        time.sleep(5)
        try:
            print(i, pg.url, pg.title()[:50], pg.evaluate("() => document.body ? document.body.innerText.length : -1"))
            print("  inputs", pg.evaluate("() => [...document.querySelectorAll('input')].map(i => [i.type, i.name, i.id, i.placeholder].join('|')).slice(0,8)"))
            print("  links", pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href).filter(h => /search|keyword|product|pid/i.test(h)).slice(0,12)"))
        except Exception as e:
            print(i, "ERR", str(e)[:120])
    b.close()
