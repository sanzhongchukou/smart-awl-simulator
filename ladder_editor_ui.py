# -*- coding: utf-8 -*-
"""梯形图编程器 GUI (嵌入主程序 编程 页签)"""
import os, json, tkinter as tk
from tkinter import ttk, messagebox, filedialog
import ladder_editor

class EditorFrame(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.blocks = {}          # {name:[rung,...]}
        self.cur_block = None
        self.cur_rung_idx = None
        self._build()
        self._refresh_block_list()

    def _build(self):
        top = ttk.Frame(self); top.pack(fill="x", padx=6, pady=4)
        ttk.Label(top, text="程序块:").pack(side="left")
        self.blk_list = tk.Listbox(top, width=14, height=6)
        self.blk_list.pack(side="left", padx=4)
        self.blk_list.bind("<<ListboxSelect>>", lambda e: self._select_block())
        ttk.Label(top, text="新块名:").pack(side="left", padx=(8,2))
        self.new_blk = tk.Entry(top, width=10); self.new_blk.pack(side="left")
        ttk.Button(top, text="新建块", command=self._new_block).pack(side="left", padx=4)
        ttk.Button(top, text="保存工程", command=self._save).pack(side="left", padx=4)
        ttk.Button(top, text="加载工程", command=self._load).pack(side="left", padx=4)
        ttk.Button(top, text="编译并运行", command=self._compile_run).pack(side="left", padx=8)

        mid = ttk.Frame(self); mid.pack(fill="both", expand=True, padx=6)
        # 左: rung列表
        lf = ttk.LabelFrame(mid, text="Rung 列表"); lf.pack(side="left", fill="y", padx=4)
        self.rung_list = tk.Listbox(lf, width=22)
        self.rung_list.pack(fill="both", expand=True)
        self.rung_list.bind("<<ListboxSelect>>", lambda e: self._select_rung())
        ttk.Button(lf, text="添加Rung", command=self._add_rung).pack(fill="x", pady=2)
        ttk.Button(lf, text="删除Rung", command=self._del_rung).pack(fill="x")
        # 右: rung编辑
        rf = ttk.LabelFrame(mid, text="Rung 编辑"); rf.pack(side="left", fill="both", expand=True, padx=4)
        self.contact_frame = ttk.Frame(rf); self.contact_frame.pack(fill="x", pady=4)
        ttk.Button(rf, text="＋ 添加触点", command=self._add_contact).pack(anchor="w", padx=4)
        of = ttk.Frame(rf); of.pack(fill="x", pady=6, padx=4)
        ttk.Label(of, text="输出:").pack(side="left")
        self.out_t = tk.StringVar(value="=")
        ttk.Combobox(of, values=["=", "S", "R", "TON", "MOVB", "MOVW", "CALL"],
                     textvariable=self.out_t, width=6, state="readonly").pack(side="left", padx=2)
        ttk.Label(of, text="目标:").pack(side="left")
        self.out_target = tk.Entry(of, width=12); self.out_target.pack(side="left", padx=2)
        ttk.Label(of, text="值/预设:").pack(side="left")
        self.out_val = tk.Entry(of, width=8); self.out_val.pack(side="left", padx=2)
        ttk.Button(rf, text="应用输出", command=self._apply_out).pack(anchor="w", padx=4)
        self.status = tk.StringVar(value="选择或新建一个程序块开始编程")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w").pack(side="bottom", fill="x")

        self.contact_rows = []  # list of dict widgets

    # ---- 块 ----
    def _refresh_block_list(self):
        self.blk_list.delete(0, "end")
        for b in self.blocks: self.blk_list.insert("end", b)

    def _new_block(self):
        name = self.new_blk.get().strip()
        if not name: return
        self.blocks.setdefault(name, [])
        self._refresh_block_list()
        self.blk_list.selection_clear(0, "end")
        idx = list(self.blocks).index(name)
        self.blk_list.selection_set(idx); self._select_block()

    def _select_block(self):
        sel = self.blk_list.curselection()
        if not sel: return
        self.cur_block = list(self.blocks)[sel[0]]
        self._refresh_rungs()

    # ---- rung ----
    def _refresh_rungs(self):
        self.rung_list.delete(0, "end")
        rungs = self.blocks.get(self.cur_block, [])
        for i, r in enumerate(rungs):
            self.rung_list.insert("end", f"Rung {i+1}")
        self._clear_contacts()

    def _add_rung(self):
        if not self.cur_block: return
        self.blocks[self.cur_block].append({"contacts": [], "out": None})
        self._refresh_rungs()
        self.rung_list.selection_set(len(self.blocks[self.cur_block]) - 1)

    def _del_rung(self):
        if not self.cur_block: return
        sel = self.rung_list.curselection()
        if sel:
            del self.blocks[self.cur_block][sel[0]]
            self._refresh_rungs()

    def _select_rung(self):
        sel = self.rung_list.curselection()
        if not sel or not self.cur_block: return
        self.cur_rung_idx = sel[0]
        rung = self.blocks[self.cur_block][self.cur_rung_idx]
        self._clear_contacts()
        for c in rung.get("contacts", []):
            self._add_contact(c)
        o = rung.get("out") or {}
        if o:
            self.out_t.set(o.get("t", "=")); self.out_target.delete(0, "end"); self.out_target.insert(0, o.get("target", ""))
            self.out_val.delete(0, "end"); self.out_val.insert(0, o.get("val", ""))

    def _clear_contacts(self):
        for row in self.contact_rows:
            row["frame"].destroy()
        self.contact_rows = []

    def _add_contact(self, data=None):
        data = data or {"t": "NO", "addr": "", "link": "串"}
        f = ttk.Frame(self.contact_frame); f.pack(fill="x", pady=1)
        link = tk.StringVar(value=data["link"]); 
        t = tk.StringVar(value=data["t"])
        addr = tk.Entry(f, width=10); addr.insert(0, data["addr"])
        ttk.Combobox(f, values=["串", "并"], textvariable=link, width=4, state="readonly").pack(side="left")
        ttk.Combobox(f, values=["NO", "NC"], textvariable=t, width=4, state="readonly").pack(side="left", padx=2)
        addr.pack(side="left")
        row = {"frame": f, "link": link, "t": t, "addr": addr}
        self.contact_rows.append(row)
        self.status.set("触点已添加, 记得切换块后重新选择Rung确认")

    def _collect_current(self):
        contacts = []
        for row in self.contact_rows:
            contacts.append({"t": row["t"].get(), "addr": row["addr"].get().strip(), "link": row["link"].get()})
        return contacts

    def _apply_out(self):
        if self.cur_block is None or self.cur_rung_idx is None:
            messagebox.showwarning("提示", "先选择一个Rung"); return
        rung = self.blocks[self.cur_block][self.cur_rung_idx]
        rung["contacts"] = self._collect_current()
        tgt = self.out_target.get().strip()
        rung["out"] = {"t": self.out_t.get(), "target": tgt, "val": self.out_val.get().strip()} if tgt or self.out_t.get() else None
        self.status.set(f"已应用 Rung {self.cur_rung_idx+1}")

    # ---- 工程 ----
    def _save(self):
        # 先把当前编辑的contacts/out收进内存
        if self.cur_block is not None and self.cur_rung_idx is not None:
            self._apply_out()
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("工程", "*.json")],
                                            initialfile="我的工程.json")
        if not path: return
        ladder_editor.save_project(path, self.blocks)
        self.status.set(f"工程已保存: {path}")

    def _load(self):
        path = filedialog.askopenfilename(filetypes=[("工程", "*.json")])
        if not path: return
        self.blocks = ladder_editor.load_project(path)
        self._refresh_block_list()
        self.status.set(f"工程已加载: {path}")

    def _compile_run(self):
        if self.cur_block is not None and self.cur_rung_idx is not None:
            self._apply_out()
        if not self.blocks:
            messagebox.showwarning("提示", "没有程序块"); return
        awl = ladder_editor.project_to_awl_text(self.blocks)
        # 交给主程序加载运行
        self.app.load_program(self.blocks)
        self.status.set("编译成功, 已加载到仿真器运行")