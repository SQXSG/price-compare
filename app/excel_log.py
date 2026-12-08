"""把比價結果寫進 Excel。檔案被 Excel 開著時先暫存，下次可寫入時自動補寫。"""
import json
import os
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from config import config_dir

from i18n import current, t

SHEETS = {  # 語言 → (查詢紀錄, 比價明細)
    "zh_tw": ("查詢紀錄", "比價明細"),
    "en": ("Searches", "Offers"),
    "vi": ("Lịch sử tìm", "Chi tiết giá"),
}
HEADS = {
    "zh_tw": (["時間", "商品名稱", "品牌", "型號", "原網站", "原價格", "幣別", "最低價", "最低價網站", "價差", "規格", "結論", "原網址"],
              ["時間", "商品名稱", "網站", "網站上的標題", "價格", "幣別", "比原價", "相同/相近", "有貨", "備註", "網址"]),
    "en": (["Time", "Product", "Brand", "Model", "Original site", "Original price", "Currency", "Lowest price",
            "Lowest at", "Difference", "Specs", "Summary", "Original URL"],
           ["Time", "Product", "Site", "Title on site", "Price", "Currency", "vs. original", "Same/Similar",
            "In stock", "Note", "URL"]),
    "vi": (["Thời gian", "Sản phẩm", "Hãng", "Mẫu", "Trang gốc", "Giá gốc", "Tiền tệ", "Giá thấp nhất",
            "Nơi rẻ nhất", "Chênh lệch", "Thông số", "Kết luận", "Link gốc"],
           ["Thời gian", "Sản phẩm", "Trang web", "Tên trên trang", "Giá", "Tiền tệ", "So với giá gốc",
            "Giống/Tương tự", "Còn hàng", "Ghi chú", "Link"]),
}
# 1.2.4 新增的欄位放在最後面，舊的 Excel 檔也能直接接著寫
EXTRA = {
    "zh_tw": (["原商品單價", "單位"], ["總數量", "單價", "單位", "單價比原商品(%)"]),
    "en": (["Original unit price", "Unit"], ["Total quantity", "Unit price", "Unit", "Unit price vs. original (%)"]),
    "vi": (["Đơn giá gốc", "Đơn vị"], ["Tổng số lượng", "Đơn giá", "Đơn vị", "Đơn giá so với gốc (%)"]),
}
for _k in HEADS:
    HEADS[_k] = (HEADS[_k][0] + EXTRA[_k][0], HEADS[_k][1] + EXTRA[_k][1])
SUMMARY_WIDTHS = [17, 40, 13, 13, 13, 11, 8, 11, 15, 10, 40, 40, 30, 12, 8]
DETAIL_WIDTHS = [17, 40, 15, 40, 11, 8, 11, 12, 8, 30, 30, 10, 10, 8, 14]
SUMMARY_COLS, DETAIL_COLS = 13, 11  # 網址所在的欄（加超連結用）


def _pending_file() -> Path:
    return config_dir() / "pending_rows.json"


def _style_head(ws, head, widths, start=1):
    for i in range(start, len(head) + 1):
        c = ws.cell(row=1, column=i, value=head[i - 1])
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
        c.alignment = Alignment(horizontal="center")
        ws.column_dimensions[c.column_letter].width = widths[i - 1]


def _new_sheet(wb, title, head, widths):
    ws = wb.create_sheet(title)
    _style_head(ws, head, widths)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _open(path: str):
    if os.path.exists(path):
        wb = load_workbook(path)
    else:
        wb = Workbook()
        wb.remove(wb.active)
    # 已經有任何語言的工作表就沿用，避免換語言後分成兩份
    found = next((names for names in SHEETS.values() if names[0] in wb.sheetnames and names[1] in wb.sheetnames), None)
    if found:
        ws_s, ws_d = wb[found[0]], wb[found[1]]
        # 舊檔案缺新欄位的標題就補上（用原本工作表的語言）
        lang = next(k for k, v in SHEETS.items() if v == found)
        for ws, head, widths in ((ws_s, HEADS[lang][0], SUMMARY_WIDTHS), (ws_d, HEADS[lang][1], DETAIL_WIDTHS)):
            have = sum(1 for c in ws[1] if c.value not in (None, ""))
            if have < len(head):
                _style_head(ws, head, widths, start=have + 1)
        return wb, ws_s, ws_d
    lang = current()
    ws_s = _new_sheet(wb, SHEETS[lang][0], HEADS[lang][0], SUMMARY_WIDTHS)
    ws_d = _new_sheet(wb, SHEETS[lang][1], HEADS[lang][1], DETAIL_WIDTHS)
    return wb, ws_s, ws_d


