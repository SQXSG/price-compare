import json, re, requests, sys
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
H = {"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"}
def show(name, r):
    print(f"\n===== {name}: {r.status_code} {r.headers.get('content-type')} len={len(r.content)}")
    t = r.text
    print(t[:1500])
    return t
# momo search API
body = {"host":"momoshop","flag":"searchEngine","data":{"searchValue":"airpods pro","curPage":"1","priceS":"0","priceE":"9999999","searchType":"1"}}
try:
    t = show("momo api", requests.post("https://apisearch.momoshop.com.tw/momoSearchCloud/moec/textSearch", json=body, headers=H, timeout=20))
except Exception as e: print("momo api err", e)
# momo search page
for u in ["https://www.momoshop.com.tw/search/searchShop.jsp?keyword=airpods%20pro",
          "https://m.momoshop.com.tw/search.momo?searchKeyword=airpods%20pro"]:
    try:
        t = show(u, requests.get(u, headers=H, timeout=20))
        print("GoodsDetail links:", len(re.findall(r"i_code=\d+", t)), re.findall(r"i_code=\d+", t)[:5])
        for m in re.finditer(r"<script[^>]*>(.{0,200})", t[:200000]):
            pass
        idx = t.find("__NEXT_DATA__"); print("NEXT_DATA at", idx, t[idx:idx+800] if idx>=0 else "")
    except Exception as e: print(u, "err", e)
# momo product page: find i_code from the API or search
codes = re.findall(r"i_code=(\d+)", t) if 't' in dir() else []
for code in (codes[:1] or ["12345678"]):
    for u in [f"https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={code}", f"https://m.momoshop.com.tw/goods.momo?i_code={code}"]:
        try:
            t2 = show(u, requests.get(u, headers=H, timeout=20))
            print("ld+json:", re.findall(r'application/ld\+json[^>]*>(.{0,600})', t2, re.S)[:2])
            print("og:", re.findall(r'<meta[^>]+property="og:[^>]+>', t2)[:8])
            print("price hints:", re.findall(r'.{0,60}(?:price|Price|售價).{0,80}', t2)[:10])
        except Exception as e: print(u, "err", e)
# shopee
for u in ["https://shopee.tw/search?keyword=airpods", "https://shopee.tw/api/v4/search/search_items?keyword=airpods&limit=5&newest=0&by=relevancy&order=desc&page_type=search"]:
    try: show(u, requests.get(u, headers=H, timeout=20))
    except Exception as e: print(u, "err", e)
