"""價格比對 - Windows 桌面程式主畫面。"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk

import ai
import compare_free
import config
import excel_log
import local_server
import scraper
import shortcut


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = config.load()
        self.jobs: queue.Queue = queue.Queue()
        self.ui: queue.Queue = queue.Queue()
        self.pending = 0
        self.server = None

        root.title("價格比對")
        root.geometry("1000x640")
        root.minsize(760, 480)
        self._build()
        self._start_server()
        threading.Thread(target=self._worker, daemon=True).start()
        root.after(150, self._drain_ui)
        if sys.platform == "win32" and getattr(sys, "frozen", False) and not self.cfg.get("shortcut_asked"):
            root.after(800, self._first_run_shortcut)

    # ---------- 介面 ----------
    def _build(self):
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="商品網址：").pack(side="left")
        self.url_var = tk.StringVar()
        ent = ttk.Entry(top, textvariable=self.url_var)
        ent.pack(side="left", fill="x", expand=True, padx=4)
        ent.bind("<Return>", lambda e: self.submit())
        ttk.Button(top, text="開始比價", command=self.submit).pack(side="left", padx=2)
        ttk.Button(top, text="開啟 Excel", command=self.open_excel).pack(side="left", padx=2)
        ttk.Button(top, text="設定", command=self.open_settings).pack(side="left", padx=2)

        self.status = tk.StringVar(value="待命中")
        ttk.Label(self.root, textvariable=self.status, padding=(8, 0)).pack(fill="x")

        info = ttk.LabelFrame(self.root, text="原商品", padding=6)
        info.pack(fill="x", padx=8, pady=4)
        self.prod_var = tk.StringVar(value="（尚無結果）")
        ttk.Label(info, textvariable=self.prod_var, wraplength=960, justify="left").pack(fill="x")

        cols = ("site", "title", "price", "diff", "match", "stock", "note")
        heads = ("網站", "商品標題", "價格", "比原價", "相同/相近", "有貨", "備註")
        widths = (110, 330, 80, 80, 70, 50, 220)
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=8)
        self.tree = ttk.Treeview(frame, columns=cols, show="headings")
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_row)
        self.row_urls = {}

        ttk.Label(self.root, text="雙擊一列可開啟該網站", padding=(8, 2)).pack(fill="x")
        self.logbox = tk.Text(self.root, height=8, state="disabled", wrap="word")
        self.logbox.pack(fill="x", padx=8, pady=(0, 8))

    def log(self, msg: str):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def _set_status(self):
        self.status.set(f"處理中…（排隊 {self.pending} 筆）" if self.pending else "待命中")

    # ---------- 工作流程 ----------
    def submit(self, url: str | None = None, html: str = "", hint: dict | None = None):
        url = (url or self.url_var.get()).strip()
        if not url.startswith(("http://", "https://")):
            messagebox.showwarning("價格比對", "請輸入以 http:// 或 https:// 開頭的網址")
            return
        self.pending += 1
        self._set_status()
        self.log(f"加入排程：{url}")
        self.jobs.put({"url": url, "html": html, "hint": hint or {}})
        self.url_var.set("")

    def _worker(self):
        while True:
            job = self.jobs.get()
            say = lambda m: self.ui.put(("log", m))
            try:
                url = job["url"]
                if job.get("html"):
                    say("使用瀏覽器擴充傳來的網頁內容")
                    page = scraper.parse_html(job["html"], url)
                    page["fetch_error"] = ""
                    page["hint"] = job.get("hint") or {}
                else:
                    say("讀取網頁中…")
                    page = scraper.fetch_page(url)
                    if page["fetch_error"]:
                        say(f"程式無法直接讀取網頁（{page['fetch_error'][:80]}），改由 AI 讀取")
                if self.cfg.get("mode") == "ai":
                    say("AI 辨識商品並搜尋其他網站中（約 1~3 分鐘）…")
                    result = ai.compare(page, self.cfg, log=say)
                else:
                    say("搜尋其他網站中…")
                    result = compare_free.compare(page, log=say)
                ok, msg = excel_log.append_result(self.cfg["excel_path"], result)
                self.ui.put(("result", result))
                say(msg if ok else "⚠ " + msg)
            except (ai.AIError, compare_free.CompareError) as e:
                say(f"✖ 失敗：{e}")
            except Exception as e:  # 不讓背景執行緒因意外錯誤停止
                say(f"✖ 發生錯誤：{e}")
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
                elif kind == "done":
                    self.pending = max(0, self.pending - 1)
                    self._set_status()
                elif kind == "ext_job":
                    self.log(f"收到瀏覽器擴充：{val.get('title') or val['url']}")
                    self.submit(val["url"], val.get("html", ""), val.get("hint"))
                    self._bring_to_front()
        except queue.Empty:
            pass
        self.root.after(150, self._drain_ui)

    def show_result(self, r: dict):
        p = r.get("product", {})
        base = p.get("price")
        fmt = lambda v: "" if v is None else f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"
        specs = p.get("specs") or {}
        spec_txt = "；".join(f"{k}:{v}" for k, v in specs.items()) if isinstance(specs, dict) else str(specs)
        self.prod_var.set(
            f"{p.get('name', '')}　{p.get('brand', '')} {p.get('model', '')}\n"
            f"{p.get('site', '')} 價格：{fmt(base)} {p.get('currency', '')}　{spec_txt}\n"
            f"結論：{r.get('summary', '')}"
        )
        self.tree.delete(*self.tree.get_children())
        self.row_urls.clear()
        offers = sorted(r.get("offers", []), key=lambda o: (o.get("price") is None, o.get("price") or 0))
        for o in offers:
            price = o.get("price")
            diff = price - base if isinstance(price, (int, float)) and isinstance(base, (int, float)) else None
            diff_txt = "" if diff is None else ("+" if diff > 0 else "") + fmt(diff)
            stock = {True: "有", False: "無"}.get(o.get("in_stock"), "")
            iid = self.tree.insert("", "end", values=(
                o.get("site", ""), o.get("title", ""), fmt(price), diff_txt,
                o.get("match", ""), stock, o.get("note", "")))
            self.row_urls[iid] = o.get("url", "")
        for site, link in (r.get("search_links") or {}).items():
            iid = self.tree.insert("", "end", values=(
                site, "（這個網站不讓程式搜尋）點兩下在瀏覽器搜尋", "", "", "", "", ""), tags=("link",))
            self.row_urls[iid] = link
        self.tree.tag_configure("link", foreground="#0563C1")

    def _open_row(self, _e):
        sel = self.tree.selection()
        if sel and self.row_urls.get(sel[0], "").startswith("http"):
            webbrowser.open(self.row_urls[sel[0]])

    def open_excel(self):
        path = self.cfg["excel_path"]
        if not os.path.exists(path):
            messagebox.showinfo("價格比對", "還沒有紀錄，完成第一次比價後就會建立 Excel 檔。")
            return
        if sys.platform == "win32":
            os.startfile(path)  # noqa: 只在 Windows 上存在
        else:
            subprocess.Popen(["xdg-open", path])

    def _bring_to_front(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))

    # ---------- 桌面捷徑 ----------
    def make_shortcut(self, parent=None):
        try:
            path = shortcut.create()
            self.log(f"已建立桌面捷徑：{path}")
            messagebox.showinfo("價格比對", "已在桌面建立「價格比對」捷徑。", parent=parent or self.root)
        except Exception as e:
            messagebox.showerror("價格比對", f"建立捷徑失敗：{e}", parent=parent or self.root)

    def _first_run_shortcut(self):
        self.cfg["shortcut_asked"] = True
        config.save(self.cfg)
        if messagebox.askyesno("價格比對", "要在桌面建立「價格比對」捷徑嗎？\n（之後也可以在「設定」裡建立）"):
            self.make_shortcut()

    # ---------- 擴充伺服器 ----------
    def _start_server(self):
        try:
            self.server = local_server.start(
                int(self.cfg["port"]), lambda: self.cfg["token"], lambda j: self.ui.put(("ext_job", j)))
            self.log(f"瀏覽器擴充連線埠：127.0.0.1:{self.cfg['port']}（配對碼在「設定」裡）")
        except OSError as e:
            self.log(f"⚠ 無法開啟擴充連線埠 {self.cfg['port']}：{e}（可能程式已在執行，或到設定改連線埠）")

    # ---------- 設定 ----------
    def open_settings(self):
        w = tk.Toplevel(self.root)
        w.title("設定")
        w.transient(self.root)
        w.grab_set()
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        vars_ = {
            "mode": tk.StringVar(value=self.cfg.get("mode", "free")),
            "api_key": tk.StringVar(value=self.cfg["api_key"]),
            "model": tk.StringVar(value=self.cfg["model"]),
            "effort": tk.StringVar(value=self.cfg["effort"]),
            "excel_path": tk.StringVar(value=self.cfg["excel_path"]),
            "country": tk.StringVar(value=self.cfg["country"]),
            "max_searches": tk.StringVar(value=str(self.cfg["max_searches"])),
            "port": tk.StringVar(value=str(self.cfg["port"])),
        }
        r = 0

        def row(label, widget, extra=None):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=3)
            widget.grid(row=r, column=1, sticky="we", pady=3)
            if extra:
                extra.grid(row=r, column=2, padx=4)
            r += 1

        mf = ttk.Frame(f)
        ttk.Radiobutton(mf, text="免費（直接搜尋 PChome / Yahoo，momo / 蝦皮提供瀏覽器搜尋連結）", value="free",
                        variable=vars_["mode"]).pack(anchor="w")
        ttk.Radiobutton(mf, text="AI 模式（較聰明、可搜任何網站，需要自己的 Claude API 金鑰，會收費）",
                        value="ai", variable=vars_["mode"]).pack(anchor="w")
        row("比價方式", mf)
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="we", pady=6); r += 1
        ttk.Label(f, text="以下僅 AI 模式需要", foreground="gray").grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        row("Claude API 金鑰", ttk.Entry(f, textvariable=vars_["api_key"], show="•", width=50))
        ttk.Label(f, text="到 platform.claude.com 申請；留空則使用環境變數 ANTHROPIC_API_KEY",
                  foreground="gray").grid(row=r, column=1, sticky="w"); r += 1
        row("AI 模型", ttk.Combobox(f, textvariable=vars_["model"], values=config.MODELS))
        ttk.Label(f, text="opus 最準；sonnet 較便宜；haiku 最便宜", foreground="gray").grid(
            row=r, column=1, sticky="w"); r += 1
        row("思考深度", ttk.Combobox(f, textvariable=vars_["effort"], values=config.EFFORTS, state="readonly"))
        row("每次最多搜尋次數", ttk.Spinbox(f, from_=1, to=20, textvariable=vars_["max_searches"], width=6))
        row("搜尋地區（國家代碼）", ttk.Entry(f, textvariable=vars_["country"], width=6))

        def browse():
            p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                             initialfile=os.path.basename(vars_["excel_path"].get()))
            if p:
                vars_["excel_path"].set(p)
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="we", pady=6); r += 1
        row("Excel 紀錄檔", ttk.Entry(f, textvariable=vars_["excel_path"], width=50),
            ttk.Button(f, text="選擇…", command=browse))
        row("擴充連線埠", ttk.Entry(f, textvariable=vars_["port"], width=8))

        tok = ttk.Entry(f, width=30)
        tok.insert(0, self.cfg["token"])
        tok.configure(state="readonly")

        def copy_tok():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.cfg["token"])
        row("擴充配對碼", tok, ttk.Button(f, text="複製", command=copy_tok))
        f.columnconfigure(1, weight=1)

        def save():
            try:
                new = {k: v.get().strip() for k, v in vars_.items()}
                new["port"] = int(new["port"])
                new["max_searches"] = int(new["max_searches"])
            except ValueError:
                messagebox.showerror("設定", "連線埠和搜尋次數必須是數字", parent=w)
                return
            if new["mode"] == "ai" and not new["api_key"] and not os.environ.get("ANTHROPIC_API_KEY"):
                messagebox.showerror("設定", "AI 模式需要填入 Claude API 金鑰", parent=w)
                return
            port_changed = new["port"] != self.cfg["port"]
            self.cfg.update(new)
            config.save(self.cfg)
            if port_changed:
                messagebox.showinfo("設定", "連線埠已變更，重新開啟程式後生效，擴充的設定也要一起改。", parent=w)
            w.destroy()

        ttk.Button(f, text="建立桌面捷徑", command=lambda: self.make_shortcut(w)).grid(
            row=r, column=1, sticky="w", pady=(8, 0)); r += 1

        btns = ttk.Frame(f)
        btns.grid(row=r, column=0, columnspan=3, pady=(10, 0))
        ttk.Button(btns, text="儲存", command=save).pack(side="left", padx=4)
        ttk.Button(btns, text="取消", command=w.destroy).pack(side="left", padx=4)


def main():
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
