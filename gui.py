# -*- coding: utf-8 -*-
"""S7-200 SMART AWL 模拟器 GUI (tkinter)
左侧: 输入强制开关; 右侧: 变量监视表; 顶部: 扫描控制。
"""
import os, glob, sys, threading, time
import tkinter as tk
from tkinter import ttk, messagebox
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator import Interpreter

AWL = r"C:\Users\Administrator\Desktop\医药箱徐\awl_export"

# 关键输入(强制开关)
FORCE_BITS = [
    ("I8.0", "启动"), ("I8.1", "停止"), ("I8.2", "复位"), ("I8.3", "急停"),
    ("I0.3", "工位1箱到位"), ("I0.7", "工位2箱到位"), ("I1.1", "下料1箱到位"),
    ("I1.4", "下料2箱到位"), ("I1.7", "下料3箱到位"),
    ("I0.4", "上料1有无箱"), ("I0.5", "上料2有无箱"),
    ("I12.4", "上料1阻挡伸出到位"), ("I12.5", "上料1阻挡缩回到位"),
    ("I128.4", "扫码完成1"), ("I256.4", "扫码完成2"), ("I384.4", "扫码完成3"),
]
# 监视变量(名称,地址)
WATCH = [
    ("自动运行", "M20.0"),
    ("上料1步号", "VW150"), ("上料2步号", "VW152"),
    ("下料1步号", "VW154"), ("下料2步号", "VW156"), ("下料3步号", "VW158"),
    ("任务数量", "DB1.DBB200" if False else "VB200"),
    ("上坡调速电机", "Q0.0"), ("上料2副电机", "Q0.1"), ("上料2主电机", "Q0.2"),
    ("上料1副电机", "Q0.6"), ("下料1电机", "Q0.7"), ("下料2电机", "Q1.0"),
    ("下料3电机", "Q1.1"), ("上料1主电机", "Q1.2"), ("空箱输送电机", "Q1.3"),
    ("绿灯", "Q8.2"), ("红灯", "Q8.0"), ("蜂鸣器", "Q8.3"),
]

class App:
    def __init__(self):
        self.it = Interpreter()
        self.it.load(sorted(glob.glob(os.path.join(AWL, "*.awl"))))
        self.running = False
        self.root = tk.Tk()
        self.root.title("S7-200 SMART AWL 模拟器 — 医药箱111")
        self._build()
        self._refresh()

    def _build(self):
        top = ttk.Frame(self.root); top.pack(side="top", fill="x", padx=6, pady=4)
        self.btn_run = ttk.Button(top, text="▶ 启动扫描", command=self.toggle)
        self.btn_run.pack(side="left", padx=2)
        ttk.Button(top, text="复位", command=self.reset).pack(side="left", padx=2)
        ttk.Label(top, text="扫描周期(ms):").pack(side="left", padx=(8,2))
        self.scan_var = tk.IntVar(value=10)
        ttk.Spinbox(top, from_=1, to=1000, width=6, textvariable=self.scan_var).pack(side="left")

        body = ttk.Frame(self.root); body.pack(fill="both", expand=True)
        # 左: 强制输入
        lf = ttk.LabelFrame(body, text="输入强制 (1=按下/动作)")
        lf.pack(side="left", fill="y", padx=6, pady=4)
        self.force_vars = {}
        for addr, name in FORCE_BITS:
            v = tk.BooleanVar(value=False)
            self.force_vars[addr] = v
            cb = ttk.Checkbutton(lf, text=f"{name} [{addr}]", variable=v,
                                command=lambda a=addr, vv=v: self.set_force(a, vv.get()))
            cb.pack(anchor="w", padx=4)
        # 右: 监视
        rf = ttk.LabelFrame(body, text="变量监视")
        rf.pack(side="left", fill="both", expand=True, padx=6, pady=4)
        self.watch_rows = {}
        for name, addr in WATCH:
            row = ttk.Frame(rf)
            row.pack(fill="x", padx=4)
            ttk.Label(row, text=name, width=14).pack(side="left")
            lab = ttk.Label(row, text="--", width=10)
            lab.pack(side="left")
            ttk.Label(row, text=addr, width=10, foreground="gray").pack(side="left")
            self.watch_rows[addr] = lab

    def set_force(self, addr, val):
        self.it.mem.set_bit(addr, 1 if val else 0)

    def toggle(self):
        self.running = not self.running
        self.btn_run.config(text="⏸ 停止扫描" if self.running else "▶ 启动扫描")
        if self.running:
            self.it.scan_ms = self.scan_var.get()
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            try:
                self.it.run_block("OB1", None)
            except Exception as e:
                pass
            time.sleep(self.scan_var.get() / 1000.0)

    def reset(self):
        self.running = False
        self.btn_run.config(text="▶ 启动扫描")
        self.it = Interpreter()
        self.it.load(sorted(glob.glob(os.path.join(AWL, "*.awl"))))
        for v in self.force_vars.values():
            v.set(False)

    def _read(self, addr):
        m = self.it.mem
        try:
            if addr.startswith("VW"): return m.get_word(addr)
            if addr.startswith("VB"): return m.get_byte(addr)
            if "." in addr: return int(m.get_bit(addr))
            return m.get_byte(addr)
        except Exception:
            return "?"

    def _refresh(self):
        for addr, lab in self.watch_rows.items():
            lab.config(text=str(self._read(addr)))
        self.root.after(200, self._refresh)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    App().run()