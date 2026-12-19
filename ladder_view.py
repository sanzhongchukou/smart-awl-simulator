# -*- coding: utf-8 -*-
"""梯形图渲染器: 监视+选中(无编辑), 标准梯形图画法, 缩放/能流绿。"""

def _bit(mem, a):
    try:
        if a.startswith("T"):
            t = mem.T.get(int(a[1:])); return bool(t.bit) if t else False
        if "." in a: return bool(mem.get_bit(a))
        return False
    except Exception:
        return False

def parse(net):
    rows = []; cols = []; par = []; out = None
    def flush():
        nonlocal par
        if par: cols.append(list(par)); par = []
    def push():
        nonlocal cols, out
        flush()
        if cols or out: rows.append({"cols": cols, "out": out})
        cols = []; out = None
    for mnem, args in net:
        a = args[0] if args else ""
        if mnem in ("LD", "LDN"):
            flush()
            if cols: push()
            par = [("NC" if mnem == "LDN" else "NO", a)]
        elif mnem in ("A", "AN"):
            flush(); cols.append([("NC" if mnem == "AN" else "NO", a)])
        elif mnem in ("O", "ON"):
            par.append(("NC" if mnem == "ON" else "NO", a))
        elif mnem in ("OLD", "ALD"):
            flush()
            if len(cols) >= 2:
                b = cols.pop(); cols.append(cols.pop() + b)
        elif mnem in ("=", "S", "R"):
            flush(); out = (mnem, a)
        elif mnem == "TON":
            flush(); out = ("TON", a + ("," + args[1] if len(args) > 1 else ""))
        elif mnem in ("MOVB", "MOVW"):
            flush(); out = (mnem, f"{args[0]}->{args[1] if len(args)>1 else ''}")
        elif mnem == "CALL":
            flush(); out = ("CALL", a)
    flush()
    if cols or out: rows.append({"cols": cols, "out": out})
    return rows

def _contact(canvas, cx, y, typ, addr, on, name=None, hits=None, zoom=1.0):
    cc = "#0066cc" if on else "#777777"
    v1, v2 = cx - 7*zoom, cx + 7*zoom
    canvas.create_line(v1, y - 12*zoom, v1, y + 12*zoom, width=3, fill=cc)
    canvas.create_line(v2, y - 12*zoom, v2, y + 12*zoom, width=3, fill=cc)
    if typ == "NC":
        canvas.create_line(cx - 10*zoom, y + 9*zoom, cx + 10*zoom, y - 9*zoom, width=3, fill=cc)
    canvas.create_text(cx, y - 18*zoom, text=addr, anchor="s", font=("Consolas", int(10*zoom)), fill="#222222")
    if hits is not None:
        hits.append((cx - 30*zoom, y - 34*zoom, cx + 30*zoom, y + 26*zoom, addr))
    return cx - 7*zoom, cx + 7*zoom

def draw_network(canvas, net, mem, x0, y0, rlo, names=None, hits=None, zoom=1.0, live=True):
    names = names or {}
    rows = parse(net)
    CH_z = 46 * zoom; COLW_z = 100 * zoom
    y = y0
    for row in rows:
        cols = row["cols"]
        kmax = max((len(c) for c in cols), default=1)
        rh = (kmax - 1) * CH_z + 50 * zoom
        cy = y + 24 * zoom
        canvas.create_line(x0, y - 8*zoom, x0, y + rh + 8*zoom, width=3, fill="#333333")
        x = x0 + 14*zoom; prev = x0
        for col in cols:
            k = len(col); lx = x; rx = x + COLW_z; cx = (lx + rx) // 2
            if k == 1:
                typ, addr = col[0]; bit = _bit(mem, addr)
                cond = ((not bit) if typ == "NC" else bit) and live
                canvas.create_line(prev, cy, cx - 7*zoom, cy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
                _contact(canvas, cx, cy, typ, addr, cond, names.get(addr), hits, zoom)
                canvas.create_line(cx + 7*zoom, cy, rx, cy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
            else:
                top = cy; bot = cy + (k - 1) * CH_z
                canvas.create_line(prev, cy, cx - 7*zoom, cy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
                canvas.create_line(lx, top, lx, bot, width=2, fill="#0066cc" if rlo else "#aaaaaa")
                canvas.create_line(rx, top, rx, bot, width=2, fill="#0066cc" if rlo else "#aaaaaa")
                for i, (typ, addr) in enumerate(col):
                    yy = cy + i * CH_z; bit = _bit(mem, addr)
                    cond = ((not bit) if typ == "NC" else bit) and live
                    canvas.create_line(lx, yy, cx - 7*zoom, yy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
                    _contact(canvas, cx, yy, typ, addr, cond, names.get(addr), hits, zoom)
                    canvas.create_line(cx + 7*zoom, yy, rx, yy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
            x = rx + 12*zoom; prev = rx
        if row["out"]:
            kind, tgt = row["out"]
            ox = prev + 20*zoom
            cc = "#0066cc" if rlo else "#777777"
            canvas.create_line(prev, cy, ox, cy, width=2, fill="#0066cc" if rlo else "#aaaaaa")
            if kind in ("=", "S", "R"):
                sym = {"=": "( )", "S": "(S)", "R": "(R)"}[kind]
                canvas.create_text(ox + 15*zoom, cy, text=sym, font=("Consolas", int(16*zoom), "bold"), fill=cc)
            elif kind == "TON":
                canvas.create_rectangle(ox, cy - 18*zoom, ox + 48*zoom, cy + 18*zoom, outline=cc, width=3)
                canvas.create_text(ox + 24*zoom, cy, text="TON", font=("Consolas", int(10*zoom)), fill=cc)
            else:
                canvas.create_rectangle(ox, cy - 18*zoom, ox + 60*zoom, cy + 18*zoom, outline=cc, width=3)
                canvas.create_text(ox + 30*zoom, cy, text=kind, font=("Consolas", int(9*zoom)), fill=cc)
            canvas.create_text(ox + 15*zoom, cy - 20*zoom, text=tgt, anchor="s", font=("Consolas", int(10*zoom)), fill="#222222")
        y += rh + 44*zoom
    return y

def draw_block(canvas, blocks, bname, mem, rlo_map=None, comments=None, names=None, hits=None, zoom=1.0, live=True):
    canvas.delete("all")
    if hits is not None:
        hits.clear()
    _, nets = blocks.get(bname, (None, []))
    rlo_map = rlo_map or {}; comments = comments or {}; names = names or {}
    y = 16
    for ni, net in enumerate(nets):
        rlo = rlo_map.get((bname, ni), False)
        canvas.create_text(34, y, text=f"Net {ni+1}", anchor="w", font=("Microsoft YaHei", 9, "bold"), fill="#111111")
        y += 34
        c = comments.get((bname, ni))
        if c:
            canvas.create_text(40, y, text="// " + c, anchor="w", font=("Microsoft YaHei", 9), fill="#0066cc" if rlo else "#2e8b57")
            y += 16
        y = draw_network(canvas, net, mem, 40, y, rlo, names, hits, zoom, live) + 14
    if nets:
        canvas.configure(scrollregion=canvas.bbox("all"))
    return y