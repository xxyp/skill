# -*- coding: utf-8 -*-
"""
表格排版预检器
================
用法:
    python check_tables.py <目录或gen_tables.py> [...]

检查每个 make_comparison_table 调用里各单元格的排版风险：
  [换行] 该格文字超出列宽，会被自动折行，行高相应变高（正常，可接受）
  [硬断] 折行后仍超宽，说明存在超长单词会被拦腰截断（需缩短文案）
  [超高] 单格折行 >= 4 行，单元格会明显变高（建议拆表或精简）

退出码: 0 = 无硬断与超高; 1 = 存在硬断或超高，需要改文案
"""
import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from table_style import get_font, split_emoji_text, wrap_text, _tokenize_for_wrap

TOTAL_W = 1080
PADDING_X = 30
INNER_W = TOTAL_W - PADDING_X * 2
CELL_PAD = 6
F_HEADER = 22
F_CELL = 24
F_SUB = 20
WRAP = 4          # 折行达到该行数视为超高
F_HEADER_MIN = 70
CELL_H_MIN = 90

_draw = ImageDraw.Draw(Image.new("RGB", (8, 8)))


def seg_width(text, size, bold):
    w = 0
    for seg, is_emoji in split_emoji_text(text):
        f = get_font(size, bold=bold, emoji=is_emoji)
        b = _draw.textbbox((0, 0), seg, font=f)
        w += (b[2] - b[0]) * (1.15 if is_emoji else 1.0)
    return w


def load_calls(script_path):
    src = open(script_path, encoding="utf-8").read()
    tree = ast.parse(src)

    module_vars = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            try:
                module_vars[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass

    def resolve(node):
        try:
            return ast.literal_eval(node)
        except Exception:
            pass
        if isinstance(node, ast.Name):
            return module_vars.get(node.id)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = resolve(node.left), resolve(node.right)
            if left is not None and right is not None:
                return str(left) + str(right)
        return None

    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if (getattr(fn, "id", None) or getattr(fn, "attr", None)) != "make_comparison_table":
            continue
        kw = {k.arg: k.value for k in node.keywords}
        if "headers" not in kw or "rows" not in kw:
            continue
        try:
            headers = ast.literal_eval(kw["headers"])
            rows = ast.literal_eval(kw["rows"])
        except Exception:
            continue
        out = resolve(kw.get("output_path")) or "<未命名>"
        cw_arg = kw.get("col_widths")
        try:
            col_widths = ast.literal_eval(cw_arg) if cw_arg else None
        except Exception:
            col_widths = None
        calls.append((headers, rows, os.path.basename(str(out)), col_widths))
    return calls


def check_file(script_path, label):
    hard, tall = [], []
    for headers, rows, tbl, col_widths in load_calls(script_path):
        n = len(headers)
        if col_widths is None:
            col_widths = [1] * n
        total_w = sum(col_widths)
        col_w = [int(INNER_W * w / total_w) for w in col_widths]

        def probe(text, c_idx, size, bold, where):
            text = str(text)
            for p in ("[RED]", "[GREEN]", "[ORANGE]"):
                if text.startswith(p):
                    text = text[len(p):].strip()
            avail = col_w[c_idx] - CELL_PAD * 2
            if avail <= 0:
                return
            lines = wrap_text(_draw, text, avail, size, bold)
            if len(lines) >= WRAP:
                tall.append((label, tbl, where, len(lines), text))
            # 不可断单元（英文单词等）本身超宽 => 会被拦腰截断
            for tok in _tokenize_for_wrap(text):
                if seg_width(tok, size, bold) > avail + 1:
                    hard.append((label, tbl, where, seg_width(tok, size, bold), avail, tok))
                    break

        for i, h in enumerate(headers):
            for part in str(h).split("\n"):
                probe(part, i, F_HEADER, True, "表头列%d" % (i + 1))
        for r_i, row in enumerate(rows):
            for c_i, cell in enumerate(row):
                parts = str(cell).split("\n")
                probe(parts[0], c_i, F_CELL, True, "第%d行 列%d" % (r_i + 1, c_i + 1))
                if len(parts) > 1:
                    probe(parts[1], c_i, F_SUB, False, "第%d行 副行 列%d" % (r_i + 1, c_i + 1))
    return hard, tall


def main():
    dirs = sys.argv[1:]
    if not dirs:
        print(__doc__)
        return 2

    scripts = []
    for d in dirs:
        if os.path.isfile(d) and d.endswith(".py"):
            scripts.append((d, os.path.basename(os.path.dirname(d))))
            continue
        for root, _dirs, files in os.walk(d):
            if "gen_tables.py" in files:
                scripts.append((os.path.join(root, "gen_tables.py"), os.path.basename(root)))

    if not scripts:
        print("未找到 gen_tables.py，无可检查对象")
        return 0

    hard, tall = [], []
    for p, label in sorted(scripts):
        h, t = check_file(p, label)
        hard += h
        tall += t

    print("检查 %d 个生成脚本" % len(scripts))
    if tall:
        print("\n[超高] 单格折行 >= %d 行，单元格会明显变高（建议精简文案或提高该列权重）：" % WRAP)
        for label, tbl, where, n, txt in tall:
            print("  %-16s %-24s %-14s %d 行 | %s" % (label, tbl, where, n, txt[:50]))
    if hard:
        print("\n[硬断] 折行后仍超宽，超长单词会被拦腰截断（必须缩短文案）：")
        for label, tbl, where, w, avail, ln in hard:
            print("  %-16s %-24s %-14s %d>%dpx | %s" % (label, tbl, where, w, avail, ln[:50]))
    if not hard and not tall:
        print("[OK] 无硬断、无超高单元格")
        return 0
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())