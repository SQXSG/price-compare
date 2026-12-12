"""價格比對 - Windows 桌面程式主畫面。"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk

import ai
import compare_free
import config
import excel_log
import ext_bridge
import local_server
import scraper
import shortcut
import updater
import shops
import unitprice
from version import VERSION
from i18n import t
import i18n


SITE = "https://sqxsg.github.io/price-compare/"


def app_dir() -> str:
    """安裝版是 exe 所在資料夾；原始碼執行時是專案資料夾。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def extension_dir() -> str:
    """擴充資料夾：安裝版在桌面（安裝程式記在 extension_path.txt），原始碼版在專案的 extension。"""
    try:
        with open(os.path.join(app_dir(), "extension_path.txt"), encoding="utf-8-sig") as f:
            p = f.read().strip()
            if p:
                return p
    except OSError:
        pass
    return os.path.join(app_dir(), "extension")


def open_path(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # noqa: 只在 Windows 上存在
    else:
        subprocess.Popen(["xdg-open", path])


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = config.load()
        i18n.init(self.cfg)
        config.save(self.cfg)
        self.jobs: queue.Queue = queue.Queue()
        self.ui: queue.Queue = queue.Queue()
        self.pending = 0
        self.server = None
        self._info_lock = threading.Lock()
        self.bridge = ext_bridge.Bridge(lambda: int(self.cfg["port"]), lambda: self.cfg.get("ext_tab_mode", "window"))

        root.title(f"{t('app_title')}  v{VERSION}")
        self._set_icon()
        root.geometry("1000x640")
        root.minsize(760, 480)
        self._build()
        self._start_server()
        root.after(1500, self._after_update)
        # 自動測試用：PC_AUTO_UPDATE=1 時不跳對話框，直接下載並安裝最新版（只在 CI 使用）
        if os.environ.get("PC_AUTO_UPDATE") == "1":
            root.after(500, self._auto_update_test)
        threading.Thread(target=self._worker, daemon=True).start()
        root.after(150, self._drain_ui)
        if sys.platform == "win32" and getattr(sys, "frozen", False) and not self.cfg.get("shortcut_asked") \
                and not i18n.installed():
            root.after(800, self._first_run_shortcut)

    # ---------- 介面 ----------
    def _build(self):
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text=t("url_label")).pack(side="left")
        self.url_var = tk.StringVar()
        ent = ttk.Entry(top, textvariable=self.url_var)
        ent.pack(side="left", fill="x", expand=True, padx=4)
        ent.bind("<Return>", lambda e: self.submit())
        ttk.Button(top, text=t("btn_compare"), command=self.submit).pack(side="left", padx=2)
        ttk.Button(top, text=t("btn_excel"), command=self.open_excel).pack(side="left", padx=2)
        ttk.Button(top, text=t("btn_settings"), command=self.open_settings).pack(side="left", padx=2)

        self.status = tk.StringVar(value=t("idle"))
        ttk.Label(self.root, textvariable=self.status, padding=(8, 0)).pack(fill="x")

        # 「請稍候」：搜尋、整理資料時顯示，讓使用者知道還在進行、做到哪裡
        bg = "#fff7d6"
        self.wait_box = tk.Frame(self.root, bg=bg, highlightbackground="#f0c36d", highlightthickness=1, padx=12, pady=8)
        self.wait_title = tk.Label(self.wait_box, bg=bg, fg="#92400e", font=("", 13, "bold"), anchor="w")
        self.wait_title.grid(row=0, column=0, sticky="w")
        self.wait_bar = ttk.Progressbar(self.wait_box, mode="indeterminate", length=240)
        self.wait_bar.grid(row=0, column=1, rowspan=2, padx=16, sticky="e")
        self.wait_detail = tk.Label(self.wait_box, bg=bg, fg="#7c5a10", anchor="w")
        self.wait_detail.grid(row=1, column=0, sticky="w")
        self.wait_box.columnconfigure(0, weight=1)
        self.wait_state = None  # {"start", "phase", "done", "total"}

        info = ttk.LabelFrame(self.root, text=t("orig_product"), padding=6)
        info.pack(fill="x", padx=8, pady=4)
        self.info_frame = info
        self.prod_var = tk.StringVar(value=t("no_result"))
        ttk.Label(info, textvariable=self.prod_var, wraplength=960, justify="left").pack(fill="x")

        # 排序：價格、價差可切換由低到高 ↑ / 由高到低 ↓；網站把同一個購物網排在一起
        self.sort_key, self.sort_asc = "price", True
        self.offers, self.links, self.base = [], {}, None
        bar = ttk.Frame(self.root, padding=(8, 2))
        bar.pack(fill="x")
        ttk.Label(bar, text=t("sort_by")).pack(side="left")
        self.sort_btns = {}
        for key in ("price", "diff", "site"):
            b = ttk.Button(bar, command=lambda k=key: self.set_sort(k))
            b.pack(side="left", padx=2)
            self.sort_btns[key] = b
        ttk.Label(bar, text=t("sort_hint"), foreground="#666").pack(side="left", padx=8)

        cols = ("site", "title", "price", "diff", "match", "stock", "note")
        heads = tuple(t(k) for k in ("col_site", "col_title", "col_price", "col_diff", "col_match", "col_stock", "col_note"))
        widths = (110, 280, 80, 140, 120, 50, 170)
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=8)
        self.tree = ttk.Treeview(frame, columns=cols, show="headings")
        for c, h, w in zip(cols, heads, widths):
            if c in ("price", "diff", "site"):
                self.tree.heading(c, text=h, command=lambda k=c: self.set_sort(k))
            else:
                self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_row)
        self.row_urls = {}
        self._sort_labels()

        # 表格下方：提示 + 「隱藏／顯示動作紀錄」。隱藏時表格變高，視窗大小不變
        lb = ttk.Frame(self.root, padding=(8, 2))
        lb.pack(fill="x")
        ttk.Label(lb, text=t("dbl_click")).pack(side="left")
        self.log_btn = ttk.Button(lb, command=self.toggle_log)
        self.log_btn.pack(side="right")
        self.logbox = tk.Text(self.root, height=8, state="disabled", wrap="word")
        self._show_log(not self.cfg.get("log_hidden"))

    def _show_log(self, show: bool):
        if show:
            self.logbox.pack(fill="x", padx=8, pady=(0, 8))
        else:
            self.logbox.pack_forget()
        self.log_btn.configure(text=t("log_hide" if show else "log_show"))

    def toggle_log(self):
        # 先把目前的視窗大小固定下來，隱藏／顯示時只改變表格的高度
        if self.root.state() == "normal":
            self.root.geometry(f"{self.root.winfo_width()}x{self.root.winfo_height()}")
        hidden = not self.cfg.get("log_hidden")
        self.cfg["log_hidden"] = hidden
        config.save(self.cfg)
        self._show_log(not hidden)

    def log(self, msg: str):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    # ---------- 請稍候 ----------
    def _wait_update(self, phase, done=0, total=0):
        if self.wait_state is None:
            self.wait_state = {"start": time.time()}
            self.wait_box.pack(fill="x", padx=8, pady=(4, 0), before=self.info_frame)
            self.wait_bar.start(12)
            self.root.after(1000, self._wait_tick)
        self.wait_state.update(phase=phase, done=done, total=total)
        self._wait_render()

    def _wait_render(self):
        w = self.wait_state
        if not w:
            return
        self.wait_title.configure(text=f"⏳ {t('wait_title')}　{t('wait_' + w['phase'])}…")
        parts = [t("wait_elapsed", s=int(time.time() - w["start"]))]
        if w["total"]:
            parts.append(t("wait_pages" if w["phase"] == "checking" else "wait_sites", d=w["done"], n=w["total"]))
        if w["phase"] == "searching":
            parts.append(t("wait_tip"))
        self.wait_detail.configure(text="　·　".join(parts))

    def _wait_tick(self):
        if self.wait_state:
            self._wait_render()
            self.root.after(1000, self._wait_tick)

    def _wait_stop(self):
        if self.wait_state:
            self.wait_state = None
            self.wait_bar.stop()
            self.wait_box.pack_forget()

    def _set_status(self):
        self.status.set(t("busy", n=self.pending) if self.pending else t("idle"))

    # ---------- 工作流程 ----------
    def submit(self, url: str | None = None, html: str = "", hint: dict | None = None):
        url = (url or self.url_var.get()).strip()
        if not url.startswith(("http://", "https://")):
            messagebox.showwarning(t("app_title"), t("bad_url"))
            return
        self.pending += 1
        self._set_status()
        self.log(t("queued", url=url))
        self.jobs.put({"url": url, "html": html, "hint": hint or {}})
        self.url_var.set("")

    def _worker(self):
        while True:
            job = self.jobs.get()
            say = lambda m: self.ui.put(("log", m))
            prog = lambda phase, d=0, n=0: self.ui.put(("progress", (phase, d, n)))
            try:
                prog("reading")
                url = job["url"]
                if job.get("html"):
                    say(t("use_ext_page"))
                    page = scraper.parse_html(job["html"], url)
                    page["fetch_error"] = ""
                    page["hint"] = job.get("hint") or {}
                else:
                    say(t("reading"))
                    page = scraper.fetch_page(url)
                    if page["fetch_error"]:
                        say(t("fetch_fail_ai", err=page['fetch_error'][:80]))
                if self.cfg.get("mode") == "ai":
                    say(t("ai_working"))
                    prog("ai")
                    result = ai.compare(page, self.cfg, log=say)
                else:
                    say(t("searching"))
                    result = compare_free.compare(page, log=say, bridge=self.bridge, sites=self.enabled_sites(),
                                                    progress=prog, low_load=bool(self.cfg.get("low_load")))
                unitprice.annotate(result)  # 算單價（AI 模式的結果也一樣）
                ok, msg = excel_log.append_result(self.cfg["excel_path"], result)
                self.ui.put(("result", result))
                say(msg if ok else "⚠ " + msg)
            except (ai.AIError, compare_free.CompareError) as e:
                say(t("failed", e=e))
            except Exception as e:  # 不讓背景執行緒因意外錯誤停止
                say(t("error", e=e))
                traceback.print_exc()
            finally:
                self.ui.put(("done", None))

    def _drain_ui(self):
        try:
            while True:
                kind, val = self.ui.get_nowait()
                if kind == "log":
                    self.log(val)
                elif kind == "result":
                    self.show_result(val)
                elif kind == "progress":
                    self._wait_update(*val)
                elif kind == "done":
                    self.pending = max(0, self.pending - 1)
                    self._set_status()
                    self._wait_stop()
                elif kind == "call":  # 背景執行緒要在畫面執行緒做的事
                    val()
                elif kind == "focus":
                    self._bring_to_front()
                elif kind == "ext_job":
                    self.log(t("ext_received", t=val.get('title') or val['url']))
                    self.submit(val["url"], val.get("html", ""), val.get("hint"))
                    self._bring_to_front()
        except queue.Empty:
            pass
        self.root.after(150, self._drain_ui)

    def show_result(self, r: dict):
        unitprice.annotate(r)
        p = r.get("product", {})
        base = p.get("price")
        fmt = lambda v: "" if v is None else f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
        specs = p.get("specs") or {}
        spec_txt = "；".join(f"{k}:{v}" for k, v in specs.items()) if isinstance(specs, dict) else str(specs)
        self.prod_var.set(
            f"{p.get('name', '')}　{p.get('brand', '')} {p.get('model', '')}\n"
            + t("price_line", site=p.get('site', ''), price=fmt(base), cur=p.get('currency', ''), specs=spec_txt)
            + (f"　{t('sort_unit')}：{unitprice.fmt_unit(p['unit_price'], p['unit'])}" if p.get("unit_price") else "") + "\n"
            + t("summary_line", s=r.get('summary', ''))
        )
        self.base = base
        self.offers = list(r.get("offers", []))
        self.links = r.get("search_links") or {}
        self.link_reasons = r.get("link_reasons") or {}
        self.render_rows()

    def _link_text(self, site):
        reason = getattr(self, "link_reasons", {}).get(site)
        return t("link_" + reason) if reason in ("login", "none", "unread", "nomatch", "error", "empty") else t("search_in_browser")

    def _diff(self, o):
        price, base = o.get("price"), self.base
        return price - base if isinstance(price, (int, float)) and isinstance(base, (int, float)) else None

    @staticmethod
    def _unit_key(o):
        """單價排序：能跟原商品比的用百分比；不能比的用單價本身；都沒有就排最後。"""
        if o.get("pct") is not None:
            return o["pct"]
        return o.get("unit_price")

    def _unit_text(self, o):
        """「0.226/抽 (+4%)」；看不出數量的商品顯示價差「+44 (+2%)」"""
        fmt = lambda v: f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
        pct = o.get("pct")
        pct_txt = "" if pct is None else f" ({pct:+.0f}%)"
        if o.get("unit_price") is not None:
            return unitprice.fmt_unit(o["unit_price"], o["unit"]) + pct_txt
        diff = self._diff(o)
        return "" if diff is None else ("+" if diff > 0 else "") + fmt(diff) + pct_txt

    def set_sort(self, key):
        """按同一個排序鈕切換方向；換一種排序時從「由低到高」開始。"""
        if key == self.sort_key:
            self.sort_asc = not self.sort_asc
        else:
            self.sort_key, self.sort_asc = key, True
        self._sort_labels()
        self.render_rows()

    def _sort_labels(self):
        names = {"price": t("col_price"), "diff": t("sort_unit"), "site": t("col_site")}
        arrow = "↑" if self.sort_asc else "↓"
        for k, b in self.sort_btns.items():
            if k == self.sort_key:
                b.configure(text=f"{names[k]} {arrow if k != 'site' else ('A→Z' if self.sort_asc else 'Z→A')}")
            else:
                b.configure(text=names[k])
        for k in ("price", "diff", "site"):
            col = {"price": "col_price", "diff": "col_diff", "site": "col_site"}[k]
            mark = ""
            if k == self.sort_key:
                mark = (" ↑" if self.sort_asc else " ↓") if k != "site" else " ≡"
            self.tree.heading(k, text=t(col) + mark)

    def _site_order(self):
        names = {o.get("site", "") for o in self.offers} | set(self.links)
        return sorted(names, reverse=not self.sort_asc)

    def sorted_offers(self):
        offers = self.offers
        price = lambda o: o.get("price") if isinstance(o.get("price"), (int, float)) else None
        if self.sort_key == "site":
            # 同一個購物網排在一起，網站裡面再由便宜到貴
            order = self._site_order()
            rank = {sname: i for i, sname in enumerate(order)}
            return sorted(offers, key=lambda o: (rank[o.get("site", "")], self._group(o), price(o) is None, price(o) or 0))
        val = price if self.sort_key == "price" else self._unit_key
        out = []
        # 先列相同／相近的商品，再列「同品牌・不同容量」，各自依選的方式排序
        for g in (0, 1, 2, 3, 4):
            part = [o for o in offers if self._group(o) == g]
            have = [o for o in part if val(o) is not None]
            none = [o for o in part if val(o) is None]  # 沒有價格的排在那一類最後
            out += sorted(have, key=val, reverse=not self.sort_asc) + none
        return out

    @staticmethod
    def _group(o):
        return {"variant": 1, "samebrand": 2, "samecat": 3, "other": 4}.get(o.get("group"), 0)

    def render_rows(self):
        fmt = lambda v: "" if v is None else f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
        self.tree.delete(*self.tree.get_children())
        self.row_urls.clear()
        rows = self.sorted_offers()
        if self.sort_key == "site":
            # 依網站排序時，「在瀏覽器搜尋」那一列也放進同一個網站的群組
            rows = [x for sname in self._site_order()
                    for x in [o for o in rows if o.get("site", "") == sname]
                    + ([("link", sname)] if sname in self.links else [])]
        else:
            rows = rows + [("link", sname) for sname in self.links]
        for o in rows:
            if isinstance(o, tuple):
                iid = self.tree.insert("", "end", values=(
                    o[1], self._link_text(o[1]), "", "", "", "", ""), tags=("link",))
                self.row_urls[iid] = self.links[o[1]]
                continue
            price = o.get("price")
            diff_txt = self._unit_text(o)
            stock = {True: t("yes"), False: t("no")}.get(o.get("in_stock"), "")
            iid = self.tree.insert("", "end", values=(
                o.get("site", ""), o.get("title", ""), fmt(price), diff_txt,
                o.get("match", ""), stock, o.get("note", "")), tags=("variant",) if self._group(o) else ())
            self.row_urls[iid] = o.get("url", "")
        self.tree.tag_configure("link", foreground="#0563C1")
        self.tree.tag_configure("variant", foreground="#6b7280")

    def _open_row(self, _e):
        sel = self.tree.selection()
        if sel and self.row_urls.get(sel[0], "").startswith("http"):
            webbrowser.open(self.row_urls[sel[0]])

    def open_excel(self):
        path = self.cfg["excel_path"]
        if not os.path.exists(path):
            messagebox.showinfo(t("app_title"), t("no_excel"))
            return
        open_path(path)

    def _bring_to_front(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))

    def enabled_sites(self) -> set:
        """設定裡勾選的網站；之後新增的網站沒有設定過時用預設值。"""
        saved = self.cfg.get("sites") or {}
        return {name for name, _g, default in shops.ALL_SITES if saved.get(name, default)}

    # ---------- 桌面捷徑 ----------
    def _set_icon(self):
        """視窗與工作列圖示（打包後從 exe 內的暫存資料夾讀）。"""
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        try:
            ico = os.path.join(base, "icon.ico")
            if sys.platform == "win32" and os.path.exists(ico):
                self.root.iconbitmap(default=ico)
            png = os.path.join(base, "icon.png")
            if os.path.exists(png):
                self._icon_img = tk.PhotoImage(file=png)
                self.root.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def make_shortcut(self, parent=None):
        try:
            path = shortcut.create()
            self.log(t("shortcut_made_log", p=path))
            messagebox.showinfo(t("app_title"), t("shortcut_made"), parent=parent or self.root)
        except Exception as e:
            messagebox.showerror(t("app_title"), t("shortcut_fail", e=e), parent=parent or self.root)

    def _first_run_shortcut(self):
        self.cfg["shortcut_asked"] = True
        config.save(self.cfg)
        if messagebox.askyesno(t("app_title"), t("ask_shortcut")):
            self.make_shortcut()

    def _ext_version(self) -> str:
        """安裝資料夾（桌面）裡擴充的版本號。擴充來拿工作時會帶回去，用來判斷要不要自動重新載入。"""
        if not self.cfg.get("ext_seen"):
            self.cfg["ext_seen"] = True  # 記住這台電腦有在用擴充（更新後才需要叫醒它重新載入）
            config.save(self.cfg)
        try:
            with open(os.path.join(extension_dir(), "manifest.json"), encoding="utf-8") as f:
                return str(json.load(f).get("version", ""))
        except (OSError, ValueError):
            return ""

    def _after_update(self):
        """剛更新完第一次打開：叫醒擴充一次，讓它載入桌面資料夾裡的新版檔案。"""
        last = self.cfg.get("last_version")
        if VERSION != "dev" and last != VERSION:
            self.cfg["last_version"] = VERSION
            config.save(self.cfg)
            if last and self.cfg.get("ext_seen") and self.server:
                self.log(t("update_done", v=VERSION))
                self.bridge.wake()

    # ---------- 檢查更新 ----------
    def check_update(self, parent):
        """問 GitHub 最新版本；有新版就詢問要不要更新。
        請擴充另開一個單獨的網頁視窗（跟搜尋一樣，不動使用者原本的 Chrome），版本查好就自動關閉；
        沒有擴充時不開瀏覽器，直接在對話框裡顯示更新內容。"""
        self.log(t("update_checking"))
        call = lambda fn: self.ui.put(("call", fn))
        info_win = {"id": None, "done": False}
        self._info_win = info_win

        def show_log():
            if not self.cfg.get("ext_seen"):
                return
            wid = self.bridge.open_window(SITE + "#changelog")
            with self._info_lock:
                info_win["id"] = wid
                late = info_win["done"]
            if late:  # 對話框已經關了才開好：馬上關掉
                self.bridge.close_window(wid)
        threading.Thread(target=show_log, daemon=True).start()

        def work():
            t0 = time.time()
            try:
                info = updater.latest()
                time.sleep(max(0.0, 1.5 - (time.time() - t0)))  # 網頁至少顯示一下再關，不會一閃而過
            except Exception as e:
                call(lambda: (self._close_info(info_win),
                              messagebox.showerror(t("check_update"), t("update_fail", e=e), parent=parent)))
                return
            # 版本查好了：另開的網頁馬上自動關閉，再問要不要更新（不用等使用者回答）
            call(lambda: (self._close_info(info_win), self._ask_update(parent, info)))
        threading.Thread(target=work, daemon=True).start()

    def _close_info(self, info_win):
        """關掉檢查更新時另開的更新日誌視窗。"""
        with self._info_lock:
            info_win["done"] = True
            wid, info_win["id"] = info_win["id"], None
        if wid is not None:
            threading.Thread(target=self.bridge.close_window, args=(wid,), daemon=True).start()

    def _ask_update(self, parent, info, info_win=None):
        try:
            self._ask_update_inner(parent, info)
        finally:
            if info_win is not None:
                self._close_info(info_win)

    def _ask_update_inner(self, parent, info):
        if not updater.is_newer(info["version"], VERSION):
            messagebox.showinfo(t("check_update"), t("update_latest", v=VERSION), parent=parent)
            return
        if not os.path.exists(os.path.join(app_dir(), "unins000.exe")):
            # 不是用安裝程式裝的（例如直接跑原始碼）：只能到網站下載
            messagebox.showinfo(t("check_update"), t("update_manual", v=info["version"]), parent=parent)
            return
        notes = re.sub(r"\n{3,}", "\n\n", (info.get("notes") or "").strip())
        notes = notes[:700] + ("…" if len(notes) > 700 else "")
        ask = t("update_ask", v=info["version"], cur=VERSION)
        if notes:
            ask = f"{ask}\n\n{t('update_notes')}\n{notes}"
        if not messagebox.askyesno(t("check_update"), ask, parent=parent):
            return
        dlg = tk.Toplevel(self.root)
        dlg.title(t("check_update"))
        dlg.transient(self.root)
        dlg.resizable(False, False)
        msg = tk.StringVar(value=t("update_downloading", p=0))
        ttk.Label(dlg, textvariable=msg, padding=(16, 12, 16, 4)).pack()
        bar = ttk.Progressbar(dlg, length=320, maximum=100)
        bar.pack(padx=16, pady=(0, 14))
        call = lambda fn: self.ui.put(("call", fn))

        def prog(done, total):
            pct = int(done * 100 / total) if total else 0
            call(lambda: (bar.configure(value=pct), msg.set(t("update_downloading", p=pct))))

        def work():
            try:
                path = updater.download(info, prog)
            except Exception as e:
                call(lambda: (dlg.destroy(), messagebox.showerror(t("check_update"), t("update_fail", e=e))))
                return
            call(lambda: self._install_update(path))
        threading.Thread(target=work, daemon=True).start()

    def _auto_update_test(self):
        os.environ.pop("PC_AUTO_UPDATE", None)  # 不要傳給裝好後重新打開的程式

        def work():
            info = updater.latest()
            path = updater.download(info)
            self.ui.put(("call", lambda: self._install_update(path)))
        threading.Thread(target=work, daemon=True).start()

    def _install_update(self, path):
        self.log(t("update_installing"))
        updater.run_installer(path)
        # 關閉程式，安裝程式才能覆蓋檔案；裝好後會自動重新打開。
        # 一定要確實結束整個程式：以前只關視窗，Windows 上程式還留在背景，安裝程式關不掉它就放棄安裝了
        self.root.after(200, self._exit_now)

    def _exit_now(self):
        try:
            self.root.destroy()
        finally:
            os._exit(0)

    # ---------- 解除安裝 ----------
    def uninstall(self, parent):
        unins = os.path.join(app_dir(), "unins000.exe")
        if not os.path.exists(unins):
            messagebox.showinfo(t("uninstall"), t("uninstall_missing"), parent=parent)
            open_path(app_dir())
            return
        if not messagebox.askyesno(t("uninstall"), t("uninstall_confirm"), parent=parent, icon="warning"):
            return
        # 先開移除擴充的教學，再啟動解除安裝程式並關閉本程式（程式開著無法刪除）
        webbrowser.open(SITE + "#remove")
        subprocess.Popen([unins], close_fds=True)
        self.root.after(200, self._exit_now)

    # ---------- 擴充伺服器 ----------
    def _start_server(self):
        try:
            self.server = local_server.start(
                int(self.cfg["port"]), lambda: self.cfg["token"], lambda j: self.ui.put(("ext_job", j)),
                trusted_ids=config.TRUSTED_EXTENSIONS, on_focus=lambda: self.ui.put(("focus", None)),
                bridge=self.bridge, ext_version=self._ext_version)
            self.log(t("ext_port", port=self.cfg['port']))
        except OSError as e:
            self.log(t("ext_port_fail", port=self.cfg['port'], e=e))

    # ---------- 設定 ----------
    def open_settings(self):
        w = tk.Toplevel(self.root)
        w.title(t("btn_settings"))
        w.transient(self.root)
        w.grab_set()
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        vars_ = {
            "lang": tk.StringVar(value=i18n.LANGS[i18n.current()]),
            "mode": tk.StringVar(value=self.cfg.get("mode", "free")),
            "api_key": tk.StringVar(value=self.cfg["api_key"]),
            "model": tk.StringVar(value=self.cfg["model"]),
            "effort": tk.StringVar(value=self.cfg["effort"]),
            "excel_path": tk.StringVar(value=self.cfg["excel_path"]),
            "country": tk.StringVar(value=self.cfg["country"]),
            "max_searches": tk.StringVar(value=str(self.cfg["max_searches"])),
            "port": tk.StringVar(value=str(self.cfg["port"])),
            "ext_tab_mode": tk.StringVar(value=self.cfg.get("ext_tab_mode", "window")),
        }
        # 設定分成三區：「一般」一直展開；「比價方式與搜尋網站」「Excel 與擴充連線」按標題才展開
        def section(title, opened):
            box = ttk.Frame(f)
            box.pack(fill="x", pady=(0, 6))
            body = ttk.Frame(box, padding=(14, 4, 0, 4))
            body.columnconfigure(1, weight=1)
            if opened is None:  # 固定展開
                ttk.Label(box, text=title, font=("", 10, "bold"), foreground="#305496").pack(anchor="w")
                body.pack(fill="x")
                return body
            head = tk.Label(box, font=("", 10, "bold"), fg="#305496", cursor="hand2", anchor="w")
            head.pack(fill="x")
            state = {"open": opened}

            def toggle(_e=None):
                state["open"] = not state["open"]
                draw()

            def draw():
                head.configure(text=("▼ " if state["open"] else "▶ ") + title)
                if state["open"]:
                    body.pack(fill="x")
                else:
                    body.pack_forget()
            head.bind("<Button-1>", toggle)
            draw()
            return body

        rows = {}

        def row(parent, label, widget, extra=None):
            r = rows.get(parent, 0)
            ttk.Label(parent, text=label).grid(row=r, column=0, sticky="nw", pady=3, padx=(0, 8))
            widget.grid(row=r, column=1, sticky="we", pady=3)
            if extra:
                extra.grid(row=r, column=2, padx=4)
            rows[parent] = r + 1

        def note(parent, text):
            r = rows.get(parent, 0)
            ttk.Label(parent, text=text, foreground="gray", wraplength=560, justify="left").grid(
                row=r, column=1, sticky="w")
            rows[parent] = r + 1

        def open_dir(p=None):
            p = p or app_dir()
            if os.path.isdir(p):
                open_path(p)
            else:
                messagebox.showerror(t("btn_settings"), t("folder_missing", p=p), parent=w)

        # ---- 一般：語言、工具、版本（一直展開） ----
        g = section(t("sec_general"), None)
        row(g, t("language"), ttk.Combobox(g, textvariable=vars_["lang"], values=list(i18n.LANGS.values()),
                                           state="readonly", width=14), None)
        g.grid_slaves(row=0, column=1)[0].grid_configure(sticky="w")
        # 低強度搜索（預設不勾）：一次最多查 3 個網站，電腦、網路比較不吃力
        low_var = tk.BooleanVar(value=bool(self.cfg.get("low_load", False)))
        ttk.Checkbutton(g, text=t("low_load"), variable=low_var).grid(row=rows[g], column=1, sticky="w")
        rows[g] += 1
        note(g, t("low_load_note"))
        tools = ttk.Frame(g)
        ttk.Button(tools, text=t("open_app_dir"), command=open_dir).pack(side="left", padx=(0, 4))
        ttk.Button(tools, text=t("open_ext_dir"), command=lambda: open_dir(extension_dir())).pack(side="left", padx=4)
        ttk.Button(tools, text=t("ext_guide"),
                   command=lambda: webbrowser.open(SITE + "#extension")).pack(side="left", padx=4)
        ttk.Button(tools, text=t("make_shortcut"), command=lambda: self.make_shortcut(w)).pack(side="left", padx=4)
        # 檢查更新用藍色、解除安裝用紅色，一眼就找得到
        tk.Button(tools, text=t("check_update"), command=lambda: self.check_update(w), bg="#2563eb", fg="white",
                  activebackground="#1d4ed8", activeforeground="white", relief="flat", padx=10,
                  cursor="hand2").pack(side="left", padx=4)
        tk.Button(tools, text=t("uninstall"), command=lambda: self.uninstall(w), bg="#dc2626", fg="white",
                  activebackground="#b91c1c", activeforeground="white", relief="flat", padx=10,
                  cursor="hand2").pack(side="left", padx=4)
        row(g, t("tools"), tools)
        ver = ttk.Label(g, text=t("version", v=VERSION), foreground="#0563C1", cursor="hand2")
        ver.grid(row=rows[g], column=1, sticky="w", pady=(2, 0)); rows[g] += 1
        ver.bind("<Button-1>", lambda e: webbrowser.open(SITE + "#changelog"))

        # ---- 比價方式與搜尋網站（選 AI 模式才顯示 AI 的設定） ----
        c = section(t("sec_compare"), False)
        mf = ttk.Frame(c)
        ttk.Radiobutton(mf, text=t("mode_free"), value="free", variable=vars_["mode"]).pack(anchor="w")
        ttk.Radiobutton(mf, text=t("mode_ai"), value="ai", variable=vars_["mode"]).pack(anchor="w")
        row(c, t("mode"), mf)
        ai = ttk.Frame(c, padding=(16, 0, 0, 6))  # 縮排，看得出是 AI 模式底下的設定
        ai.columnconfigure(1, weight=1)
        ai_row = rows[c]; rows[c] += 1
        row(ai, t("api_key"), ttk.Entry(ai, textvariable=vars_["api_key"], show="•", width=50))
        note(ai, t("api_key_hint"))
        row(ai, t("ai_model"), ttk.Combobox(ai, textvariable=vars_["model"], values=config.MODELS))
        note(ai, t("model_hint"))
        row(ai, t("effort"), ttk.Combobox(ai, textvariable=vars_["effort"], values=config.EFFORTS, state="readonly"))
        row(ai, t("max_searches"), ttk.Spinbox(ai, from_=1, to=20, textvariable=vars_["max_searches"], width=6))
        row(ai, t("country"), ttk.Entry(ai, textvariable=vars_["country"], width=6))

        def show_ai(*_):
            if vars_["mode"].get() == "ai":
                ai.grid(row=ai_row, column=0, columnspan=3, sticky="we")
            else:
                ai.grid_remove()
        vars_["mode"].trace_add("write", show_ai)
        show_ai()
        site_vars = {}
        sf = ttk.Frame(c)
        enabled = self.enabled_sites()
        srow = 0
        for group, label in (("tw", t("sites_tw")), ("overseas", t("sites_overseas")), ("extra", t("sites_extra"))):
            ttk.Label(sf, text=label, foreground="#305496").grid(row=srow, column=0, columnspan=5, sticky="w")
            srow += 1
            names = [n for n, g_, _d in shops.ALL_SITES if g_ == group]
            for i, name in enumerate(names):
                site_vars[name] = tk.BooleanVar(value=name in enabled)
                ttk.Checkbutton(sf, text=name, variable=site_vars[name]).grid(
                    row=srow + i // 5, column=i % 5, sticky="w", padx=(0, 8))
            srow += (len(names) + 4) // 5
        row(c, t("sites_label"), sf)
        note(c, t("sites_ext_hint"))
        tf = ttk.Frame(c)
        ttk.Radiobutton(tf, text=t("ext_tab_window"), value="window", variable=vars_["ext_tab_mode"]).pack(anchor="w")
        ttk.Radiobutton(tf, text=t("ext_tab_tab"), value="tab", variable=vars_["ext_tab_mode"]).pack(anchor="w")
        row(c, t("ext_tab_mode"), tf)

        # ---- Excel 與擴充連線 ----
        x = section(t("sec_advanced"), False)

        def browse():
            p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                             initialfile=os.path.basename(vars_["excel_path"].get()))
            if p:
                vars_["excel_path"].set(p)
        def clear_excel():
            path = vars_["excel_path"].get().strip() or self.cfg["excel_path"]
            if not os.path.exists(path):
                messagebox.showinfo(t("clear_excel"), t("clear_excel_none"), parent=w)
                return
            if not messagebox.askyesno(t("clear_excel"), t("clear_excel_ask", p=path), icon="warning", parent=w):
                return
            try:
                os.remove(path)
            except PermissionError:
                messagebox.showerror(t("clear_excel"), t("clear_excel_busy"), parent=w)
                return
            except OSError as e:
                messagebox.showerror(t("clear_excel"), t("error", e=e), parent=w)
                return
            self.log(t("clear_excel_done"))
            messagebox.showinfo(t("clear_excel"), t("clear_excel_done"), parent=w)
        row(x, t("excel_file"), ttk.Entry(x, textvariable=vars_["excel_path"], width=50),
            ttk.Button(x, text=t("browse"), command=browse))
        cl = tk.Frame(x)
        tk.Button(cl, text=t("clear_excel"), command=clear_excel, bg="#f59e0b", fg="white", activebackground="#d97706",
                  activeforeground="white", relief="flat", padx=10, pady=2).pack(side="left")
        ttk.Label(cl, text=t("clear_excel_hint"), foreground="#666").pack(side="left", padx=8)
        row(x, "", cl)
        cl.grid_configure(sticky="w")
        row(x, t("port"), ttk.Entry(x, textvariable=vars_["port"], width=8))
        x.grid_slaves(row=2, column=1)[0].grid_configure(sticky="w")
        tok = ttk.Entry(x, width=30)
        tok.insert(0, self.cfg["token"])
        tok.configure(state="readonly")

        def copy_tok():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.cfg["token"])
        row(x, t("token"), tok, ttk.Button(x, text=t("copy"), command=copy_tok))

        def save():
            try:
                new = {k: v.get().strip() for k, v in vars_.items()}
                new["lang"] = next(k for k, v in i18n.LANGS.items() if v == new["lang"])
                new["port"] = int(new["port"])
                new["max_searches"] = int(new["max_searches"])
            except ValueError:
                messagebox.showerror(t("btn_settings"), t("need_numbers"), parent=w)
                return
            new["low_load"] = bool(low_var.get())
            new["sites"] = {name: v.get() for name, v in site_vars.items()}
            if not any(new["sites"].values()):
                messagebox.showerror(t("btn_settings"), t("need_site"), parent=w)
                return
            if new["mode"] == "ai" and not new["api_key"] and not os.environ.get("ANTHROPIC_API_KEY"):
                messagebox.showerror(t("btn_settings"), t("need_key"), parent=w)
                return
            port_changed = new["port"] != self.cfg["port"]
            lang_changed = new["lang"] != i18n.current()
            self.cfg.update(new)
            config.save(self.cfg)
            if port_changed:
                messagebox.showinfo(t("btn_settings"), t("port_changed"), parent=w)
            if lang_changed:
                messagebox.showinfo(t("btn_settings"), i18n.T["lang_restart"][list(i18n.LANGS).index(new["lang"])], parent=w)
            w.destroy()

        btns = ttk.Frame(f)
        btns.pack(pady=(8, 0))
        ttk.Button(btns, text=t("save"), command=save).pack(side="left", padx=4)
        ttk.Button(btns, text=t("cancel"), command=w.destroy).pack(side="left", padx=4)


def already_running(port: int) -> bool:
    """程式已經開著（例如從擴充或捷徑重複開啟）：把原本的視窗帶到前面。"""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=1.5) as r:
            if json.loads(r.read()).get("app") != "PriceCompare":
                return False
        urllib.request.urlopen(f"http://127.0.0.1:{port}/focus", timeout=1.5).read()
        return True
    except Exception:
        return False


def main():
    # 只允許開一個視窗（從 pricecompare:// 連結開啟時也一樣）
    if already_running(int(config.load().get("port", 52525))):
        return
    if sys.platform == "win32":
        try:  # 高解析度螢幕字不模糊
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
