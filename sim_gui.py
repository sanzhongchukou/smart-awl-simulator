# -*- coding: utf-8 -*-
"""S7-200 SMART AWL 仿真器 GUI v2 —— 对齐 信必达西门子PLC仿真器 界面
页签: 总览/内存监控/变量管理/程序监控/报文日志/连接管理/运行日志/系统设置
内核: 直接解释原工程 AWL (逻辑与原工程一致)
"""
import os, glob, sys, threading, time, re, datetime
import tkinter as tk
from tkinter import ttk, messagebox
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator import Interpreter
import ladder_view
import ladder_editor, ladder_editor_ui

BASE = r"C:\Users\Administrator\Desktop\医药箱徐"
AWL = os.path.join(BASE, "awl_export")
PROJ = os.path.join(BASE, "医药箱111.s7proj")

def addr_for_interp(a):
    """s7proj地址 -> 解释器地址 (DB1.DBBn->VBn 等)"""
    m = re.match(r"DB1\.DB([BWX])(\d+)(?:\.(\d+))?", a)
    if m:
        t, n, bit = m.group(1), m.group(2), m.group(3)
        pre = {"B": "VB", "W": "VW", "X": "V"}[t]
        return f"{pre}{n}" + (f".{bit}" if bit else "")
    return a

