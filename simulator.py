# -*- coding: utf-8 -*-
"""S7-200 SMART AWL 指令解释器 v1
吃 Micro/WIN SMART 导出的 .awl 指令流，按扫描周期执行，逻辑与原工程一致。
支持: LD/LDN/A/AN/O/ON, OLD/ALD, LPS/LPP/LRD, EU/ED, =/S/R, TON,
      比较(AW=/AB=/AB<>/AB>/AB</A<=/A>=), 传送(MOVB/MOVW/INCB/DECB), CALL, AENO
"""
import re, os, sys, time

# ---------- 内存模型 ----------
class Mem:
    def __init__(self):
        self.I = bytearray(512)   # 输入映像 (扫码枪到 I384)
        self.Q = bytearray(512)   # 输出映像
        self.M = bytearray(512)   # 位存储
        self.V = bytearray(1024)  # V 存储
        self.S = bytearray(512)   #  scratch/系统位 (S0.x,S1.x)
        self.SM = bytearray(256)  # 系统存储 SM0.0=运行标志常1
        self.SM[0] = 1
        self.T = {}               # 定时器

    def _area(self, name):
        return {"I": self.I, "Q": self.Q, "M": self.M, "V": self.V, "S": self.S, "SM": self.SM}[name]

    def get_bit(self, addr):
        m = re.match(r"([A-Z]{1,2})(\d+)\.(\d+)", addr)
        if m:
            a, b, bit = m.group(1), int(m.group(2)), int(m.group(3))
            return (self._area(a)[b] >> bit) & 1
        raise ValueError("bit addr " + addr)

    def set_bit(self, addr, val):
        m = re.match(r"([A-Z]{1,2})(\d+)\.(\d+)", addr)
        a, b, bit = m.group(1), int(m.group(2)), int(m.group(3))
        if val:
            self._area(a)[b] |= (1 << bit)
        else:
            self._area(a)[b] &= ~(1 << bit)

    def get_byte(self, addr):
        m = re.match(r"V[B]?(\d+)", addr)
        if m:
            return self.V[int(m.group(1))]
        raise ValueError("byte " + addr)

    def set_byte(self, addr, val):
        m = re.match(r"V[B]?(\d+)", addr)
        self.V[int(m.group(1))] = val & 0xFF

    def get_word(self, addr):
        m = re.match(r"VW(\d+)", addr)
        if m:
            i = int(m.group(1))
            return (self.V[i] << 8) | self.V[i + 1]
        raise ValueError("word " + addr)

    def set_word(self, addr, val):
        m = re.match(r"VW(\d+)", addr)
        i = int(m.group(1))
        self.V[i] = (val >> 8) & 0xFF
        self.V[i + 1] = val & 0xFF


# ---------- 定时器 ----------
class Timer:
    RES = {}  # 由号码决定
    def __init__(self, num):
        self.num = num
        self.pt = 0
        self.et = 0
        self.bit = False
        # S7-200 分辨率: T32,T96=1ms; T33-36,T97-100=10ms; 其余=100ms
        if num in (32, 96): self.res = 1
        elif 33 <= num <= 36 or 97 <= num <= 100: self.res = 10
        else: self.res = 100

    def tick(self, scan_ms):
        if self.bit:
            self.et = self.pt
        elif self.in_enabled:
            self.et += scan_ms
            if self.et >= self.pt:
                self.et = self.pt
                self.bit = True
        else:
            self.et = 0
            self.bit = False
        self.in_enabled = False


# ---------- 指令解析 ----------
def read_text(path):
    """读文件, 自动探测编码: utf-8-sig -> utf-8 -> gb18030"""
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("gb18030", errors="replace")

def parse_block(path):
    """解析 .awl -> (btype, bname, nets, comments)。comments 与 nets 对齐(网络注释)。"""
    text = read_text(path)
    blocks = []
    b = None
    def end_block():
        nonlocal b
        if b is None: return
        if b["cur"] or b["comment"] is not None:
            b["nets"].append(b["cur"]); b["comments"].append(b["comment"])
        blocks.append((b["type"], b["name"], b["nets"], b["comments"]))
        b = None
    def new_net():
        if b["cur"] or b["comment"] is not None:
            b["nets"].append(b["cur"]); b["comments"].append(b["comment"])
        b["cur"] = []; b["comment"] = None
    for line in text.split("\n"):
        s = line.strip()
        if not s or s.startswith("TITLE"):
            continue
        if s.startswith("//"):
            if b is not None and b["comment"] is None:
                b["comment"] = s.lstrip("/").strip()
            continue
        if s.startswith(("ORGANIZATION_BLOCK", "SUBROUTINE_BLOCK", "INTERRUPT_BLOCK")) and not s.startswith("END"):
            end_block()
            parts = s.split()
            b = {"type": parts[0], "name": (parts[1] if len(parts) > 1 else "").split(":")[-1],
                 "nets": [], "cur": [], "comment": None, "comments": []}
            continue
        if s.startswith("END"):
            end_block(); continue
        if re.match(r"Network\s+\d+", s):
            if b: new_net()
            continue
        if b is None or s.startswith("BEGIN"):
            continue
        parts = s.split()
        b["cur"].append((parts[0].upper(), [p.rstrip(",") for p in parts[1:]]))
    end_block()
    return blocks


