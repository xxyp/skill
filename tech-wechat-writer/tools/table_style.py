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


def draw_mixed_text(draw, text, color, bbox, font_size, bold=False):
    """
    绘制混合 emoji + 文本，居中放在 bbox 内
    bbox: (x0, y0, x1, y1)
    返回: (总宽度, 总高度)
    """
    segments = split_emoji_text(text)
    if not segments:
        return 0, 0

    # 测量每段宽度
    widths = []
    for seg_text, is_emoji in segments:
        font = get_font(font_size, bold=bold, emoji=is_emoji)
        seg_bbox = draw.textbbox((0, 0), seg_text, font=font)
        widths.append(seg_bbox[2] - seg_bbox[0])
    total_w = sum(widths)

    # 垂直居中
    f_main = get_font(font_size, bold=bold, emoji=False)
    main_bbox = draw.textbbox((0, 0), '中', font=f_main)
    line_h = main_bbox[3] - main_bbox[1]
    y_center = (bbox[1] + bbox[3]) // 2 - line_h // 2

    # 水平居中 + 绘制
    x0, _, x1, _ = bbox
    start_x = (x0 + x1 - total_w) // 2
    cur_x = start_x
    for (seg_text, is_emoji), w in zip(segments, widths):
        font = get_font(font_size, bold=bold, emoji=is_emoji)
        # 垂直基线对齐：emoji 一般比中文高
        if is_emoji:
            seg_bbox = draw.textbbox((0, 0), seg_text, font=font)
            seg_h = seg_bbox[3] - seg_bbox[1]
            draw.text((cur_x, y_center + (line_h - seg_h) // 2 - 2), seg_text, fill=color, font=font)
        else:
            draw.text((cur_x, y_center), seg_text, fill=color, font=font)
        cur_x += w
    return total_w, line_h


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

    # 行高
    HEADER_H = 70
    CELL_H = 90

    # 画布宽（按 1080 缩放）
    TOTAL_W = 1080
    PADDING_X = 30
    INNER_W = TOTAL_W - PADDING_X * 2
    total_weight = sum(col_widths)
    col_w = [int(INNER_W * w / total_weight) for w in col_widths]

    # 画布高
    TABLE_H = HEADER_H + CELL_H * n_rows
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

    # 表头
    f_header = get_font(F_HEADER, bold=True)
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
        # 表头文字
        bbox = draw.textbbox((0, 0), h, font=f_header)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(
            (x + (col_w[i] - tw) / 2, y + (HEADER_H - th) / 2 - 4),
            h, fill=TEXT_DARK, font=f_header,
        )
        x += col_w[i]

    # 数据行
    f_cell = get_font(F_CELL, bold=True)
    f_sub = get_font(F_SUB)

    for r_idx, row in enumerate(rows):
        x = PADDING_X
        y = PADDING_X + HEADER_H + r_idx * CELL_H

        # 行底色（极淡的灰白交替）
        if r_idx % 2 == 0:
            row_bg = '#FAFAFA'
        else:
            row_bg = BG
        draw.rectangle([x, y, x + sum(col_w), y + CELL_H], fill=row_bg)

        for c_idx, cell in enumerate(row):
            cw = col_w[c_idx]
            cx = x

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

            # 绘制主行
            main_w, main_h = draw_mixed_text(
                draw, main_text, color,
                (cx, y + 18, cx + cw, y + 18 + F_CELL + 10),
                F_CELL, bold=True,
            )

            # 绘制副行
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
                draw_mixed_text(
                    draw, sub_text, sub_color,
                    (cx, y + 56, cx + cw, y + 56 + F_SUB + 10),
                    F_SUB, bold=False,
                )

            x += cw

        # 行分隔线
        draw.line(
            [PADDING_X, y + CELL_H, PADDING_X + sum(col_w), y + CELL_H],
            fill='#E5E7EB',
            width=1,
        )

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
