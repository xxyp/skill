"""
公众号文章对比表格图片生成器
参考 量子位 GPT-5.6 降价文的表格样式：
- 表头分色（蓝/绿/黄）
- 价格变动用 emoji 指示（降价🔻/新增⚡）
- 数字高亮（绿色降价）
- 整体白底+圆角卡片
"""
from PIL import Image, ImageDraw, ImageFont
import os

# ===== 配色（按截图采样）=====
BG = '#FFFFFF'  # 画布背景
CARD_BORDER = '#E5E7EB'  # 卡片边框
TEXT_DARK = '#1F2937'  # 主文字
TEXT_GRAY = '#6B7280'  # 次要文字
TEXT_GREEN = '#059669'  # 降价高亮
TEXT_RED = '#DC2626'  # 涨价高亮
TEXT_ORANGE = '#D97706'  # 新增高亮

# 表头分色（蓝/绿/黄/灰）
HEADER_COLORS = ['#F3F4F6', '#DBEAFE', '#D1FAE5', '#FEF3C7']


def has_emoji_char(text):
    """精确检测文本中是否包含 emoji 字符"""
    for c in text:
        cp = ord(c)
        if 0x1F000 <= cp <= 0x1FFFF:
            return True
        if 0x2600 <= cp <= 0x27FF:
            return True
        if 0x2300 <= cp <= 0x23FF:
            return True
    return False


def split_emoji_text(text):
    """把文本拆分为 [(text, is_emoji), ...] 段"""
    segments = []
    current = ''
    current_is_emoji = None
    for c in text:
        is_emoji = has_emoji_char(c)
        if current_is_emoji is None:
            current_is_emoji = is_emoji
            current = c
        elif is_emoji == current_is_emoji:
            current += c
        else:
            segments.append((current, current_is_emoji))
            current = c
            current_is_emoji = is_emoji
    if current:
        segments.append((current, current_is_emoji))
    return segments


def _tokenize_for_wrap(text):
    """把文本切成可断行单元：英文/数字词组整体保留，连字符、CJK 与标点可断。"""
    tokens = []
    buf = ''
    buf_is_word = False
    for ch in text:
        # 连字符视为断点（排版惯例：GPQA-Diamond 可断在 '-' 后），其余 ASCII 词字符不断
        is_word = ch.isascii() and ch not in '-' and (ch.isalnum() or ch in '_.:/%+()[]<>=')
        if is_word:
            if buf and not buf_is_word:
                tokens.append(buf)
                buf = ''
            buf += ch
            buf_is_word = True
        else:
            if buf and buf_is_word:
                tokens.append(buf)
                buf = ''
            buf += ch
            buf_is_word = False
            tokens.append(buf)  # 单个非 word 字符立即成 token（可断）
            buf = ''
    if buf:
        tokens.append(buf)
    return tokens


def _seg_width(draw, text, font_size, bold, emoji_pad=1.15):
    """测量一段文本宽度，emoji 段按系数放大留余量。"""
    w = 0
    for seg, is_emoji in split_emoji_text(text):
        f = get_font(font_size, bold=bold, emoji=is_emoji)
        b = draw.textbbox((0, 0), seg, font=f)
        w += (b[2] - b[0]) * (emoji_pad if is_emoji else 1.0)
    return w


def wrap_text(draw, text, max_w, font_size, bold=False):
    """把 text 按 max_w 贪心断行，返回行列表。单词不在中间断，超宽单词硬断。"""
    if not text:
        return ['']
    tokens = _tokenize_for_wrap(text)
    tw = [_seg_width(draw, t, font_size, bold) for t in tokens]

    lines = []
    cur = ''
    cur_w = 0.0
    for t, w in zip(tokens, tw):
        if not t.strip() and not cur:
            continue  # 丢弃行首空白
        if cur and cur_w + w > max_w:
            lines.append(cur.rstrip())
            cur = t if t.strip() else ''
            cur_w = _seg_width(draw, cur, font_size, bold) if cur else 0.0
        else:
            cur += t
            cur_w += w
    if cur.strip():
        lines.append(cur.rstrip())
    if not lines:
        return ['']

    # 兜底：仍超宽的行按字符硬断
    out = []
    for ln in lines:
        while _seg_width(draw, ln, font_size, bold) > max_w and len(ln) > 1:
            cut = len(ln) - 1
            while cut > 1 and _seg_width(draw, ln[:cut], font_size, bold) > max_w:
                cut -= 1
            out.append(ln[:cut])
            ln = ln[cut:]
        out.append(ln)
    return out


