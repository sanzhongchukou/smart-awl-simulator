# -*- coding: utf-8 -*-
"""梯形图编程器 v1: 表单式编辑 rung, 生成 AWL, 保存/加载工程, 编译运行。
rung 结构: {contacts:[{t:NO/NC, addr, link:串/并}], out:{t, target, val}}
"""
import os, json

# ---------- AWL 生成 ----------
def rung_to_awl(rung):
    """把rung转成AWL指令行列表"""
    lines = []
    cs = rung.get("contacts", [])
    if not cs:
        return lines
    first = True
    for c in cs:
        t = c.get("t", "NO"); addr = c.get("addr", ""); link = c.get("link", "串")
        if first:
            mn = "LD" if t == "NO" else "LDN"
            lines.append(f"{mn} {addr}"); first = False
        else:
            if link == "并":
                mn = "O" if t == "NO" else "ON"
            else:
                mn = "A" if t == "NO" else "AN"
            lines.append(f"{mn} {addr}")
    o = rung.get("out") or {}
    ot = o.get("t"); tgt = o.get("target", ""); val = o.get("val", "")
    if ot == "=":
        lines.append(f"= {tgt}")
    elif ot == "S":
        lines.append(f"S {tgt}, 1")
    elif ot == "R":
        lines.append(f"R {tgt}, 1")
    elif ot == "TON":
        lines.append(f"TON {tgt}, {val or 0}")
    elif ot == "MOVB":
        lines.append(f"MOVB {val}, {tgt}")
    elif ot == "MOVW":
        lines.append(f"MOVW {val}, {tgt}")
    elif ot == "CALL":
        lines.append(f"CALL {tgt}")
    return lines

def project_to_awl_text(blocks):
    """blocks: {name:[rung,...]} -> 一个.s7-like AWL 文本(多SUBROUTINE_BLOCK)"""
    out = []
    for name, rungs in blocks.items():
        out.append(f"SUBROUTINE_BLOCK {name}:SBR_{name}\nTITLE=\nBEGIN")
        for i, rung in enumerate(rungs, 1):
            out.append(f"Network {i}")
            for l in rung_to_awl(rung):
                out.append("  " + l)
        out.append("END_SUBROUTINE_BLOCK\n")
    return "\n".join(out)

# ---------- 工程保存/加载 ----------
def save_project(path, blocks):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=2)

def load_project(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)