class App:
    def __init__(self):
        self.it = Interpreter()
        self.it.load(sorted(glob.glob(os.path.join(AWL, "*.awl"))))
        # 变量表(名称/地址/类型) 来自 s7proj WatchItems
        import json
        with open(PROJ, "rb") as f:
            _raw = f.read()
        for _enc in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                proj = json.loads(_raw.decode(_enc)); break
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
        else:
            proj = json.loads(_raw.decode("gb18030", errors="replace"))
        self.watch = [(w["Name"], w["Address"], w.get("Type", "")) for w in proj.get("WatchItems", [])]
        self.addr2name = {}
        for _n, _a, _t in self.watch:
            self.addr2name[addr_for_interp(_a)] = _n
        self.running = False
        self.scan_count = 0
        self.start_time = None
        self.forces = {}   # addr -> 值 (每扫描压入)
        self.selected_addr = None  # 点触选中(高亮), 不直接改值
        self._lad_last = 0.0
        self._lad_dirty = True
        self._prev_rlo = {}
        self.root = tk.Tk()
        self.root.title("信必达西门子PLC仿真器 v4.1.6 — 医药箱111 (AWL内核)")
        self.root.geometry("1500x850")
        self._build()
        self._refresh()

    # ---------- 界面 ----------
    def _build(self):
        self._topbar()
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=4, pady=2)
        self._tab_overview()
        self._tab_mem()
        self._tab_var()
        self._tab_prog()
        self._tab_edit()
        self._tab_msg()
        self._tab_conn()
        self._tab_runlog()
        self._tab_sys()
        self._statusbar()

    def _topbar(self):
        t = ttk.Frame(self.root); t.pack(side="top", fill="x", padx=6, pady=4)
        ttk.Label(t, text="S7 仿真器", font=("Microsoft YaHei", 12, "bold")).pack(side="left")
        ttk.Label(t, text="CPU:").pack(side="left", padx=(12,2))
        ttk.Combobox(t, values=["S7-200Smart"], width=12, state="readonly").pack(side="left")
        ttk.Label(t, text="端口:").pack(side="left", padx=(8,2))
        self.port = tk.Entry(t, width=6); self.port.insert(0, "102"); self.port.pack(side="left")
        ttk.Label(t, text="PDU 240").pack(side="left", padx=6)
        self.btn_run = ttk.Button(t, text="▶ 启动仿真", command=self.toggle)
        self.btn_run.pack(side="left", padx=8)
        ttk.Button(t, text="⏹ 停止", command=self.stop).pack(side="left", padx=2)

    def _statusbar(self):
        self.status = tk.StringVar(value="已停止 · 监听— · 客户端0 · 请求0 · 读0/写0 · 收发0B · 运行0秒")
        ttk.Label(self.root, textvariable=self.status, relief="sunken", anchor="w").pack(side="bottom", fill="x")

    def _tab_overview(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="总览")
        self.ov = {}
        for key, lab in [("run","运行状态"),("scan","扫描次数"),("sec","运行秒"),("cycle","周期ms"),("err","错误")]:
            row = ttk.Frame(f); row.pack(fill="x", padx=10, pady=4)
            ttk.Label(row, text=lab, width=10).pack(side="left")
            self.ov[key] = ttk.Label(row, text="--"); self.ov[key].pack(side="left")

    def _tab_mem(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="内存监控")
        cols = ("名称","地址","类型","当前值")
        self.mem_tree = ttk.Treeview(f, columns=cols, show="headings")
        for c,w in zip(cols,(180,140,80,100)):
            self.mem_tree.heading(c, text=c); self.mem_tree.column(c, width=w)
        vs = ttk.Scrollbar(f, orient="vertical", command=self.mem_tree.yview)
        self.mem_tree.configure(yscroll=vs.set)
        self.mem_tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="left", fill="y")
        self._mem_vals = {}
        for name, addr, typ in self.watch:
            iid = self.mem_tree.insert("", "end", values=(name, addr, typ, "--"))
            self._mem_vals[iid] = addr

    def _tab_var(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="变量管理")
        ttk.Label(f, text="变量监视 (点位自动采用 · 共%d个)" % len(self.watch)).pack(anchor="w", padx=8, pady=4)
        cols = ("名称","地址","类型","当前值")
        self.var_tree = ttk.Treeview(f, columns=cols, show="headings")
        for c,w in zip(cols,(180,140,80,100)):
            self.var_tree.heading(c, text=c); self.var_tree.column(c, width=w)
        vs = ttk.Scrollbar(f, orient="vertical", command=self.var_tree.yview)
        self.var_tree.configure(yscroll=vs.set)
        self.var_tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="left", fill="y")
        self._var_vals = {}
        for name, addr, typ in self.watch:
            iid = self.var_tree.insert("", "end", values=(name, addr, typ, "--"))
            self._var_vals[iid] = (name, addr)

    def _build_force(self, f):
        # 符号+强制 合一表
        ttk.Label(f, text="符号/强制 (选中行操作):").pack(anchor="w", padx=2)
        box = ttk.Frame(f); box.pack(fill="both", expand=True, padx=2, pady=2)
        self.force_tree = ttk.Treeview(box, columns=("符号", "地址", "当前值"), show="headings")
        for c, w in zip(("符号", "地址", "当前值"), (150, 100, 70)):
            self.force_tree.heading(c, text=c); self.force_tree.column(c, width=w)
        vs = ttk.Scrollbar(box, orient="vertical", command=self.force_tree.yview)
        self.force_tree.configure(yscroll=vs.set)
        self.force_tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="left", fill="y")
        self._force_rows = []
        for name, addr, typ in self.watch:
            iid = self.force_tree.insert("", "end", values=(name, addr, "--"))
            self._force_rows.append((iid, addr))
        self.force_tree.bind("<<TreeviewSelect>>", lambda e: self._force_show())
        self.force_tree.bind("<ButtonRelease-1>", lambda e: self._force_show())
        # 控制区
        ctrl = ttk.Frame(f); ctrl.pack(fill="x", padx=2, pady=2)
        ttk.Label(ctrl, text="当前值:").pack(anchor="w")
        self.force_cur = tk.StringVar(value="--")
        ttk.Label(ctrl, textvariable=self.force_cur, font=("Consolas", 12)).pack(anchor="w")
        ttk.Label(ctrl, text="写入值:").pack(anchor="w", pady=(6, 0))
        self.force_val = tk.StringVar(value="1")
        ttk.Entry(ctrl, textvariable=self.force_val, width=10).pack(anchor="w")
        bf = ttk.Frame(ctrl); bf.pack(anchor="w", pady=6)
        ttk.Button(bf, text="置ON(1)", command=lambda: self._force_set(1)).pack(side="left", padx=2)
        ttk.Button(bf, text="置OFF(0)", command=lambda: self._force_set(0)).pack(side="left", padx=2)
        ttk.Button(bf, text="写入值", command=self._force_write).pack(side="left", padx=2)
        ttk.Button(bf, text="解除", command=self._force_clear).pack(side="left", padx=2)
        ttk.Button(bf, text="全解除", command=self._force_clear_all).pack(side="left", padx=2)
        ttk.Label(ctrl, text="已强制:").pack(anchor="w", pady=(6, 0))
        self.force_active = tk.Text(ctrl, height=6, width=28)
        self.force_active.pack(anchor="w")

    def _sel_addr(self):
        sel = self.force_tree.selection()
        if not sel: return None
        vals = self.force_tree.item(sel[0], "values")
        return vals[1] if len(vals) > 1 else None

    def _force_show(self):
        a = self._sel_addr()
        if a:
            self.selected_addr = a
            self.force_cur.set(str(self._read(a)))
            self._draw_sel_highlight()
        self.force_active.delete("1.0", "end")
        for addr, v in self.forces.items():
            self.force_active.insert("end", f"{addr} = {v}\n")

    def _force_set(self, val):
        a = self._sel_addr()
        if not a: return
        self.forces[a] = val
        self._lad_dirty = True
        self._apply_one(a, val)
        self._force_show()

    def _force_write(self):
        a = self._sel_addr()
        if not a: return
        try:
            v = int(self.force_val.get())
        except ValueError:
            return
        self.forces[a] = v
        self._lad_dirty = True
        self._apply_one(a, v)
        self._force_show()

    def _apply_one(self, addr, val):
        m = self.it.mem
        a = addr_for_interp(addr)
        try:
            if "." in a: m.set_bit(a, 1 if val else 0)
            elif a.startswith("VW"): m.set_word(a, int(val))
            else: m.set_byte(a, int(val))
        except Exception:
            pass

    def _force_clear(self):
        a = self._sel_addr()
        if a and a in self.forces: del self.forces[a]
        self._force_show()

    def _force_clear_all(self):
        self.forces = {}
        self._force_show()

    def _tab_prog(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="程序监控")
        bar = ttk.Frame(f); bar.pack(fill="x", padx=6, pady=4)
        ttk.Button(bar, text="启动", command=self.toggle).pack(side="left", padx=2)
        ttk.Button(bar, text="停止", command=self.stop).pack(side="left", padx=2)
        ttk.Label(bar, text="周期ms:").pack(side="left", padx=(8,2))
        self.cyc = tk.IntVar(value=50)
        ttk.Spinbox(bar, from_=1, to=1000, width=6, textvariable=self.cyc).pack(side="left")
        ttk.Label(bar, text="块:").pack(side="left", padx=(8,2))
        blocks = ["OB1"] + sorted([b for b in self.it.blocks if b != "OB1"])
        self.blk = tk.StringVar(value="OB1")
        cb = ttk.Combobox(bar, values=blocks, textvariable=self.blk, width=12, state="readonly")
        cb.pack(side="left"); cb.bind("<<ComboboxSelected>>", lambda e: (setattr(self, "_lad_dirty", True), self._render_ladder()))
        self.blk_cb = cb
        ttk.Button(bar, text="刷新梯形图", command=self._render_ladder).pack(side="left", padx=6)
        ttk.Button(bar, text="加载AWL文件夹…", command=self._load_awl_folder).pack(side="left", padx=6)
        ttk.Label(bar, text=" 缩放:").pack(side="left", padx=(8,2))
        self.zoom = tk.DoubleVar(value=1.0)
        zoom_cb = ttk.Combobox(bar, values=["0.8", "1.0", "1.2", "1.5", "2.0"], textvariable=self.zoom, width=5, state="readonly")
        zoom_cb.pack(side="left"); zoom_cb.bind("<<ComboboxSelected>>", lambda e: self._render_ladder())
        # 左: 强制+符号表合一 (选中变量操作)
        left = ttk.Frame(f); left.pack(side="left", fill="both", padx=4, pady=2)
        self._build_force(left)
        wrap = ttk.Frame(f); wrap.pack(side="left", fill="both", expand=True, padx=6, pady=4)
        # 画布容器 + 两个滚动条
        canvas_frame = ttk.Frame(wrap); canvas_frame.pack(fill="both", expand=True)
        self.ladder_canvas = tk.Canvas(canvas_frame, background="white")
        vsb = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.ladder_canvas.yview)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.ladder_canvas.xview)
        self.ladder_canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.ladder_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        self.ladder_hits = []
        self.ladder_canvas.bind("<Button-1>", self._ladder_click)
        self._render_ladder()

    def _tab_msg(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="报文日志")
        self.msg = tk.Text(f, height=10); self.msg.pack(fill="both", expand=True)

    def _tab_conn(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="连接管理")
        self.conn = tk.Text(f, height=10); self.conn.pack(fill="both", expand=True)
        self.conn.insert("end", "连接: 内置AWL内核 (无需外部PLC)\n")

    def _tab_runlog(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="运行日志")
        self.runlog = tk.Text(f, height=10); self.runlog.pack(fill="both", expand=True)

    def _tab_sys(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="系统设置")
        ttk.Label(f, text="内核: S7-200 SMART AWL 解释器\nCPU: S7-200Smart  端口102  PDU240\n逻辑来源: 医药箱111.smart 导出的AWL (与原工程一致)").pack(anchor="w", padx=10, pady=10)

    def _tab_edit(self):
        f = ttk.Frame(self.nb); self.nb.add(f, text="编程")
        self.editor = ladder_editor_ui.EditorFrame(f, self)
        self.editor.pack(fill="both", expand=True)

    def load_program(self, blocks):
        """把编辑器里的程序块编译成AWL(含MAIN调用链)并加载运行"""
        import tempfile
        lines = ["ORGANIZATION_BLOCK MAIN:OB1", "TITLE=", "BEGIN", "Network 1", "  LD SM0.0"]
        for name in blocks:
            lines.append(f"  CALL SBR_{name}")
        lines.append("END_ORGANIZATION_BLOCK")
        lines.append(ladder_editor.project_to_awl_text(blocks))
        path = os.path.join(tempfile.gettempdir(), "smart_edited.awl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        it = Interpreter()
        it.load([path])
        self.it = it
        self.scan_count = 0
        self.start_time = time.time()
        blocks_list = ["OB1"] + sorted([b for b in it.blocks if b != "OB1"])
        self.blk_cb["values"] = blocks_list
        self.blk.set("OB1")
        self._render_ladder()
        if not self.running:
            self.toggle()

    # ---------- 逻辑 ----------
    def toggle(self):
        if not self.running:
            self.running = True
            self._lad_dirty = True
            self.it.scan_ms = self.cyc.get()
            self.start_time = time.time()
            self.btn_run.config(text="⏸ 运行中")
            threading.Thread(target=self._loop, daemon=True).start()
            self._log(self.runlog, f"[{self._ts()}] 仿真启动 周期={self.it.scan_ms}ms")

    def stop(self):
        self.running = False
        self.btn_run.config(text="▶ 启动仿真")
        self._log(self.runlog, f"[{self._ts()}] 仿真停止")

    def _loop(self):
        while self.running:
            try:
                self._apply_forces()
                self.it.run_block("OB1", None)
                self.scan_count += 1
                if self.it.last_rlo != self._prev_rlo:
                    self._lad_dirty = True
                    self._prev_rlo = dict(self.it.last_rlo)
            except Exception as e:
                self._log(self.runlog, f"[{self._ts()}] 扫描异常: {e}")
                self.running = False
            time.sleep(self.cyc.get() / 1000.0)

    def _apply_forces(self):
        m = self.it.mem
        for addr, val in self.forces.items():
            a = addr_for_interp(addr)
            try:
                if "." in a:
                    m.set_bit(a, 1 if val else 0)
                elif a.startswith("VW"):
                    m.set_word(a, int(val))
                else:
                    m.set_byte(a, int(val))
            except Exception:
                pass

    def _ts(self):
        return datetime.datetime.now().strftime("%H:%M:%S")

    def _log(self, widget, text):
        widget.insert("end", text + "\n")
        widget.see("end")

    def _read(self, addr):
        m = self.it.mem
        a = addr_for_interp(addr)
        try:
            if a.startswith("VW"): return m.get_word(a)
            if a.startswith("VB"): return m.get_byte(a)
            if "." in a: return int(m.get_bit(a))
            return m.get_byte(a)
        except Exception:
            return "?"

    def _load_awl_folder(self):
        from tkinter import filedialog
        path = filedialog.askdirectory(title="选择包含 .awl 的文件夹")
        if not path: return
        files = sorted(glob.glob(os.path.join(path, "*.awl")))
        if not files:
            messagebox.showwarning("提示", "该文件夹没有 .awl 文件"); return
        it = Interpreter()
        try:
            it.load(files)
        except Exception as e:
            messagebox.showerror("加载失败", str(e)); return
        self.it = it
        self.scan_count = 0
        blocks = ["OB1"] + sorted([b for b in it.blocks if b != "OB1"])
        self.blk_cb["values"] = blocks
        if "OB1" not in blocks:
            self.blk.set(blocks[0] if blocks else "")
        else:
            self.blk.set("OB1")
        self._render_ladder()
        self._log(self.runlog, f"[{self._ts()}] 已加载AWL: {path} ({len(files)}个文件)")

    def _render_ladder(self):
        blkname = self.blk.get()
        ladder_view.draw_block(self.ladder_canvas, self.it.blocks, blkname,
                               self.it.mem, self.it.last_rlo,
                               getattr(self.it, "comments", {}), self.addr2name,
                               getattr(self, "ladder_hits", None),
                               zoom=float(self.zoom.get()),
                               live=self.running)
        # 更新滚动区域 (让水平+垂直滚动条生效)
        self.ladder_canvas.configure(scrollregion=self.ladder_canvas.bbox("all"))
        # 高亮选中触点
        if self.selected_addr:
            for x0, y0, x1, y1, addr in self.ladder_hits:
                if addr == self.selected_addr:
                    self.ladder_canvas.create_rectangle(x0 - 3, y0 - 3, x1 + 3, y1 + 3,
                                                        outline="#ff8800", width=2, tags="selhl")
                    break

    def _draw_sel_highlight(self):
        self.ladder_canvas.delete("selhl")
        if not self.selected_addr:
            return
        for x0, y0, x1, y1, addr in self.ladder_hits:
            if addr == self.selected_addr:
                self.ladder_canvas.create_rectangle(x0 - 3, y0 - 3, x1 + 3, y1 + 3,
                                                    outline="#ff8800", width=2, tags="selhl")
                break

    def _ladder_click(self, ev):
        px = self.ladder_canvas.canvasx(ev.x)
        py = self.ladder_canvas.canvasy(ev.y)
        for x0, y0, x1, y1, addr in self.ladder_hits:
            if x0 <= px <= x1 and y0 <= py <= y1:
                self.selected_addr = addr
                for iid, a in self._force_rows:
                    if a == addr:
                        self.force_tree.selection_set(iid)
                        self.force_tree.see(iid)
                        break
                self._force_show()
                self._draw_sel_highlight()
                return

    def _refresh(self):
        # 内存监控
        for iid, addr in self._mem_vals.items():
            self.mem_tree.item(iid, values=(self.mem_tree.item(iid, "values")[0], addr,
                                            self.mem_tree.item(iid, "values")[2], self._read(addr)))
        # 变量管理
        for iid, (name, addr) in self._var_vals.items():
            self.var_tree.item(iid, values=(name, addr, "", self._read(addr)))
        # 符号/强制表当前值
        for iid, addr in getattr(self, "_force_rows", []):
            cur = self.force_tree.item(iid, "values")
            self.force_tree.item(iid, values=(cur[0], cur[1], self._read(addr)))
        # 总览
        sec = int(time.time() - self.start_time) if self.start_time and self.running else 0
        self.ov["run"].config(text="运行" if self.running else "停止")
        self.ov["scan"].config(text=str(self.scan_count))
        self.ov["sec"].config(text=str(sec))
        self.ov["cycle"].config(text=str(self.cyc.get()))
        self.status.set(f"{'运行' if self.running else '已停止'} · 扫描{self.scan_count} · 运行{sec}秒 · 周期{self.cyc.get()}ms")
        # 事件驱动重绘: 只有状态变化才重绘, 点击不卡
        if self._lad_dirty:
            try:
                self._render_ladder()
                self._lad_dirty = False
            except Exception:
                pass
        self.root.after(250, self._refresh)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    App().run()