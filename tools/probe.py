import requests, re, json
from urllib.parse import quote
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
H={"User-Agent":UA,"Accept-Language":"zh-TW,zh;q=0.9,en;q=0.8"}
q="羅技 G502"
r=requests.get("https://rtapi.ruten.com.tw/api/search/v3/index.php/core/prod?q="+quote(q)+"&type=direct&sort=rnk%2Fdc&offset=1&limit=5",headers=H,timeout=20)
print("### ruten search", r.text[:1500])
try:
    ids=[x["Id"] for x in r.json().get("Rows",[])][:5]
    r2=requests.get("https://rtapi.ruten.com.tw/api/prod/v2/index.php/prod?id="+",".join(ids),headers=H,timeout=20)
    print("### ruten prod", r2.status_code, r2.text[:2500])
except Exception as e: print("ruten detail err", e)
r=requests.get("https://www.etmall.com.tw/Search?keyword="+quote(q),headers=H,timeout=20); t=r.text
for m in list(re.finditer("G502",t))[3:9]:
    print("### etmall ctx", repr(t[max(0,m.start()-700):m.start()+500]))
for k in ["n-price","price","/i/","productUrl","ProductID","goodId"]:
    print("etmall has",k,t.count(k))
r=requests.get("https://ec-w.shopping.friday.tw/aisearch?keyword="+quote(q),headers=H,timeout=20)
print("### friday", r.text[:2600])