def build_rows(result: dict, when: datetime | None = None) -> dict:
    when = (when or datetime.now()).strftime("%Y-%m-%d %H:%M")
    p = result.get("product", {})
    offers = result.get("offers", [])
    base = p.get("price")
    priced = [o for o in offers if isinstance(o.get("price"), (int, float))]
    best = min(priced, key=lambda o: o["price"]) if priced else None
    specs = p.get("specs") or {}
    spec_txt = "；".join(f"{k}:{v}" for k, v in specs.items()) if isinstance(specs, dict) else str(specs)
    summary = [
        when, p.get("name", ""), p.get("brand", ""), p.get("model", ""), p.get("site", ""),
        base, p.get("currency", ""),
        best["price"] if best else None, best.get("site", "") if best else "",
        (best["price"] - base) if best and isinstance(base, (int, float)) else None,
        spec_txt, result.get("summary", ""), p.get("url", ""),
        round(p["unit_price"], 4) if p.get("unit_price") else None, p.get("unit", "") if p.get("unit_price") else "",
    ]
    details = []
    for o in offers:
        diff = (o["price"] - base) if isinstance(o.get("price"), (int, float)) and isinstance(base, (int, float)) else None
        stock = {True: t("yes"), False: t("no")}.get(o.get("in_stock"), "")
        details.append([
            when, p.get("name", ""), o.get("site", ""), o.get("title", ""), o.get("price"),
            o.get("currency", ""), diff, o.get("match", ""), stock, o.get("note", ""), o.get("url", ""),
            round(o["price"] / o["unit_price"]) if o.get("unit_price") else None,
            round(o["unit_price"], 4) if o.get("unit_price") else None, o.get("unit") or "",
            round(o["unit_pct"], 1) if o.get("unit_pct") is not None else None,
        ])
    return {"summary": summary, "details": details}


def _link(ws, row, col):
    c = ws.cell(row=row, column=col)
    if isinstance(c.value, str) and c.value.startswith("http"):
        c.hyperlink = c.value
        c.font = Font(color="0563C1", underline="single")


def append_result(path: str, result: dict) -> tuple[bool, str]:
    """寫入 Excel。回傳 (是否成功, 訊息)。失敗時資料會暫存，不會遺失。"""
    rows_list = []
    pf = _pending_file()
    if pf.exists():
        try:
            rows_list = json.loads(pf.read_text(encoding="utf-8"))
        except ValueError:
            rows_list = []
    rows_list.append(build_rows(result))
    try:
        wb, ws_s, ws_d = _open(path)
        for rows in rows_list:
            ws_s.append(rows["summary"])
            _link(ws_s, ws_s.max_row, SUMMARY_COLS)
            for d in rows["details"]:
                ws_d.append(d)
                _link(ws_d, ws_d.max_row, DETAIL_COLS)
        for ws in (ws_s, ws_d):
            ws.auto_filter.ref = ws.dimensions
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        wb.save(path)
    except PermissionError:
        pf.write_text(json.dumps(rows_list, ensure_ascii=False), encoding="utf-8")
        return False, t("excel_locked")
    if pf.exists():
        pf.unlink()
    if len(rows_list) > 1:
        return True, t("excel_saved_pending", n=len(rows_list) - 1)
    return True, t("excel_saved")