def draw_mixed_text(draw, text, color, bbox, font_size, bold=False):
    """
    绘制混合 emoji + 文本，按 bbox 宽度自动换行，整体垂直居中。
    bbox: (x0, y0, x1, y1)
    返回: (最宽行宽, 总高度)
    """
    x0, y0, x1, y1 = bbox
    avail_w = x1 - x0
    if avail_w <= 0:
        return 0, 0

    lines = wrap_text(draw, text, avail_w, font_size, bold)
    line_h = font_size + 8
    total_h = line_h * len(lines)
    start_y = y0 + max(0, ((y1 - y0) - total_h) // 2)

    max_w = 0
    cur_y = start_y
    for ln in lines:
        if not ln:
            cur_y += line_h
            continue
        # 分段测量（emoji 用专用字体），逐行水平居中
        segments = split_emoji_text(ln)
        widths = []
        for seg_text, is_emoji in segments:
            f = get_font(font_size, bold=bold, emoji=is_emoji)
            seg_bbox = draw.textbbox((0, 0), seg_text, font=f)
            widths.append(seg_bbox[2] - seg_bbox[0])
        total_w = sum(widths)
        max_w = max(max_w, total_w)

        f_main = get_font(font_size, bold=bold, emoji=False)
        main_bbox = draw.textbbox((0, 0), '中', font=f_main)
        glyph_h = main_bbox[3] - main_bbox[1]
        y_center = cur_y + line_h // 2 - glyph_h // 2

        start_x = x0 + max(0, (avail_w - total_w) // 2)
        cur_x = start_x
        for (seg_text, is_emoji), w in zip(segments, widths):
            f = get_font(font_size, bold=bold, emoji=is_emoji)
            # 垂直基线对齐：emoji 一般比中文高
            if is_emoji:
                seg_bbox = draw.textbbox((0, 0), seg_text, font=f)
                seg_h = seg_bbox[3] - seg_bbox[1]
                draw.text((cur_x, y_center + (glyph_h - seg_h) // 2 - 2), seg_text, fill=color, font=f)
            else:
                draw.text((cur_x, y_center), seg_text, fill=color, font=f)
            cur_x += w
        cur_y += line_h

    return max_w, total_h


def get_font(size, bold=False, emoji=False):
    """获取中文字体"""
    if emoji:
        # Windows emoji 字体
        emoji_paths = [
            'C:/Windows/Fonts/seguiemj.ttf',
            'C:/Windows/Fonts/seguisym.ttf',
        ]
        for p in emoji_paths:
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except:
                    pass
    paths = [
        'C:/Windows/Fonts/msyhbd.ttc' if bold else 'C:/Windows/Fonts/msyh.ttc',
        'C:/Windows/Fonts/simhei.ttf',
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except:
                pass
    return ImageFont.load_default()


def make_comparison_table(
    headers,
    rows,
    output_path,
    col_widths=None,
    logo_col=0,
    indicator_col=None,
):
    """
    生成对比表格图片（量子位风格）

    参数:
        headers: 表头文字列表，如 ['模型', '调整前价格', '调整后价格', '变化说明']
        rows: 行数据列表，每行是 list
              - 普通字符串 → 黑色显示
              - 以 [RED] 开头的字符串 → 红色（如降价高亮）
              - 以 [GREEN] 开头的字符串 → 绿色
              - 以 [ORANGE] 开头的字符串 → 橙色
        output_path: 输出 PNG 路径
        col_widths: 列宽比例列表（None 时均分）
        logo_col: logo 所在列（默认 0）
        indicator_col: 含 emoji 指示的列（如降价/新增）
    """
    n_cols = len(headers)
    n_rows = len(rows)

    if col_widths is None:
        col_widths = [1] * n_cols

    # 字号
    F_TITLE = 26
    F_HEADER = 22
    F_CELL = 24
    F_SUB = 20

    # 画布宽（按 1080 缩放）
    TOTAL_W = 1080
    PADDING_X = 30
    INNER_W = TOTAL_W - PADDING_X * 2
    total_weight = sum(col_widths)
    col_w = [int(INNER_W * w / total_weight) for w in col_widths]

    # 单元格左右内边距
    CELL_PAD = 6

    # 行高常量
    HEADER_LINE_H = F_HEADER + 8
    MAIN_LINE_H = F_CELL + 8
    SUB_LINE_H = F_SUB + 8

    # 用临时 draw 预测量，决定动态行高（不再固定 90，文字多就换行拖高）
    _probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))

    header_lines = 1
    for i, h in enumerate(headers):
        for part in str(h).split('\n'):
            header_lines = max(
                header_lines,
                len(wrap_text(_probe, part, col_w[i] - CELL_PAD * 2, F_HEADER, True)),
            )
    HEADER_H = max(70, CELL_PAD * 2 + header_lines * HEADER_LINE_H)

    row_heights = []
    for row in rows:
        need = 0
        for c_idx, cell in enumerate(row):
            cw = col_w[c_idx] - CELL_PAD * 2
            cell = str(cell)
            for p in ('[RED]', '[GREEN]', '[ORANGE]'):
                if cell.startswith(p):
                    cell = cell[len(p):].strip()
            parts = cell.split('\n')
            n_main = len(wrap_text(_probe, parts[0], cw, F_CELL, True))
            n_sub = 0
            if len(parts) > 1 and parts[1].strip():
                n_sub = len(wrap_text(_probe, parts[1], cw, F_SUB, False))
            h = n_main * MAIN_LINE_H
            if n_sub:
                h += 4 + n_sub * SUB_LINE_H
            need = max(need, h)
        row_heights.append(max(90, CELL_PAD * 2 + need))

    # 画布高
    TABLE_H = HEADER_H + sum(row_heights)
    TOTAL_H = TABLE_H + PADDING_X * 2

    im = Image.new('RGB', (TOTAL_W, TOTAL_H), BG)
    draw = ImageDraw.Draw(im)

    # 外层圆角卡片（极淡的边框）
    draw.rounded_rectangle(
        [PADDING_X - 8, PADDING_X - 8, TOTAL_W - PADDING_X + 8, TOTAL_H - PADDING_X + 8],
        radius=12,
        outline=CARD_BORDER,
        width=1,
    )

    # 表头（支持\n分段与自动换行）
    x = PADDING_X
    y = PADDING_X
    for i, h in enumerate(headers):
        bg_color = HEADER_COLORS[i % len(HEADER_COLORS)]
        # 表头单元格背景
        draw.rounded_rectangle(
            [x + 2, y, x + col_w[i] - 2, y + HEADER_H],
            radius=0,
            fill=bg_color,
        )
        # 收集所有行（每个\n段各自换行）
        hl = []
        for part in str(h).split('\n'):
            hl.extend(wrap_text(draw, part, col_w[i] - CELL_PAD * 2, F_HEADER, True))
        block_h = HEADER_LINE_H * len(hl)
        sy = y + max(2, (HEADER_H - block_h) // 2)
        for ln in hl:
            draw_mixed_text(
                draw, ln, TEXT_DARK,
                (x + CELL_PAD, sy, x + col_w[i] - CELL_PAD, sy + HEADER_LINE_H),
                F_HEADER, bold=True,
            )
            sy += HEADER_LINE_H
        x += col_w[i]

    # 数据行（行高自适应 + 自动换行）
    row_y = PADDING_X + HEADER_H

    for r_idx, row in enumerate(rows):
        CELL_H = row_heights[r_idx]
        x = PADDING_X
        y = row_y

        # 行底色（极淡的灰白交替）
        if r_idx % 2 == 0:
            row_bg = '#FAFAFA'
        else:
            row_bg = BG
        draw.rectangle([x, y, x + sum(col_w), y + CELL_H], fill=row_bg)

        for c_idx, cell in enumerate(row):
            cw = col_w[c_idx]
            cx = x
            inner_w = cw - CELL_PAD * 2

            # 处理彩色前缀
            text = cell
            color = TEXT_DARK
            sub_text = None

            if cell.startswith('[RED]'):
                text = cell[5:].strip()
                color = TEXT_RED
            elif cell.startswith('[GREEN]'):
                text = cell[7:].strip()
                color = TEXT_GREEN
            elif cell.startswith('[ORANGE]'):
                text = cell[8:].strip()
                color = TEXT_ORANGE

            # 处理两行（用 \n 分隔）
            parts = text.split('\n')
            main_text = parts[0]
            sub_text = parts[1] if len(parts) > 1 else None

            sub_color = None
            if sub_text:
                sub_color = TEXT_GRAY
                if sub_text.startswith('[RED]'):
                    sub_text = sub_text[5:].strip()
                    sub_color = TEXT_RED
                elif sub_text.startswith('[GREEN]'):
                    sub_text = sub_text[7:].strip()
                    sub_color = TEXT_GREEN
                elif sub_text.startswith('[ORANGE]'):
                    sub_text = sub_text[8:].strip()
                    sub_color = TEXT_ORANGE

            # 主行换行后逐行绘制，副行跟在后面，整体垂直居中
            main_lines = wrap_text(draw, main_text, inner_w, F_CELL, True)
            sub_lines = wrap_text(draw, sub_text, inner_w, F_SUB, False) if sub_color is not None else []

            content_h = len(main_lines) * MAIN_LINE_H
            if sub_lines:
                content_h += 4 + len(sub_lines) * SUB_LINE_H
            sy = y + max(4, (CELL_H - content_h) // 2)

            for ln in main_lines:
                draw_mixed_text(
                    draw, ln, color,
                    (cx + CELL_PAD, sy, cx + cw - CELL_PAD, sy + MAIN_LINE_H),
                    F_CELL, bold=True,
                )
                sy += MAIN_LINE_H

            if sub_lines:
                sy += 4
                for ln in sub_lines:
                    draw_mixed_text(
                        draw, ln, sub_color,
                        (cx + CELL_PAD, sy, cx + cw - CELL_PAD, sy + SUB_LINE_H),
                        F_SUB, bold=False,
                    )
                    sy += SUB_LINE_H

            x += cw

        # 行分隔线
        draw.line(
            [PADDING_X, y + CELL_H, PADDING_X + sum(col_w), y + CELL_H],
            fill='#E5E7EB',
            width=1,
        )
        row_y += CELL_H

    im.save(output_path, 'PNG')
    return im.size


# ===== 测试 =====
if __name__ == '__main__':
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else 'test-table.png'

    headers = ['模型', '调整前价格\n(每百万Token)', '调整后价格\n(每百万Token)', '变化说明']
    rows = [
        ['[ORANGE]GPT-5.6 Luna\n入门级', '输入价格  $1.00\n输出价格  $6.00',
         '[GREEN]输入价格  $0.20\n[GREEN]输出价格  $1.20', '[RED]🔻 输入降价 80%\n[RED]🔻 输出降价 80%'],
        ['[ORANGE]GPT-5.6 Terra\n日常主力', '输入价格  $2.50\n输出价格  $15.00',
         '[GREEN]输入价格  $2.00\n[GREEN]输出价格  $12.00', '[RED]🔻 输入降价 20%\n[RED]🔻 输出降价 20%'],
        ['[ORANGE]GPT-5.6 Sol\n速度旗舰', '输入价格  $5.00\n输出价格  $30.00',
         '输入价格  $5.00\n输出价格  $30.00', '[ORANGE]⚡ 新增 Fast mode\n[ORANGE]速度最高 2.5 倍'],
    ]

    make_comparison_table(
        headers, rows, out,
        col_widths=[1.3, 1.2, 1.2, 1.3],
    )
    print(f'Table saved: {out}')
