# 價格比對

貼上商品網址 → 程式讀取網頁（名稱、價格、規格）→ 自動到 PChome 24h、Yahoo購物中心 搜尋同一個商品（momo、蝦皮提供「在瀏覽器搜尋」連結） → 結果顯示在畫面上，並記錄到 Excel。

**預設不需要任何 API 金鑰**，可以直接分享給別人用。另有選用的「AI 模式」（自備 Claude API 金鑰，可搜任何網站、判斷更準）。

- Windows 桌面程式（主）：`app/`
- 瀏覽器擴充（輔，Chrome / Edge）：`extension/`
- 給一般使用者看的說明：`使用說明.txt`

## 兩種比價方式

| | 免費模式（預設） | AI 模式（選用） |
|---|---|---|
| 需要金鑰 | 不需要 | 需要自己的 Claude API 金鑰（付費） |
| 搜尋範圍 | PChome 24h、Yahoo購物中心（momo、蝦皮提供瀏覽器搜尋連結） | 整個網路，任何網站 |
| 判斷同款 | 依型號、規格、品牌、顏色自動比對 | AI 閱讀比對，較準 |
| 速度 | 約 10～30 秒 | 約 1～3 分鐘 |

切換方式：程式「設定」→「比價方式」。

## 做成 exe 分享給別人

使用者的電腦不需要裝 Python，只要拿到 exe。exe 要在 Windows 上產生，兩種方法：

1. **自己的 Windows 電腦打包一次**：裝 [Python 3.10+](https://www.python.org/downloads/)（勾選 Add to PATH），雙擊 `打包成exe.bat`，完成後在 `dist\價格比對.exe`。把 exe、`extension` 資料夾、`使用說明.txt` 一起壓縮分享即可。
2. **GitHub 自動打包**：把整個資料夾放到 GitHub 儲存庫，`.github/workflows/build-exe.yml` 會在 GitHub 的 Windows 主機上自動打包，到 Actions 頁面下載「價格比對-Windows」。

開發時也可以雙擊 `執行程式.bat` 直接執行（需 Python）。

## 結果記錄（Excel）

預設 `文件\價格比對紀錄.xlsx`，可在設定修改。

- 「查詢紀錄」：每查一次一列（原價、最低價、最低價網站、價差、結論）
- 「比價明細」：每個找到的商品一列（含網址連結、相同/相近、備註）
- Excel 開著時無法寫入，結果會先暫存，下次比價時自動補寫。

## 瀏覽器擴充

見 `使用說明.txt`。擴充把瀏覽器裡已載入的網頁送給桌面程式，所以蝦皮這類擋程式讀取、或價格由 JavaScript 產生的網站，用擴充送會比較準。擴充需要輸入程式「設定」裡的配對碼，其他網頁無法冒用。

## 已知限制

- momo、蝦皮、酷澎會擋程式讀取與搜尋，程式尊重這個限制，不會去繞過。這些網站的商品頁請在瀏覽器開啟後用擴充送進來（擴充會從畫面讀取商品名稱和價格）；搜尋這些網站則提供一鍵在瀏覽器開啟搜尋結果的連結。
- 購物網站改版後，對應網站的搜尋可能失效，修改 `app/shops.py` 中該網站的函式即可。
- 自動比對可能配錯，下單前請確認。

## 新增其他購物網站

在 `app/shops.py` 寫一個 `search_xxx(關鍵字)`，回傳 `[{site, title, price, url}]`，再加到最下面的 `SHOPS` 即可。

## 檔案結構

```
app/main.py          主畫面
app/scraper.py       讀取網頁
app/product.py       從網頁辨識商品（名稱、品牌、價格）
app/shops.py         各購物網站搜尋
app/matcher.py       判斷是不是同一個商品
app/compare_free.py  免費模式流程
app/ai.py            AI 模式（Claude API）
app/excel_log.py     寫入 Excel
app/local_server.py  接收瀏覽器擴充
app/config.py        設定檔（%APPDATA%\PriceCompare\config.json）
extension/           Chrome / Edge 擴充
```
