import requests, re, json, sys
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
H={"User-Agent":UA,"Accept-Language":"zh-TW,zh;q=0.9,en;q=0.8","Accept":"text/html,application/json,*/*"}
q="羅技 G502"
from urllib.parse import quote
T=[("ruten_api","https://rtapi.ruten.com.tw/api/search/v3/index.php/core/prod?q="+quote(q)+"&type=direct&sort=rnk%2Fdc&offset=1&limit=10"),
   ("ruten_html","https://www.ruten.com.tw/find/?q="+quote(q)),
   ("rakuten","https://www.rakuten.com.tw/search/"+quote(q)+"/"),
   ("books","https://search.books.com.tw/search/query/key/"+quote(q)+"/cat/all"),
   ("friday","https://shopping.friday.tw/ec2/search?keyword="+quote(q)),
   ("etmall","https://www.etmall.com.tw/Search?keyword="+quote(q)),
   ("taobao","https://s.taobao.com/search?q="+quote(q))]
for name,u in T:
    try:
        r=requests.get(u,headers=H,timeout=20,allow_redirects=True)
        t=r.text
        print(f"### {name} status={r.status_code} final={r.url[:120]} len={len(t)} ctype={r.headers.get('content-type')}")
        print("  title:", (re.search(r"<title[^>]*>(.*?)</title>",t,re.S) or [None,""])[1][:100].strip() if "<title" in t else "")
        print("  G502 count:", t.count("G502"), " $ count:", t.count("$"))
        i=t.find("G502"); 
        for m in list(re.finditer("G502",t))[:3]:
            print("  ctx:", repr(t[max(0,m.start()-300):m.start()+300]))
        for k in ["__NEXT_DATA__","__INITIAL_STATE__","window.__","application/ld+json","goodsInfo","productList","prod_id"]:
            if k in t: print("  has", k, t.count(k))
    except Exception as e:
        print(f"### {name} ERR {e}")
