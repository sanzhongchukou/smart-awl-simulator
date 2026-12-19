# -*- coding: utf-8 -*-
import os, glob, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulator import Interpreter

AWL = r"C:\Users\Administrator\Desktop\医药箱徐\awl_export"
paths = sorted(glob.glob(os.path.join(AWL, "*.awl")))

it = Interpreter()
it.load(paths)
print("已加载块:", sorted(it.blocks.keys()))

# 模拟输入: 启动=1, 急停(常闭,正常=1)=1, 停止=0
it.mem.set_bit("I8.0", 1)   # 启动 (NO, 按下=1)
it.mem.set_bit("I8.3", 1)   # 急停 (NC, 正常=1)
it.mem.set_bit("I8.1", 1)   # 停止 (NC, 正常=1)

for scan in range(5):
    it.run_block("OB1", None)
    print(f"--- 扫描{scan+1}: 自动运行M20.0={it.mem.get_bit('M20.0')} "
          f"步号1={it.mem.get_word('VW150')} 步号2={it.mem.get_word('VW152')} "
          f"步号下1={it.mem.get_word('VW154')}")