# ---------- 解释器 ----------
class Interpreter:
    def __init__(self):
        self.mem = Mem()
        self.blocks = {}
        self.scan_ms = 10
        self.last_rlo = {}  # for EU/ED per (block,net)

    def load(self, paths):
        self.comments = {}
        for p in paths:
            for btype, bname, nets, comments in parse_block(p):
                self.blocks[bname] = (btype, nets)
                for ni, c in enumerate(comments):
                    if c: self.comments[(bname, ni)] = c
                # 初始化定时器
                for net in nets:
                    for mnem, args in net:
                        if mnem == "TON":
                            tnum = int(args[0][1:])
                            self.mem.T.setdefault(tnum, Timer(tnum))

    def _operand_bool(self, arg):
        a = arg[0]
        if a.startswith("T"):
            t = self.mem.T.get(int(a[1:]))
            return bool(t.bit) if t else False
        if "." in a:
            return bool(self.mem.get_bit(a))
        if a.startswith(("V", "M", "I", "Q", "S")):
            # 位或字节? 默认按位读(V36.1 已含.), 纯 V13 按字节非零
            try:
                return bool(self.mem.get_byte(a))
            except Exception:
                return False
        return False

    def run_block(self, bname, key):
        btype, nets = self.blocks[bname]
        for ni, net in enumerate(nets):
            self._run_net(bname, ni, net)

    def _run_net(self, bname, ni, net):
        rlo = False
        stack = []      # LPS/LPP/LRD 分支栈
        prev = None     # 前一完成分支(OLD/ALD)
        cur = None      # 当前分支
        edge_key = (bname, ni)
        last = self.last_rlo.get(edge_key, False)
        for mnem, args in net:
            a = args[0] if args else ""
            if mnem in ("LD", "LDN"):
                val = self._operand_bool(args)
                if mnem == "LDN": val = not val
                if prev is not None:  # 新分支开始, 旧的变 prev
                    prev = cur
                cur = val
                rlo = val
            elif mnem in ("A", "AN"):
                val = self._operand_bool(args)
                if mnem == "AN": val = not val
                # A/AN 串联到当前分支：和上一个元素 AND
                cur = (cur and val) if cur is not None else val
                rlo = cur
            elif mnem in ("O", "ON"):
                val = self._operand_bool(args)
                if mnem == "ON": val = not val
                cur = (cur or val) if cur is None else (cur | val)
                rlo = cur
            elif mnem == "OLD":
                rlo = cur = (prev or cur) if prev is not None else cur
                prev = None
            elif mnem == "ALD":
                rlo = cur = (prev and cur) if prev is not None else cur
                prev = None
            elif mnem == "LPS":
                stack.append(rlo)
            elif mnem == "LRD":
                if stack: stack.append(stack[-1])
            elif mnem == "LPP":
                if stack: rlo = stack.pop()
            elif mnem == "EU":
                rising = (not last) and rlo
                rlo = rising
            elif mnem == "ED":
                falling = last and (not rlo)
                rlo = falling
            elif mnem == "AENO":
                pass  # 保持 rlo
            elif mnem == "=":
                self._assign(a, rlo)
            elif mnem == "S":
                if rlo: self._set_target(a, 1)
            elif mnem == "R":
                if rlo: self._set_target(a, 0)
            elif mnem == "TON":
                tnum = int(a[1:])
                if len(args) > 1 and args[1].isdigit():
                    pt = int(args[1])
                elif len(args) > 1:
                    pt = self._read_val(args[1])
                else:
                    pt = 0
                t = self.mem.T.setdefault(tnum, Timer(tnum))
                t.pt = pt * t.res
                t.in_enabled = rlo
                t.tick(self.scan_ms)
                self.last_rlo[edge_key] = rlo
                continue
            elif mnem.startswith(("AW", "AB", "LDB", "OB", "LDW", "A<", "A>", "A=", "A<=", "A>=")):
                rlo = self._compare(mnem, args, rlo)
            elif mnem in ("MOVB", "MOVW"):
                if rlo:
                    src = args[0]; dst = args[1]
                    val = int(src) if src.isdigit() else self._read_val(src)
                    if mnem == "MOVB": self.mem.set_byte(dst, val)
                    else: self.mem.set_word(dst, val)
            elif mnem == "INCB":
                if rlo:
                    b = self.mem.get_byte(a); self.mem.set_byte(a, b + 1)
            elif mnem == "DECB":
                if rlo:
                    b = self.mem.get_byte(a); self.mem.set_byte(a, b - 1)
            elif mnem == "CALL":
                self.run_block(a, edge_key)
            # 其他忽略
        self.last_rlo[edge_key] = rlo

    def _assign(self, addr, val):
        if "." in addr:
            self.mem.set_bit(addr, 1 if val else 0)
        else:
            pass

    def _set_target(self, addr, val):
        """S/R 目标: 位 或 定时器T"""
        if addr.startswith("T"):
            t = self.mem.T.get(int(addr[1:]))
            if t:
                if val == 0:  # R 复位定时器
                    t.bit = False; t.et = 0
                else:
                    t.bit = True
            return
        self.mem.set_bit(addr, val)

    def _compare(self, mnem, args, rlo):
        # args like [left, right]
        left, right = args[0], args[1]
        lv = self._read_val(left)
        rv = self._read_val(right)
        op = mnem[-1] if mnem[-1] in "=><" else "="
        if mnem in ("LDB=", "LDB<>"):
            pass
        res = False
        if op == "=": res = lv == rv
        elif op == "<>": res = lv != rv
        elif op == ">": res = lv > rv
        elif op == "<": res = lv < rv
        if mnem[0] == "L":  # 分支开始
            return res
        return (rlo and res) if rlo is not None else res

    def _read_val(self, a):
        try:
            if re.match(r"VW\d+", a): return self.mem.get_word(a)
            if re.match(r"VB?\d+", a): return self.mem.get_byte(a)
            if a.isdigit(): return int(a)
            return 0
        except Exception:
            return 0