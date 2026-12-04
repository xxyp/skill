#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""「大模型前线观察」公众号文章排版硬规则 + 中文去 AI 味机械校验器。

把 SKILL.md、theme-playbooks.md、anti-ai-slop-zh.md 里的规则变成机器门禁。
推送草稿箱前必须跑一遍，有 ERROR 直接拦下（退出码 1）。

用法:
    python check_format.py article-illustrated.md --type model-release --cover images/cover.png
    python check_format.py article-illustrated.md --type open-source
    python check_format.py article-illustrated.md --type roundup-list --json

支持主题 (--type):
    六大标准主题: model-release | open-source | tech-deep | local-deploy | industry-lens | roundup-list
    向后兼容别名: release | tutorial | deep | hot | auto

退出码:
    0  无 ERROR（WARN 不阻断，但建议在 Phase 4/7 顺手打磨干净）
    1  存在阻断级 ERROR
    2  文件读取失败
"""

import argparse
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ---------------------------------------------------------------- 口径配置

WORD_COUNT_RANGE = {
    # 六大主题矩阵
    "model-release": (2200, 4000),  # 重磅模型首发与评测
    "open-source": (1200, 2400),    # 开源神器与单品深扒（含宝藏工具日更）
    "tech-deep": (2000, 3500),      # 论文架构与后训练精读
    "local-deploy": (1300, 2300),   # 本地部署与显存算账
    "industry-lens": (1500, 2800),  # 前线格局与深度观察
    "roundup-list": (1500, 3000),   # 开源周榜与生态盘点
    # 旧版别名兼容
    "hot": (800, 1500),
    "tutorial": (1200, 2500),
    "deep": (2000, 3500),
    "release": (2200, 4000),
    "auto": (800, 4000),
}

# 微信公众号草稿正文图片硬上限为 10 张（超过 10 张末尾会被静默丢弃）
WECHAT_HARD_IMAGE_MAX = 10

IMAGE_RANGE = {
    "model-release": (5, 10),
    "open-source": (3, 8),
    "tech-deep": (4, 10),
    "local-deploy": (3, 7),
    "industry-lens": (3, 8),
    "roundup-list": (4, 10),
    # 旧版别名兼容
    "hot": (3, 6),
    "tutorial": (3, 8),
    "deep": (4, 10),
    "release": (5, 10),
    "auto": (3, 10),
}

# 结尾 4 行模块关键锚点
ENDING_ANCHORS = ["一键三连", "欢迎在评论区", "点亮星标"]
RE_CENTER = re.compile(r'align\s*=\s*["\']center["\']|text-align\s*:\s*center', re.I)
RE_CURVED_ATTR = re.compile(r'align\s*=\s*[“”‘’]center[“”‘’]', re.I)
RE_BOLD = re.compile(r"<strong\b|<b\b", re.I)

# h2/h3 编号标题：拦截「一、」「1. 」「01｜」「第一章」，但放行「12.4分钟」「3.8B」小数模型名
RE_H2_NUMBERED = re.compile(
    r"^#{2,3}\s*(?:"
    r"[一二三四五六七八九十百]+\s*[、．.|｜]|"
    r"第[一二三四五六七八九十百0-9]+[部章节条篇]\s*|"
    r"[0-9]{1,2}(?:[、]|\s*[|｜]|[．.](?!\d)\s*)"
    r")"
)
RE_H2_COLON = re.compile(r"^#{2,3}\s*.*[：:]")
RE_TABLE_ROW = re.compile(r"^\s*\|")
RE_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
RE_CAPTION_SOURCE = re.compile(r"^\s*[（(*_]*\s*(?:图片)?来源[:：]")
RE_CAPTION_GENERIC = re.compile(r"^\*\s*(?:[图说][：:])?[^*]+\*\s*$|^图\s*[0-9一二三四五六七八九十]*\s*[：:|｜]\s*")
RE_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")

# 阻断级元叙述与调研考据词（用户 2026-11-09 明确严禁）
FORBIDDEN_META_PHRASES = [
    "我拿到的图文",
    "线索原文",
    "分属三处",
    "这三组数其实",
    "本文将从以下",
    "本文旨在",
]

# 警告级典型中文 AI 腔、公文套话与口径唠叨词
AI_SLOP_PHRASES = [
    ("旨在为", "README 翻译腔「旨在为…」，请改为具体场景与动作"),
    ("开箱即用的解决方案", "说明书套话「开箱即用的解决方案」，请写具体怎么用"),
    ("赋能开发者", "公关黑话「赋能开发者」，请改为省了多少时间/Token"),
    ("生态闭环", "公关黑话「生态闭环」，请删去或改写具体链路"),
    ("展现出卓越的性能", "AI 套话「展现出卓越的性能」，请直接给核心指标反差"),
    ("实现了范式转移", "AI 套话「范式转移」，请写具体改了哪层机制"),
    ("综上所述", "八股收尾词「综上所述」，请直接给干脆结论"),
    ("总而言之", "八股收尾词「总而言之」，请删去"),
    ("不难发现", "AI 过渡套话「不难发现」，请直接陈述事实"),
    ("值得注意的是", "高频 AI 口头禅「值得注意的是」，删掉后直接写内容更有力"),
    ("需要指出的是", "审稿腔「需要指出的是」，请删去"),
    ("这里必须说清楚", "作者介入考据腔「这里必须说清楚」，请直接给干净结论"),
    ("非等条件对照", "口径辨析考据腔「非等条件对照」，条件请缩进括号几个字内"),
    ("下面我们来看看", "报幕式过渡「下面我们来看看」，请换事件/痛点钩子"),
    ("接下来让我们", "报幕式过渡「接下来让我们」，请换自然追问或转折"),
]

RE_OPENING_CLICHE = re.compile(
    r"(?:随着(?:人工智能|大模型|AI技术)的|众所周知|近年来，|在当今.*时代|近日，[^，。]{2,20}(?:正式发布|宣布推出))"
)

MECHANICAL_SEQ_WORDS = [
    "首先是", "接下来是", "第三部分是", "第四部分是",
    "第一样是", "第二样是", "第三样是", "与此同时，", "此外，",
]

# 匹配小数分值或百分比（用于检测把整张 benchmark 表抄成文字墙）
RE_SCORE_TOKEN = re.compile(r"\b\d{1,3}\.\d{1,2}%?|\b\d{1,3}%")


# ---------------------------------------------------------------- 基础工具

def strip_code_blocks(lines):
    """剥离 fenced code block 内部内容（保留行号对齐），防止代码块内注释误触发标题/表格/分割线规则。"""
    cleaned = []
    in_code = False
    fence_char = None
    code_lines = set()
    for i, line in enumerate(lines):
        m = RE_FENCE.match(line)
        if m:
            marker = m.group(1)[0]
            if not in_code:
                in_code = True
                fence_char = marker
            elif marker == fence_char:
                in_code = False
                fence_char = None
            cleaned.append("")
            code_lines.add(i)
            continue
        if in_code:
            cleaned.append("")
            code_lines.add(i)
        else:
            cleaned.append(line)
    return cleaned, code_lines


def is_frontmatter_separator(lines, idx):
    """判断文件顶部的 --- 是否属于 YAML frontmatter。"""
    if idx > 8 or not lines or lines[0].strip() != "---":
        return False
    if idx == 0:
        return True
    # 找到第一个闭合的 ---
    for j in range(1, min(len(lines), 9)):
        if lines[j].strip() == "---":
            return idx == j
    return False


def count_chinese(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def image_range(article_type):
    return IMAGE_RANGE.get(article_type, IMAGE_RANGE["auto"])


# ---------------------------------------------------------------- 专项检查

def check_headings(cleaned, errors, warns):
    for i, line in enumerate(cleaned, 1):
        if not line.startswith("#"):
            continue

        # 一级标题（文章主标题）：放行括号内或小写开源包名连字符（如 dsh-fish / dsh-video-storyboard），拦截横线分隔与型号连字符（如 GLM-5.3）
        if line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
            title_no_pkg = re.sub(r"[（(][a-z0-9_.-]+[)）]|\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b", "", title)
            if re.search(r"\s[-—–]\s", title_no_pkg) or re.search(r"[A-Za-z]+\d*[-—–]\d", title_no_pkg):
                errors.append(
                    f"L{i} 主标题含横线分隔或型号连字符，型号名请连写或空格（GLM-5.3 → GLM5.3）：{title}"
                )
            if "：" in title or ":" in title:
                errors.append(f"L{i} 主标题含冒号，请改用逗号或空格断句：{title}")
            if "|" in title or "｜" in title:
                errors.append(f"L{i} 主标题含竖线装饰，请去掉：{title}")
            vis_len = sum(0.5 if ord(c) < 128 else 1.0 for c in title_no_pkg)
            if len(title) > 64:
                errors.append(f"L{i} 主标题 {len(title)} 字，超过微信公众号 64 字符硬上限：{title}")
            elif vis_len > 36:
                warns.append(f"L{i} 主标题视觉字宽 {vis_len:.0f} 字偏长，注意核心爆点前置防折叠：{title}")
            continue

        # 二三级章节标题
        if RE_H2_NUMBERED.match(line):
            errors.append(
                f"L{i} 章节标题带序号装饰，请改为纯文字短语或陈述句（居中由主题自动渲染）：{line.strip()}"
            )
        elif RE_H2_COLON.match(line):
            errors.append(f"L{i} 章节标题含冒号，请改为无冒号短句：{line.strip()}")
        elif "|" in line or "｜" in line:
            errors.append(f"L{i} 章节标题含竖线装饰，请去掉：{line.strip()}")


def check_dividers(cleaned, raw_lines, errors):
    """检查正文水平分隔线（已排除代码块与 YAML frontmatter）。"""
    for i, line in enumerate(cleaned):
        stripped = line.strip()
        if stripped in ("---", "***", "___") or stripped.startswith("━━━━"):
            if is_frontmatter_separator(raw_lines, i):
                continue
            errors.append(
                f"L{i+1} 正文使用了水平分隔线「{stripped[:8]}」，章节与结尾模块之间请只用空行"
            )


def check_tables(cleaned, errors):
    for i, line in enumerate(cleaned, 1):
        if RE_TABLE_ROW.match(line):
            errors.append(
                f"L{i} 出现 Markdown 表格，微信公众号移动端会截断错位；"
                f"请改用 table_style.py 生成 PNG 并跑 check_tables.py 预检"
            )


def check_word_count(cleaned, article_type, warns):
    body_text = "\n".join(cleaned)
    n = count_chinese(body_text)
    low, high = WORD_COUNT_RANGE.get(article_type, WORD_COUNT_RANGE["auto"])
    if n > high:
        warns.append(
            f"正文中文字符 {n} 字，超过 {article_type} 建议上限 {high} 字，注意砍掉背景铺垫与图表数字复述"
        )
    elif n < low:
        warns.append(
            f"正文中文字符 {n} 字，低于 {article_type} 建议下限 {low} 字（若已将榜单交由图片承载可忽略，切勿抄表凑字数）"
        )
    return n


def check_images(cleaned, base_dir, errors, warns, article_type="auto", cover_path=None):
    images = []
    for i, line in enumerate(cleaned):
        for m in RE_IMAGE.finditer(line):
            images.append({"line": i + 1, "alt": m.group(1), "path": m.group(2).strip()})

    n = len(images)
    img_min, img_max = image_range(article_type)
    if n > WECHAT_HARD_IMAGE_MAX:
        errors.append(
            f"正文配图 {n} 张，超过微信公众号 {WECHAT_HARD_IMAGE_MAX} 张硬上限（第 11 张起发布时会被静默丢弃）！"
        )
    elif n < img_min:
        warns.append(f"正文配图 {n} 张，低于 {article_type} 建议区间 {img_min}-{img_max} 张")
    elif n > img_max:
        warns.append(f"正文配图 {n} 张，超过 {article_type} 建议区间 {img_min}-{img_max} 张")

    cover_abs = os.path.abspath(cover_path) if cover_path and os.path.exists(cover_path) else None
    seen_paths = {}

    try:
        from PIL import Image as PILImage
    except ImportError:
        PILImage = None

    for img in images:
        ln = img["line"]
        raw_path = img["path"].split()[0] if img["path"] else ""

        # 1. 描述性 alt 必填
        if not img["alt"].strip():
            errors.append(f"L{ln} 图片缺少描述性 alt 文字")

        # 2. Windows 反斜杠路径拦截（wewrite publish 会把 \. 当转义吞掉导致丢图）
        if "\\" in raw_path:
            errors.append(
                f"L{ln} 图片路径含反斜杠「\\」，wewrite publish 会吞转义导致漏传，请统一改用正斜杠「/」：{raw_path}"
            )

        # 3. 重复引用同一张图检查
        norm_key = raw_path.replace("\\", "/").lower()
        if norm_key in seen_paths:
            warns.append(f"L{ln} 图片与 L{seen_paths[norm_key]} 重复引用了同一路径：{raw_path}")
        elif norm_key:
            seen_paths[norm_key] = ln

        # 4. 图注检查（图片下方不加任何图注说明行）
        nxt = cleaned[ln] if ln < len(cleaned) else ""
        if nxt.strip() and (RE_CAPTION_SOURCE.search(nxt) or RE_CAPTION_GENERIC.match(nxt.strip())):
            warns.append(
                f"L{ln+1} 图片下方疑似存在图注说明行（{nxt.strip()[:36]}），现行规范不加图注，请融进正文"
            )

        # 5. 本地文件存在性与真实格式校验（防 WebP / GIF / 伪装成 JPG 的 WebP 触发微信 40137）
        if raw_path and not raw_path.startswith(("http://", "https://")):
            full = raw_path if os.path.isabs(raw_path) else os.path.join(base_dir, raw_path)
            if not os.path.exists(full):
                errors.append(f"L{ln} 图片文件不存在：{raw_path}")
                continue

            if cover_abs and os.path.abspath(full) == cover_abs:
                errors.append(
                    f"L{ln} 正文重复插入了封面图（{raw_path}），封面已由 --cover 单独上传，请从正文移除"
                )

            lower_p = raw_path.lower()
            if lower_p.endswith(".webp"):
                errors.append(f"L{ln} WebP 格式微信不支持（报 40137），请先转为 PNG：{raw_path}")
            elif lower_p.endswith(".gif"):
                errors.append(f"L{ln} GIF 动图微信草稿接口不支持（报 40137），请抽关键帧转 PNG：{raw_path}")
            elif PILImage is not None:
                try:
                    with PILImage.open(full) as im:
                        fmt = (im.format or "").upper()
                        if fmt in ("WEBP", "GIF", "AVIF"):
                            errors.append(
                                f"L{ln} 图片扩展名为 {os.path.splitext(raw_path)[1]} 但真实编码为 {fmt}，"
                                f"微信上传必报 40137，请用 PIL 重存为真 PNG/JPEG：{raw_path}"
                            )
                except Exception as exc:
                    errors.append(f"L{ln} 图片文件损坏或无法解码（{exc}）：{raw_path}")

    return n


def check_ending(lines, errors):
    """校验文末固定 4 行居中加粗 HTML 模块（顺序、居中、加粗、连续无空行、直引号属性）。"""
    tail_start = max(0, len(lines) - 45)
    tail_lines = lines[tail_start:]
    tail = "\n".join(tail_lines)

    # 先查弯引号污染 HTML 属性的经典高频事故
    for idx, line in enumerate(tail_lines):
        if RE_CURVED_ATTR.search(line):
            errors.append(
                f"L{tail_start + idx + 1} 结尾 HTML 属性引号被弯引号污染（align=“center”），"
                f'请改回英文直引号 align="center"'
            )

    last_pos = -1
    missing = []
    for anchor in ENDING_ANCHORS:
        pos = tail.find(anchor)
        if pos == -1:
            missing.append(anchor)
            continue
        if pos < last_pos:
            errors.append(f"结尾模块顺序错误：「{anchor}」出现在前一项之前")
        else:
            last_pos = pos

    if missing:
        errors.append(
            "结尾 4 行模块缺失项：" + "、".join(missing)
            + "。标准顺序：一键三连『点赞』『转发』『小心心』 / 欢迎在评论区留下你的想法！/ ✨ 点亮星标 ✨ / 账号定位"
        )
        return

    anchor_indices = []
    for anchor in ENDING_ANCHORS:
        for i, line in enumerate(tail_lines):
            if anchor in line:
                anchor_indices.append((anchor, i))
                if not (RE_CENTER.search(line) and RE_BOLD.search(line)):
                    errors.append(
                        f"结尾模块「{anchor}」未同时居中与加粗：{line.strip()[:60]}"
                        f' → 必须写成 <p align="center"><strong>…</strong></p>'
                    )
                break

    # 找第 4 行账号定位并检查连续无空行
    if len(anchor_indices) == 3:
        star_idx = anchor_indices[2][1]
        fourth_idx = None
        for j in range(star_idx + 1, len(tail_lines)):
            if tail_lines[j].strip():
                fourth_idx = j
                break
        if fourth_idx is None:
            errors.append("结尾 4 行模块缺少第 4 行（账号定位语）")
        else:
            line4 = tail_lines[fourth_idx]
            if not (RE_CENTER.search(line4) and RE_BOLD.search(line4)):
                errors.append(
                    f"结尾模块第 4 行（账号定位）未居中加粗：{line4.strip()[:60]}"
                    f' → 必须写成 <p align="center"><strong>…</strong></p>'
                )
            all_idx = [ anchor_indices[0][1], anchor_indices[1][1], anchor_indices[2][1], fourth_idx ]
            if all_idx != list(range(all_idx[0], all_idx[0] + 4)):
                errors.append("结尾 4 行模块之间插了空行或多余行，四行必须紧挨着连续书写")


def check_code_style(lines, warns):
    for i, line in enumerate(lines, 1):
        if RE_FENCE.match(line) and re.search(r"(background|color|#0{3,6}|#f{3,6})", line, re.I):
            warns.append(
                f"L{i} 代码块无需手写颜色样式，professional-clean 主题已自动渲染黑底白字：{line.strip()}"
            )


def check_cover(cover_path, errors, warns):
    if not cover_path:
        return
    if not os.path.exists(cover_path):
        errors.append(f"封面文件不存在：{cover_path}")
        return
    try:
        from PIL import Image
    except ImportError:
        warns.append("未安装 Pillow，跳过封面尺寸校验")
        return
    try:
        with Image.open(cover_path) as im:
            w, h = im.size
            if (w, h) != (900, 500):
                warns.append(f"封面尺寸为 {w}x{h}，微信标准为 900x500，建议裁剪缩放")
            if (im.format or "").upper() in ("WEBP", "GIF"):
                errors.append(f"封面真实格式为 {im.format}，微信不支持，请转 PNG/JPEG")
    except Exception as exc:
        errors.append(f"封面图片无法读取（{exc}）：{cover_path}")


def extract_prose_paragraphs(cleaned):
    """提取正文纯叙述段落列表 [(start_line_1based, text), ...]，跳过标题、图片、HTML、列表与引用框。"""
    paras = []
    buf = []
    start_ln = 1
    for idx, raw in enumerate(cleaned, 1):
        s = raw.strip()
        # 遇到空行、标题、纯图片行、HTML 标签行时结算当前段落
        is_special = (
            not s
            or s.startswith("#")
            or s.startswith("<p ")
            or s.startswith("</")
            or RE_IMAGE.match(s)
        )
        if is_special:
            if buf:
                paras.append((start_ln, " ".join(buf)))
                buf = []
            continue
        if not buf:
            start_ln = idx
        buf.append(s)
    if buf:
        paras.append((start_ln, " ".join(buf)))
    return paras


def check_chinese_ai_slop_and_theme(cleaned, article_type, n_chars, errors, warns):
    """原生中文 AI 腔、元叙述考据词、数据文字墙、段落呼吸感与分主题结构门禁。"""
    joined_clean = "\n".join(cleaned)

    # 1. 阻断级：调研考据过程与元叙述词（用户明确严禁）
    for i, line in enumerate(cleaned, 1):
        for phrase in FORBIDDEN_META_PHRASES:
            if phrase in line:
                errors.append(
                    f"L{i} 命中严禁出现的元叙述/考据词「{phrase}」（线索只作幕后调研，正文直接写核准事实）"
                )

    # 2. 警告级：中文 AI 套话与翻译说明书腔
    for phrase, hint in AI_SLOP_PHRASES:
        for i, line in enumerate(cleaned, 1):
            if phrase in line:
                warns.append(f"L{i} AI 腔提示：{hint}")
                break

    # 3. 警告级：机械顺序词扎堆
    seq_hits = []
    for w in MECHANICAL_SEQ_WORDS:
        if w in joined_clean:
            seq_hits.append(w.rstrip("，"))
    if len(seq_hits) >= 3:
        warns.append(
            f"全文连续出现机械顺序过渡词（{' / '.join(seq_hits)}），读感像说明书提纲，建议改用痛点或追问钩子衔接"
        )

    # 4. 破折号泛滥检测
    em_dash_count = joined_clean.count("——")
    if em_dash_count > 4:
        warns.append(
            f"全文破折号「——」出现 {em_dash_count} 次（建议 ≤3 次），高频破折号是典型 AI 生成句式"
        )

    # 5. 段落级扫描：公文开头、超长方砖段、榜单报菜名文字墙、单句换气段呼吸感
    paras = extract_prose_paragraphs(cleaned)

    # 开篇前 3 段检查公文套话
    for ln, ptext in paras[:3]:
        m = RE_OPENING_CLICHE.search(ptext)
        if m:
            warns.append(
                f"L{ln} 开篇出现公文式套话「{m.group(0)}」，前 120 字请直接上痛点账单、参数反差或社区现场"
            )

    # 检查开头是否残留旧版“3 条 bullet 目录地图”
    first_h2_line = next((i for i, l in enumerate(cleaned, 1) if l.startswith("## ")), len(cleaned))
    head_bullets = sum(
        1 for l in cleaned[:first_h2_line]
        if re.match(r"^\s*(?:[-*+]|\d+\.)\s+", l)
    )
    if head_bullets >= 3:
        warns.append(
            "首屏首个 ## 之前出现 ≥3 条列表项，疑似旧版「开头目录地图」；现行规范禁止报幕目录，请直接用故事/数字钩子进场"
        )

    # roundup-list 清单体专属检查：# 标题之后必须直接进第一个 ## 项目名（零导语）
    if article_type == "roundup-list":
        h1_idx = next((i for i, l in enumerate(cleaned) if l.startswith("# ") and not l.startswith("## ")), None)
        if h1_idx is not None:
            for j in range(h1_idx + 1, len(cleaned)):
                s = cleaned[j].strip()
                if not s:
                    continue
                if not s.startswith("## "):
                    errors.append(
                        f"L{j+1} roundup-list（周榜盘点）要求零导语：# 主标题后必须直接进入第一个 `## 项目名`，请删去开篇导语段"
                    )
                break

    short_breathers = 0
    for ln, ptext in paras:
        # 跳过纯链接行与列表项
        if ptext.startswith(("项目地址", "模型地址", "量化仓库", "官方文档", "论文地址", "-", "*", ">")):
            continue
        c_len = count_chinese(ptext)
        if 5 <= c_len <= 24:
            short_breathers += 1
        elif c_len > 145:
            warns.append(
                f"L{ln} 段落长达 {c_len} 中文字（手机屏超 5 行成文字墙），请拆分为 2-3 句短段"
            )

        # 榜单报菜名检测：单段内密集出现 ≥6 个小数分值/百分比
        score_hits = RE_SCORE_TOKEN.findall(ptext)
        if len(score_hits) >= 6:
            warns.append(
                f"L{ln} 单段密集堆砌 {len(score_hits)} 个分值/百分比（{', '.join(score_hits[:5])}…），"
                f"疑似把榜单抄成文字墙！全量数据请交由图片承载，正文只挑 1~2 个最强反差点"
            )

    if n_chars >= 1200 and article_type != "roundup-list" and short_breathers < 2:
        warns.append(
            f"全文几乎全是均质中长段（单句短段仅 {short_breathers} 处），建议穿插 3-5 处 8-22 字单句换气段提升阅读节奏"
        )

    return short_breathers


# ---------------------------------------------------------------- 主流程

def run_check(path, article_type="auto", cover=None):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return {"file": path, "fatal": f"读取失败：{e}", "errors": [], "warns": [], "stats": {}}

    lines = text.split("\n")
    cleaned, _ = strip_code_blocks(lines)
    base_dir = os.path.dirname(os.path.abspath(path))

    errors, warns = [], []

    check_headings(cleaned, errors, warns)
    check_dividers(cleaned, lines, errors)
    check_tables(cleaned, errors)
    n_chars = check_word_count(cleaned, article_type, warns)
    n_images = check_images(cleaned, base_dir, errors, warns, article_type, cover_path=cover)
    check_ending(lines, errors)
    check_code_style(lines, warns)
    check_cover(cover, errors, warns)
    short_breathers = check_chinese_ai_slop_and_theme(cleaned, article_type, n_chars, errors, warns)

    return {
        "file": path,
        "fatal": None,
        "errors": errors,
        "warns": warns,
        "stats": {
            "chinese_chars": n_chars,
            "images": n_images,
            "h2_count": sum(1 for l in cleaned if l.startswith("## ")),
            "short_breather_paras": short_breathers,
            "article_type": article_type,
        },
    }


def main():
    ap = argparse.ArgumentParser(description="公众号文章排版硬规则 + 中文去 AI 味校验")
    ap.add_argument("article", help="article.md / article-illustrated.md 路径")
    ap.add_argument(
        "--type",
        default="auto",
        choices=list(WORD_COUNT_RANGE.keys()),
        help="文章主题代号，默认 auto",
    )
    ap.add_argument("--cover", default=None, help="封面图片路径（可选，校验 900x500 及防正文重复）")
    ap.add_argument("--json", action="store_true", help="输出 JSON 格式结果")
    args = ap.parse_args()

    result = run_check(args.article, args.type, args.cover)

    if result["fatal"]:
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[FATAL] {result['fatal']}")
        sys.exit(2)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        s = result["stats"]
        print(f"文件：{result['file']}")
        if s:
            print(
                f"统计：主题={s.get('article_type')} | {s.get('chinese_chars', '-')} 中文字 | "
                f"{s.get('images', '-')} 张图 | {s.get('h2_count', '-')} 个 h2 | "
                f"{s.get('short_breather_paras', '-')} 个单句换气段"
            )
        print()
        if result["errors"]:
            print(f"[ERROR] {len(result['errors'])} 项阻断问题必须修复：")
            for e in result["errors"]:
                print(f"  - {e}")
        else:
            print("[OK] 无阻断级 ERROR")
        if result["warns"]:
            print(f"\n[WARN] {len(result['warns'])} 项文风/排版优化提示：")
            for w in result["warns"]:
                print(f"  - {w}")

    sys.exit(1 if result["errors"] else 0)


if __name__ == "__main__":
    main()
