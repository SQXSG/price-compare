"""介面多語系：繁體中文 zh_tw、English en、Tiếng Việt vi。
安裝程式會把使用者選的語言寫進 exe 旁邊的 language.txt；設定裡也可以切換。"""
import os
import sys

LANGS = {"zh_tw": "繁體中文", "en": "English", "vi": "Tiếng Việt"}
_lang = "zh_tw"

T = {
    "app_title": ("價格比對", "Price Compare", "So sánh giá"),
    "url_label": ("商品網址：", "Product URL:", "Link sản phẩm:"),
    "btn_compare": ("開始比價", "Compare", "So sánh"),
    "btn_excel": ("開啟 Excel", "Open Excel", "Mở Excel"),
    "btn_settings": ("設定", "Settings", "Cài đặt"),
    "idle": ("待命中", "Ready", "Sẵn sàng"),
    "busy": ("處理中…（排隊 {n} 筆）", "Working… ({n} in queue)", "Đang xử lý… (còn {n} trong hàng đợi)"),
    "orig_product": ("原商品", "Original product", "Sản phẩm gốc"),
    "no_result": ("（尚無結果）", "(no results yet)", "(chưa có kết quả)"),
    "sort_by": ("排序：", "Sort:", "Sắp xếp:"),
    "sort_hint": ("再按一次可切換　↑ 由低到高　↓ 由高到低", "Click again to flip   ↑ low to high   ↓ high to low",
                  "Nhấn lần nữa để đổi   ↑ thấp đến cao   ↓ cao đến thấp"),
    "col_site": ("網站", "Site", "Trang web"),
    "col_title": ("商品標題", "Product title", "Tên sản phẩm"),
    "col_price": ("價格", "Price", "Giá"),
    "col_diff": ("單價（比原商品）", "Unit price (vs. original)", "Đơn giá (so với gốc)"),
    "sort_unit": ("單價", "Unit price", "Đơn giá"),
    "col_match": ("相同/相近", "Same/Similar", "Giống/Tương tự"),
    "col_stock": ("有貨", "In stock", "Còn hàng"),
    "col_note": ("備註", "Note", "Ghi chú"),
    "dbl_click": ("雙擊一列可開啟該網站", "Double-click a row to open the site", "Nhấp đúp vào một dòng để mở trang web"),
    "bad_url": ("請輸入以 http:// 或 https:// 開頭的網址", "Please enter a URL starting with http:// or https://",
                "Vui lòng nhập link bắt đầu bằng http:// hoặc https://"),
    "queued": ("加入排程：{url}", "Queued: {url}", "Đã thêm vào hàng đợi: {url}"),
    "use_ext_page": ("使用瀏覽器擴充傳來的網頁內容", "Using the page sent by the browser extension",
                     "Dùng nội dung trang do tiện ích trình duyệt gửi"),
    "reading": ("讀取網頁中…", "Reading page…", "Đang đọc trang…"),
    "fetch_fail_ai": ("程式無法直接讀取網頁（{err}），改由 AI 讀取", "Could not read the page ({err}); AI will read it",
                      "Không đọc được trang ({err}); AI sẽ tự đọc"),
    "ai_working": ("AI 辨識商品並搜尋其他網站中（約 1~3 分鐘）…", "AI is identifying the product and searching (1–3 min)…",
                   "AI đang nhận diện sản phẩm và tìm kiếm (1–3 phút)…"),
    "searching": ("搜尋其他網站中…", "Searching other sites…", "Đang tìm trên các trang khác…"),
    "failed": ("✖ 失敗：{e}", "✖ Failed: {e}", "✖ Thất bại: {e}"),
    "error": ("✖ 發生錯誤：{e}", "✖ Error: {e}", "✖ Lỗi: {e}"),
    "ext_received": ("收到瀏覽器擴充：{t}", "Received from extension: {t}", "Nhận từ tiện ích: {t}"),
    "price_line": ("{site} 價格：{price} {cur}　{specs}", "{site} price: {price} {cur}  {specs}",
                   "Giá tại {site}: {price} {cur}  {specs}"),
    "summary_line": ("結論：{s}", "Summary: {s}", "Kết luận: {s}"),
    "yes": ("有", "Yes", "Có"),
    "no": ("無", "No", "Không"),
    "search_in_browser": ("（這個網站不讓程式搜尋）點兩下在瀏覽器搜尋", "(site blocks programs) double-click to search in browser",
                          "(trang chặn chương trình) nhấp đúp để tìm trong trình duyệt"),
    "link_login": ("（要登入或驗證）點兩下在瀏覽器完成後再比一次", "(login or verification needed) double-click to finish it in the browser",
                   "(cần đăng nhập hoặc xác minh) nhấp đúp để hoàn tất trong trình duyệt"),
    "link_none": ("（擴充沒有回應）點兩下在瀏覽器搜尋", "(no reply from the extension) double-click to search in browser",
                  "(tiện ích không phản hồi) nhấp đúp để tìm trong trình duyệt"),
    "link_unread": ("（讀不到搜尋結果）點兩下在瀏覽器搜尋", "(couldn't read the results) double-click to search in browser",
                    "(không đọc được kết quả) nhấp đúp để tìm trong trình duyệt"),
    "link_nomatch": ("（有搜到，但沒有相同的商品）點兩下看搜尋結果", "(searched, but no matching product) double-click to see the results",
                     "(đã tìm nhưng không có sản phẩm giống) nhấp đúp để xem kết quả"),
    "link_error": ("（網站連線失敗）點兩下在瀏覽器搜尋", "(couldn't reach the site) double-click to search in browser",
                   "(không kết nối được trang) nhấp đúp để tìm trong trình duyệt"),
    "no_excel": ("還沒有紀錄，完成第一次比價後就會建立 Excel 檔。", "No records yet. The Excel file is created after the first comparison.",
                 "Chưa có dữ liệu. File Excel sẽ được tạo sau lần so sánh đầu tiên."),
    "shortcut_made_log": ("已建立桌面捷徑：{p}", "Desktop shortcut created: {p}", "Đã tạo lối tắt trên màn hình: {p}"),
    "shortcut_made": ("已在桌面建立捷徑。", "A shortcut was created on the desktop.", "Đã tạo lối tắt trên màn hình."),
    "shortcut_fail": ("建立捷徑失敗：{e}", "Could not create shortcut: {e}", "Không tạo được lối tắt: {e}"),
    "ask_shortcut": ("要在桌面建立捷徑嗎？\n（之後也可以在「設定」裡建立）", "Create a desktop shortcut?\n(You can also do this later in Settings)",
                     "Tạo lối tắt trên màn hình?\n(Bạn cũng có thể làm sau trong Cài đặt)"),
    "ext_port": ("瀏覽器擴充連線埠：127.0.0.1:{port}（配對碼在「設定」裡）", "Extension port: 127.0.0.1:{port} (pairing code is in Settings)",
                 "Cổng tiện ích: 127.0.0.1:{port} (mã ghép nối trong Cài đặt)"),
    "ext_port_fail": ("⚠ 無法開啟擴充連線埠 {port}：{e}（可能程式已在執行，或到設定改連線埠）",
                      "⚠ Cannot open extension port {port}: {e} (the app may already be running; change the port in Settings)",
                      "⚠ Không mở được cổng {port}: {e} (có thể ứng dụng đang chạy; hãy đổi cổng trong Cài đặt)"),
    "mode": ("比價方式", "Mode", "Chế độ"),
    "mode_free": ("免費（直接搜尋 PChome、Yahoo、露天、東森，其他網站由瀏覽器擴充搜尋）",
                  "Free (searches PChome, Yahoo, Ruten, ETMall directly; other sites via the browser extension)",
                  "Miễn phí (tìm trực tiếp PChome, Yahoo, Ruten, ETMall; các trang khác qua tiện ích trình duyệt)"),
    "mode_ai": ("AI 模式（較聰明、可搜任何網站，需要自己的 Claude API 金鑰，會收費）",
                "AI mode (smarter, searches any site; needs your own Claude API key — paid)",
                "Chế độ AI (thông minh hơn, tìm mọi trang; cần Claude API key riêng — có tính phí)"),
    "ai_only": ("以下僅 AI 模式需要", "AI mode only", "Chỉ dành cho chế độ AI"),
    "api_key": ("Claude API 金鑰", "Claude API key", "Claude API key"),
    "api_key_hint": ("到 platform.claude.com 申請（付費）；留空則使用環境變數 ANTHROPIC_API_KEY",
                     "Get one at platform.claude.com (paid); leave empty to use ANTHROPIC_API_KEY",
                     "Đăng ký tại platform.claude.com (có phí); để trống để dùng ANTHROPIC_API_KEY"),
    "ai_model": ("AI 模型", "AI model", "Mô hình AI"),
    "model_hint": ("opus 最準；sonnet 較便宜；haiku 最便宜", "opus = most accurate; sonnet = cheaper; haiku = cheapest",
                   "opus = chính xác nhất; sonnet = rẻ hơn; haiku = rẻ nhất"),
    "effort": ("思考深度", "Thinking depth", "Mức độ suy nghĩ"),
    "max_searches": ("每次最多搜尋次數", "Max searches per run", "Số lần tìm tối đa"),
    "country": ("搜尋地區（國家代碼）", "Search region (country code)", "Khu vực tìm (mã quốc gia)"),
    "excel_file": ("Excel 紀錄檔", "Excel log file", "File Excel lưu kết quả"),
    "browse": ("選擇…", "Browse…", "Chọn…"),
    "port": ("擴充連線埠", "Extension port", "Cổng tiện ích"),
    "token": ("擴充配對碼", "Extension pairing code", "Mã ghép nối tiện ích"),
    "copy": ("複製", "Copy", "Sao chép"),
    "language": ("介面語言", "Language", "Ngôn ngữ"),
    "lang_restart": ("語言已變更，重新開啟程式後生效。", "Language changed. Restart the app to apply.",
                     "Đã đổi ngôn ngữ. Khởi động lại ứng dụng để áp dụng."),
    "need_numbers": ("連線埠和搜尋次數必須是數字", "Port and max searches must be numbers", "Cổng và số lần tìm phải là số"),
    "need_key": ("AI 模式需要填入 Claude API 金鑰", "AI mode needs a Claude API key", "Chế độ AI cần Claude API key"),
    "port_changed": ("連線埠已變更，重新開啟程式後生效，擴充的設定也要一起改。",
                     "Port changed. Restart the app and update the extension settings too.",
                     "Đã đổi cổng. Hãy khởi động lại ứng dụng và cập nhật cài đặt tiện ích."),
    "make_shortcut": ("建立桌面捷徑", "Create desktop shortcut", "Tạo lối tắt trên màn hình"),
    "open_app_dir": ("開啟程式資料夾", "Open app folder", "Mở thư mục ứng dụng"),
    "open_ext_dir": ("開啟擴充資料夾", "Open extension folder", "Mở thư mục tiện ích"),
    "ext_guide": ("擴充安裝教學", "Extension setup guide", "Hướng dẫn cài tiện ích"),
    "tools": ("工具", "Tools", "Công cụ"),
    "version": ("版本 {v}　·　到網站下載最新版", "Version {v}  ·  get the latest version on the website",
                "Phiên bản {v}  ·  tải bản mới nhất trên trang web"),
    "folder_missing": ("找不到資料夾：{p}", "Folder not found: {p}", "Không tìm thấy thư mục: {p}"),
    "uninstall": ("解除安裝", "Uninstall", "Gỡ cài đặt"),
    "uninstall_confirm": ("確定要解除安裝「價格比對」嗎？\n\n• 程式和桌面捷徑會被刪除\n• 你的 Excel 紀錄檔會保留\n• 瀏覽器擴充需要另外到 chrome://extensions 移除（網站有教學）",
                          "Uninstall Price Compare?\n\n• The app and desktop shortcut will be removed\n• Your Excel log is kept\n• Remove the browser extension separately at chrome://extensions (see the website guide)",
                          "Gỡ cài đặt So sánh giá?\n\n• Ứng dụng và lối tắt sẽ bị xóa\n• File Excel của bạn được giữ lại\n• Hãy gỡ tiện ích trình duyệt riêng tại chrome://extensions (xem hướng dẫn trên trang web)"),
    "uninstall_missing": ("這個版本不是用安裝程式安裝的，直接刪除程式資料夾即可。", "This copy wasn't installed with the installer; just delete the app folder.",
                          "Bản này không được cài bằng trình cài đặt; chỉ cần xóa thư mục ứng dụng."),
    "save": ("儲存", "Save", "Lưu"),
    "cancel": ("取消", "Cancel", "Hủy"),
    # 比價流程
    "identified": ("辨識商品：{name}", "Product: {name}", "Sản phẩm: {name}"),
    "keywords": ("搜尋關鍵字：{q}", "Search keywords: {q}", "Từ khóa tìm kiếm: {q}"),
    "no_price_warn": ("⚠ 原網頁讀不到價格，仍會搜尋其他網站", "⚠ No price found on the page; still searching other sites",
                      "⚠ Không tìm thấy giá trên trang; vẫn tìm trên các trang khác"),
    "ext_searching": ("請瀏覽器擴充搜尋 {sites}…", "Asking the browser extension to search {sites}…",
                      "Nhờ tiện ích trình duyệt tìm trên {sites}…"),
    "ext_login": ("{site}：網站要求登入或驗證，請在瀏覽器完成後再按一次比價",
                  "{site}: the site asks you to log in or verify. Finish it in the browser, then compare again",
                  "{site}: trang yêu cầu đăng nhập hoặc xác minh. Hãy hoàn tất trong trình duyệt rồi so sánh lại"),
    "ext_none": ("{site}：擴充沒有回應（沒安裝、瀏覽器沒開或逾時），改顯示搜尋連結",
                 "{site}: no reply from the extension (not installed, browser closed or timed out); showing a search link",
                 "{site}: tiện ích không phản hồi (chưa cài, trình duyệt chưa mở hoặc hết giờ); hiện liên kết tìm kiếm"),
    "ext_tab_mode": ("擴充搜尋網站時", "When the extension searches sites",
                     "Khi tiện ích tìm trên các trang"),
    "ext_tab_tab": ("在目前視窗開背景分頁", "Open a background tab in the current window",
                    "Mở tab nền trong cửa sổ hiện tại"),
    "ext_tab_window": ("另開一個新視窗搜尋，搜完自動關閉（預設）", "Open one new window, closed automatically when done (default)",
                       "Mở một cửa sổ mới, tự đóng khi xong (mặc định)"),
    "wait_title": ("請稍候…", "Please wait…", "Vui lòng chờ…"),
    "wait_reading": ("正在讀取商品頁面", "Reading the product page", "Đang đọc trang sản phẩm"),
    "wait_searching": ("正在搜尋各購物網站", "Searching shopping sites", "Đang tìm trên các trang mua sắm"),
    "wait_ai": ("AI 正在比價", "AI is comparing prices", "AI đang so sánh giá"),
    "wait_organizing": ("正在整理資料", "Organizing the results", "Đang tổng hợp dữ liệu"),
    "wait_elapsed": ("已經 {s} 秒", "{s} s so far", "Đã {s} giây"),
    "wait_sites": ("{d}/{n} 個網站完成", "{d}/{n} sites done", "Xong {d}/{n} trang"),
    "wait_tip": ("搜尋用的視窗會自己關閉，不用理它；結果出來會顯示在下面", "The search window closes by itself; results appear below",
                 "Cửa sổ tìm kiếm sẽ tự đóng; kết quả hiện bên dưới"),
    "overseas_site": ("{s}（海外）", "{s} (overseas)", "{s} (nước ngoài)"),
    "overseas_note": ("原價 {p} {c}{approx}，未含運費、關稅", "originally {p} {c}{approx}, excl. shipping and duties",
                      "giá gốc {p} {c}{approx}, chưa gồm phí ship và thuế"),
    "fx_approx": ("（匯率約略）", " (approx. rate)", " (tỷ giá ước tính)"),
    "sites_label": ("搜尋的網站", "Sites to search", "Trang web tìm kiếm"),
    "sites_tw": ("台灣", "Taiwan", "Đài Loan"),
    "sites_overseas": ("海外（價格換算台幣，未含運費）", "Overseas (converted to TWD, excl. shipping)",
                       "Nước ngoài (quy đổi TWD, chưa gồm phí ship)"),
    "sites_ext_hint": ("momo、蝦皮、樂天、博客來、friDay、淘寶需要瀏覽器擴充；淘寶要先在瀏覽器登入",
                       "momo, Shopee, Rakuten, Books.com.tw, friDay and Taobao need the browser extension; log in to Taobao in the browser first",
                       "momo, Shopee, Rakuten, Books.com.tw, friDay và Taobao cần tiện ích trình duyệt; hãy đăng nhập Taobao trong trình duyệt trước"),
    "need_site": ("請至少勾選一個網站", "Pick at least one site", "Hãy chọn ít nhất một trang"),
    "check_update": ("檢查更新", "Check for updates", "Kiểm tra cập nhật"),
    "update_checking": ("正在檢查新版本…", "Checking for a new version…", "Đang kiểm tra phiên bản mới…"),
    "update_latest": ("目前已經是最新版本（v{v}）。", "You have the latest version (v{v}).", "Bạn đang dùng phiên bản mới nhất (v{v})."),
    "update_ask": ("有新版本 v{v}（目前 v{cur}），更新內容已在網站打開。\n\n要現在更新嗎？程式會先關閉，裝好後自動重新打開；程式資料夾和桌面的擴充資料夾都會一起更新，Excel 紀錄與設定會保留。",
                   "Version v{v} is available (you have v{cur}). The changes are open on the website.\n\nUpdate now? The app closes, updates the app folder and the extension folder on your desktop, then opens again. Your Excel log and settings are kept.",
                   "Đã có phiên bản v{v} (bạn đang dùng v{cur}). Nội dung cập nhật đã mở trên trang web.\n\nCập nhật ngay? Ứng dụng sẽ đóng, cập nhật thư mục ứng dụng và thư mục tiện ích trên màn hình, rồi tự mở lại. File Excel và cài đặt được giữ nguyên."),
    "update_manual": ("有新版本 v{v}。這份程式不是用安裝程式安裝的，請到網站下載新版。",
                      "Version v{v} is available. This copy wasn't installed with the installer; download it from the website.",
                      "Đã có phiên bản v{v}. Bản này không cài bằng trình cài đặt; hãy tải từ trang web."),
    "update_downloading": ("正在下載新版… {p}%", "Downloading the new version… {p}%", "Đang tải phiên bản mới… {p}%"),
    "update_installing": ("正在安裝新版，程式會自動重新打開…", "Installing the new version; the app will reopen…",
                          "Đang cài phiên bản mới; ứng dụng sẽ tự mở lại…"),
    "update_fail": ("檢查或下載更新失敗：{e}\n可以到網站手動下載。", "Couldn't check or download the update: {e}\nYou can download it from the website.",
                    "Không kiểm tra hoặc tải được bản cập nhật: {e}\nBạn có thể tải từ trang web."),
    "update_done": ("已更新到 v{v}，正在讓瀏覽器擴充載入新版…", "Updated to v{v}; reloading the browser extension…",
                    "Đã cập nhật lên v{v}; đang tải lại tiện ích trình duyệt…"),
    "sec_general": ("一般", "General", "Chung"),
    "sec_compare": ("比價方式與搜尋網站", "Compare mode and sites", "Chế độ so sánh và trang web"),
    "sec_advanced": ("Excel 與擴充連線", "Excel and extension connection", "Excel và kết nối tiện ích"),
    "site_found": ("{site}：找到 {n} 筆", "{site}: {n} found", "{site}: tìm thấy {n}"),
    "site_fail": ("{site} 搜尋失敗（{e}）", "{site} search failed ({e})", "Tìm trên {site} thất bại ({e})"),
    "err_browser_only": ("{site} 不讓程式直接讀取。請在瀏覽器打開這個商品頁，點擴充圖示「送這個網頁去比價」",
                         "{site} blocks programs. Open the product page in your browser and use the extension's \"Send this page\" button",
                         "{site} chặn chương trình. Hãy mở trang sản phẩm trong trình duyệt và dùng nút \"Gửi trang này\" của tiện ích"),
    "err_no_name": ("讀不到商品名稱。這個網站可能需要登入或擋程式讀取，請改用瀏覽器擴充傳送",
                    "Could not find the product name. The site may need login or block programs — send it with the browser extension",
                    "Không đọc được tên sản phẩm. Trang có thể cần đăng nhập hoặc chặn chương trình — hãy gửi bằng tiện ích trình duyệt"),
    "sum_cheaper": ("{site} 最便宜，比原網站便宜 {d} 元", "{site} is cheapest, {d} less than the original",
                    "{site} rẻ nhất, rẻ hơn trang gốc {d}"),
    "sum_same": ("{site} 與原網站同價", "{site} has the same price as the original", "{site} cùng giá với trang gốc"),
    "sum_unit_cheaper": ("{site} 單價最便宜（{u}），比原網站便宜 {p}%", "{site} has the lowest unit price ({u}), {p}% cheaper than the original",
                         "{site} có đơn giá thấp nhất ({u}), rẻ hơn trang gốc {p}%"),
    "sum_unit_orig_best": ("原網站的單價最便宜（{u}）", "The original site has the lowest unit price ({u})",
                           "Trang gốc có đơn giá thấp nhất ({u})"),
    "sum_orig_best": ("原網站最便宜；其他網站最低是 {site}，貴 {d} 元", "The original is cheapest; next is {site}, {d} more",
                      "Trang gốc rẻ nhất; tiếp theo là {site}, đắt hơn {d}"),
    "sum_lowest": ("其他網站最低價：{site} {p} 元", "Lowest elsewhere: {site} {p}", "Giá thấp nhất nơi khác: {site} {p}"),
    "sum_similar_only": ("沒找到完全相同的商品，列出相近商品供參考", "No exact match; similar products listed",
                         "Không có sản phẩm giống hệt; liệt kê sản phẩm tương tự"),
    "sum_none": ("其他網站沒有找到相同或相近的商品", "No same or similar products found elsewhere",
                 "Không tìm thấy sản phẩm giống hoặc tương tự"),
    "same": ("相同", "Same", "Giống"),
    "similar": ("相近", "Similar", "Tương tự"),
    # 比對備註
    "n_model": ("型號不同", "different model", "khác mẫu"),
    "n_brand": ("品牌可能不同", "brand may differ", "có thể khác hãng"),
    "n_color": ("顏色不同", "different color", "khác màu"),
    "n_version": ("版本可能不同", "version may differ", "có thể khác phiên bản"),
    "n_capacity": ("容量不同：{s}", "different capacity: {s}", "khác dung lượng: {s}"),
    "n_material": ("材質不同：{m}", "different material: {m}", "khác chất liệu: {m}"),
    "n_style": ("款式不同：{s}", "different style: {s}", "khác kiểu: {s}"),
    "n_gender": ("男女款不同", "men's / women's differs", "khác nam / nữ"),
    "n_bundle": ("可能是多入組或套組", "may be a multi-pack or set", "có thể là combo nhiều cái"),
    "variant_nb": ("不同規格", "Other spec", "Khác thông số"),
    "variant_cap_nb": ("不同容量", "Other size", "Khác dung lượng"),
    "variant": ("同品牌・不同規格", "Same brand, other spec", "Cùng hãng, khác thông số"),
    "variant_cap": ("同品牌・不同容量", "Same brand, other size", "Cùng hãng, khác dung lượng"),
    "n_spec": ("規格不同：{s}", "different spec: {s}", "khác thông số: {s}"),
    "n_category": ("商品種類不同", "different kind of product", "khác loại sản phẩm"),
    "n_accessory": ("可能是配件", "may be an accessory", "có thể là phụ kiện"),
    "n_price": ("價格差異過大", "price too different", "giá chênh lệch quá lớn"),
    # Excel
    "excel_saved": ("已寫入 Excel", "Saved to Excel", "Đã lưu vào Excel"),
    "excel_saved_pending": ("已寫入 Excel（含先前暫存的 {n} 筆）", "Saved to Excel (including {n} pending)",
                            "Đã lưu vào Excel (gồm {n} kết quả chờ)"),
    "excel_locked": ("Excel 檔案正在被開啟，結果已暫存，關閉 Excel 後下次比價會自動補寫",
                     "The Excel file is open; the result was kept and will be saved next time after you close Excel",
                     "File Excel đang mở; kết quả được giữ lại và sẽ lưu lần sau khi bạn đóng Excel"),
}

_IDX = {"zh_tw": 0, "en": 1, "vi": 2}


def installed() -> bool:
    """由安裝程式安裝（安裝程式會建立桌面捷徑，程式就不用再問）。"""
    return bool(_install_lang())


def _install_lang() -> str:
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(base, "language.txt"), encoding="utf-8") as f:
            v = f.read().strip().lower()
            return v if v in LANGS else ""
    except OSError:
        return ""


def init(cfg: dict) -> str:
    """決定語言：設定檔 → 安裝時選的 → 繁中。"""
    global _lang
    inst = _install_lang()
    if inst and cfg.get("lang_installed") != inst:
        # 重新安裝時選了新語言：以安裝程式的選擇為準
        cfg["lang"] = cfg["lang_installed"] = inst
    _lang = cfg.get("lang") or inst or "zh_tw"
    if _lang not in LANGS:
        _lang = "zh_tw"
    return _lang


def current() -> str:
    return _lang


def t(key: str, **kw) -> str:
    row = T.get(key)
    if not row:
        return key
    s = row[_IDX[_lang]]
    return s.format(**kw) if kw else s
