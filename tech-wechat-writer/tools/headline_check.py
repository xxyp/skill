#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「大模型前线观察」标题爆款气质与格式禁令机械自检器。

用法：
    python headline_check.py "1.6 万亿参数只激活 480 亿，美团把失败轨迹炼成了训练数据"
    python headline_check.py --file article.md
    python headline_check.py --batch "候选标题1" "候选标题2" "候选标题3"
    python headline_check.py --file article.md --json

规则口径见 references/headline-craft.md。
ERROR 退出码 1（格式硬违规，必须改）；WARN 退出码 0（供人工创意取舍，用户钦定标题带 WARN 也照常保留）。
"""

import argparse
import json
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

MAX_LEN = 64
GOOD_LEN = 36

# 寡淡目录词、空洞震惊词与审稿腔弱疑问
WEAK_WORDS = [
    "解读", "浅析", "综述", "一文看懂", "全面解析", "深度剖析", "深度解析",
    "聊聊", "谈谈", "简析", "那些事", "你需要知道", "关于",
    "能复现吗", "凭什么", "如何看待", "意味着什么",
    "震惊", "史诗级", "颠覆一切", "王炸！",
]

# 高交付感、高反差强动作词库（融合本号高赞语料与 7 大标杆号高频动词）
ACTION_WORDS = [
    "做出", "交出", "交付", "撬开", "抬进", "压到", "压进", "塞进",
    "自改", "修自己", "重建", "跑通", "跑平", "跑赢", "反超", "拿下", "登顶",
    "拉到", "提到", "冲到", "冲上", "暴涨", "暴增", "狂揽", "涨粉",
    "砍掉", "砍半", "砍到", "省下", "白捡", "打到", "卷进",
    "炼成", "筛成", "变成", "蒸馏", "激活", "开源", "放出", "拆解",
    "搓出", "吐出", "改掉", "改写", "撬动", "包圆", "实测",
]

JARGON = [
    "切片", "benchmark", "Benchmark", "OSWorld", "SWE-bench",
    "SFT", "GRPO", "DPO", "AIME", "MMLU", "GPQA",
]

ANCHORS = [
    "视频", "录屏", "游戏", "王者荣耀", "PPT", "Excel", "Word", "B站", "Blender",
    "表格", "文件", "代码", "报告", "地图", "图片", "照片", "海报", "屏幕", "键盘",
    "播客", "网页", "仓库", "显卡", "3090", "4090", "24G", "16G", "Mac", "笔记本", "手机",
    "模型锁", "账单", "API", "终端", "插件", "智能体", "知识库", "训练数据",
]


def strip_title(text):
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# ") and not s.startswith("## "):
            return s[2:].strip()
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("---"):
            return s.lstrip("# ").strip()
    return ""


def check(title):
    issues = []
    level = "PASS"

    def add(severity, msg):
        nonlocal level
        issues.append({"level": severity, "message": msg})
        if severity == "ERROR":
            level = "ERROR"
        elif severity == "WARN" and level == "PASS":
            level = "WARN"

    if not title:
        add("ERROR", "标题为空")
        return {"title": title, "length": 0, "level": level, "issues": issues}

    # 1. 硬性格式禁令（与 check_format.py 完全对齐：放行 dsh-fish / dsh-video-storyboard 等小写开源仓库包名）
    title_no_pkg = re.sub(r"[（(][a-z0-9_.-]+[)）]|\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b", "", title)
    if re.search(r"\s[-—–]\s", title_no_pkg) or re.search(r"[A-Za-z]+\d*[-—–]\d", title_no_pkg):
        add("ERROR", "出现横线分隔符或型号连字符（如 GLM-5.3 请连写为 GLM5.3，Qwen3.8-27B 写为 Qwen3.8 27B）")
    if ":" in title or "：" in title:
        add("ERROR", "出现冒号，标题严禁用 : / ： 做分隔，请改用逗号或空格")
    if "|" in title or "｜" in title:
        add("ERROR", "出现竖线装饰符，请去掉")

    # 2. 字数上限（微信接口硬上限 64 字符；扣除括号内包名后按英文半宽折算建议 ≤36 视觉字宽）
    n = len(title)
    n_eff = sum(0.5 if ord(c) < 128 else 1.0 for c in title_no_pkg)
    if n > MAX_LEN:
        add("ERROR", f"标题 {n} 字，超过微信公众号 {MAX_LEN} 字符硬上限")
    elif n_eff > GOOD_LEN:
        add("WARN", f"标题视觉字宽 {n_eff:.0f}（总字符 {n}），建议精简到 {GOOD_LEN} 字宽以内以防列表折叠")
    elif n < 14:
        add("WARN", f"标题仅 {n} 字，信息增量偏少，建议补上具体数字反差或交付物")

    # 3. 数字与小数并排检查（整数视觉锤原则）
    if not re.search(r"\d|[一二三四五六七八九十百千万亿两]", title):
        add("WARN", "缺少数字锚点，建议加入时间压缩、整数参数反差或省钱比例")
    else:
        # 排除常见型号名如 Qwen3.8 / GLM5.3 / LongCat2.5 后，检查是否并排塞了两个小数跑分
        scrubbed = re.sub(r"[A-Za-z]+\s*\d+\.\d+", "", title)
        decimals = re.findall(r"\d+\.\d+", scrubbed)
        if len(decimals) >= 2:
            add(
                "WARN",
                f"标题并排出现多个小数（{', '.join(decimals)}），读者难以一眼算出倍数；建议标题取整数当视觉锤，精确小数留正文",
            )

    # 4. 弱词与审稿腔拦截
    hit_weak = [w for w in WEAK_WORDS if w in title]
    if hit_weak:
        add("WARN", "命中弱词/审稿腔：" + "、".join(hit_weak) + "（建议改为结果前置与强动作陈述句）")

    # 5. 强动作动词检查
    if not any(w in title for w in ACTION_WORDS):
        add("WARN", "未命中常见强动作词（做出/冲到/压进/炼成/反超/白捡…），请人工确认画面感是否足够")

    # 6. 纯术语无大众锚点提示
    hit_jargon = [w for w in JARGON if w in title]
    if hit_jargon and not any(w in title for w in ANCHORS):
        add("WARN", "含专业缩写 " + "、".join(hit_jargon) + " 但缺少大众场景/硬件锚点，泛读者易划走")

    return {"title": title, "length": n, "level": level, "issues": issues}


def main():
    ap = argparse.ArgumentParser(description="标题爆款气质与格式禁令自检")
    ap.add_argument("title", nargs="?", help="单条标题文本")
    ap.add_argument("--file", help="从 Markdown 文件读取 # 一级标题")
    ap.add_argument("--batch", nargs="+", help="一次批量检验多条候选标题")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    if args.batch:
        results = [check(t.strip()) for t in args.batch]
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for idx, r in enumerate(results, 1):
                print(f"[{idx}] ({r['length']}字 | {r['level']}) {r['title']}")
                for iss in r["issues"]:
                    print(f"    - [{iss['level']}] {iss['message']}")
        return 1 if any(r["level"] == "ERROR" for r in results) else 0

    if args.file:
        with open(args.file, encoding="utf-8") as f:
            title = strip_title(f.read())
    elif args.title:
        title = args.title.strip()
    else:
        ap.error("请传入标题文本，或使用 --file / --batch")

    r = check(title)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"标题：{r['title']}")
        print(f"字数：{r.get('length', 0)} | 结论：{r['level']}")
        for i in r["issues"]:
            print(f"  [{i['level']}] {i['message']}")
        if not r["issues"]:
            print("  [PASS] 形式与爆款要素全部过关！")
    return 1 if r["level"] == "ERROR" else 0


if __name__ == "__main__":
    sys.exit(main())
