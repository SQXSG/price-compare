"""把比價結果寫進 Excel。檔案被 Excel 開著時先暫存，下次可寫入時自動補寫。"""
import json
import os
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from config import config_dir

SUMMARY_SHEET = "查詢紀錄"
DETAIL_SHEET = "比價明細"
SUMMARY_HEAD = ["時間", "商品名稱", "品牌", "型號", "原網站", "原價格", "幣別",
                "最低價", "最低價網站", "價差", "規格", "結論", "原網址"]
DETAIL_HEAD = ["時間", "商品名稱", "網站", "網站上的標題", "價格", "幣別",
               "比原價", "相同/相近", "有貨", "備註", "網址"]
WIDTHS = {"商品名稱": 40, "網站上的標題": 40, "規格": 40, "結論": 40, "原網址": 30, "網址": 30, "備註": 30}


def _pending_file() -> Path:
    return config_dir() / "pending_rows.json"


def _new_sheet(wb, title, head):
    ws = wb.create_sheet(title)
    ws.append(head)
    for i, h in enumerate(head, 1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
        c.alignment = Alignment(horizontal="center")
        ws.column_dimensions[c.column_letter].width = WIDTHS.get(h, 13)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def _open(path: str):
    if os.path.exists(path):
        wb = load_workbook(path)
    else:
        wb = Workbook()
        wb.remove(wb.active)
    ws_s = wb[SUMMARY_SHEET] if SUMMARY_SHEET in wb.sheetnames else _new_sheet(wb, SUMMARY_SHEET, SUMMARY_HEAD)
    ws_d = wb[DETAIL_SHEET] if DETAIL_SHEET in wb.sheetnames else _new_sheet(wb, DETAIL_SHEET, DETAIL_HEAD)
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
    ]
    details = []
    for o in offers:
        diff = (o["price"] - base) if isinstance(o.get("price"), (int, float)) and isinstance(base, (int, float)) else None
        stock = {True: "有", False: "無"}.get(o.get("in_stock"), "")
        details.append([
            when, p.get("name", ""), o.get("site", ""), o.get("title", ""), o.get("price"),
            o.get("currency", ""), diff, o.get("match", ""), stock, o.get("note", ""), o.get("url", ""),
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
            _link(ws_s, ws_s.max_row, len(SUMMARY_HEAD))
            for d in rows["details"]:
                ws_d.append(d)
                _link(ws_d, ws_d.max_row, len(DETAIL_HEAD))
        for ws in (ws_s, ws_d):
            ws.auto_filter.ref = ws.dimensions
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        wb.save(path)
    except PermissionError:
        pf.write_text(json.dumps(rows_list, ensure_ascii=False), encoding="utf-8")
        return False, "Excel 檔案正在被開啟，結果已暫存，關閉 Excel 後下次比價會自動補寫"
    if pf.exists():
        pf.unlink()
    extra = f"（含先前暫存的 {len(rows_list) - 1} 筆）" if len(rows_list) > 1 else ""
    return True, f"已寫入 Excel{extra}"
