#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""宝藏工具素材库（Tool Vault）。

解决日更专栏最大的敌人：重复选题和素材断货。
- 每次扫描的候选池进库，全量留档，不丢
- 写过的东西标记 published，后续扫描自动避开
- 按天算「库存深度」：够写几天，不够就提前预警
- 支持从 history.yaml 回填已发布记录（一次性的冷启动）

库文件是一个 JSON，放在工作区（不要放技能目录，那是只读的参考资料）。

用法:
    # 首次建库 + 从 wewrite history 回填已写过的东西
    python tool_vault.py init --vault vault.json --seed-from-history
    # 存入扫描结果（自动去重，已写过的不会重复进待写队列）
    python tool_vault.py ingest --vault vault.json --from candidates.json
    # 查看库存
    python tool_vault.py status --vault vault.json
    # 取下一个待写选题（库存不足会提示）
    python tool_vault.py next --vault vault.json
    # 标记已发布
    python tool_vault.py mark --vault vault.json --name owner/repo --run-id 20260916-xxxx

退出码:
    0 正常
    1 库存低于阈值（status/next 时用于提醒）
    2 参数或文件错误
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CST = timezone(timedelta(hours=8))

# 库存阈值：待写项少于这个数就提醒补货
LOW_STOCK_THRESHOLD = 5
# 待写项保质期：超过这个天数的候选热度已经凉了，自动降级
FRESH_DAYS = 21


def now():
    return datetime.now(CST)


def load(path):
    if not os.path.exists(path):
        return {"version": 1, "created_at": now().isoformat(), "items": [], "published": []}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(vault, path):
    vault["updated_at"] = now().isoformat()
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(vault, f, ensure_ascii=False, indent=2)


def norm(name):
    return (name or "").strip().lower()


def slug_of(name):
    """从 owner/repo 或标题里抠出关键词，用于跟 history 标题做模糊去重。"""
    s = norm(name)
    if "/" in s:
        s = s.split("/")[-1]
    return re.sub(r"[^a-z0-9]+", "", s)


# ------------------------------------------------------------------ 冷启动

def seed_from_history(vault, history_path):
    """从 wewrite 的 history.yaml 回填已写过的选题。

    history.yaml 里只有文章标题，没有仓库名。所以做两件事：
    1. 把标题整体存进 published，用于「标题级」去重
    2. 从标题里抽英文/数字 token，存成关键词，用于「项目级」模糊匹配

    注意 YAML 缩进：`- run_id:` 顶格，`  title:` 缩进两格，两个正则不能共用。
    """
    if not os.path.exists(history_path):
        print(f"[WARN] 找不到 {history_path}，跳过回填")
        return 0

    added = 0
    # 顶格是条目开始；缩进两格是字段
    run_re = re.compile(r"^-\s+run_id:\s*(\S+)")
    title_re = re.compile(r"^\s+title:\s*(.+?)\s*$")
    cur_run = None
    seen = {p.get("title") for p in vault.get("published", [])}

    with open(history_path, encoding="utf-8") as f:
        for line in f:
            m = run_re.match(line)
            if m:
                cur_run = m.group(1)
                continue
            t = title_re.match(line)
            if not t:
                continue
            title = t.group(1).strip().strip("'\"")
            if not title or title in seen:
                continue
            seen.add(title)
            # 抽关键词：英文单词（>=4 字）+ 数字串 + 大写缩写
            kws = re.findall(r"[A-Za-z][A-Za-z0-9\-\.]{3,}", title)
            kws += re.findall(r"\d{2,}", title)
            # 大写缩写单独抓一遍（DSH / RAG / MCP 这类，常出现在纯中文标题里）
            kws += re.findall(r"\b[A-Z]{2,6}\b", title)
            vault.setdefault("published", []).append({
                "title": title,
                "run_id": cur_run,
                "keywords": sorted({k.lower() for k in kws}),
                "seeded_at": now().isoformat(),
            })
            added += 1
    return added


# ------------------------------------------------------------------ 去重

def is_published(item, vault):
    """判断候选是否已经写过。

    三级判定，从严到宽：
    1. 仓库全名精确命中 published 里的 repo 字段
    2. 仓库名 slug 与已写文章的任一关键词完全相等（如 unsloth、dsh-desktop）
    3. 候选的仓库名/描述里命中 >=1 个高辨识度关键词（长度 >=5、非泛化词）

    第 3 条只算一个命中就拦，是因为日更专栏里「同一个项目写两次」比
    「漏掉一个候选」严重得多 —— 素材库库存永远比重复安全。
    """
    name = norm(item.get("name"))
    repo = norm(name.split("/")[-1]) if "/" in name else name
    slug = slug_of(item.get("name"))
    desc = norm(item.get("desc"))

    # 泛化词不进关键词匹配，否则 "model"/"agent"/"code" 会把所有候选全拦掉
    stop = {
        "model", "models", "agent", "agents", "code", "coding", "tool", "tools",
        "open", "source", "opensource", "data", "test", "base", "core", "main",
        "https", "http", "github", "com", "the", "and", "for", "with", "from",
        "2026", "2025", "deepseek", "qwen", "claude", "gpt", "llama", "kimi",
    }

    for p in vault.get("published", []):
        # 1 仓库名精确
        if p.get("repo") and norm(p["repo"]) == name:
            return f"已写过（{p.get('title', '')[:30]}）"
        # 2 slug 与关键词完全相等
        kws = [k for k in (p.get("keywords") or []) if k not in stop and len(k) >= 4]
        if slug and slug in kws:
            return f"已写过（{p.get('title', '')[:30]}）"
        # 3 高辨识度关键词命中（>=5 字，防止 "rune" 命中 "harness" 这类误伤）
        strong = [k for k in kws if len(k) >= 5]
        hits = [k for k in strong if k in repo or k in slug or (desc and k in desc)]
        if hits:
            return f"疑似重复（命中 {', '.join(hits[:3])} ← {p.get('title', '')[:26]}）"
    return None


# ------------------------------------------------------------------ 命令

def cmd_init(args):
    vault = load(args.vault)
    if args.seed_from_history:
        n = seed_from_history(vault, args.history)
        print(f"从 history 回填 {n} 篇已发布记录")
    save(vault, args.vault)
    print(f"素材库就绪：{args.vault}")
    print(f"  已发布 {len(vault.get('published', []))} 篇")
    print(f"  待写   {len([i for i in vault.get('items', []) if i.get('status') == 'pending'])} 个")
    return 0


def cmd_rebuild(args):
    """用最新的去重规则重建 published 关键词（改了规则后跑一次）。

    只重建 published 的 keywords，不动 items，也不丢已发布记录。
    """
    vault = load(args.vault)
    for p in vault.get("published", []):
        title = p.get("title", "")
        kws = re.findall(r"[A-Za-z][A-Za-z0-9\-\.]{3,}", title)
        kws += re.findall(r"\d{2,}", title)
        kws += re.findall(r"\b[A-Z]{2,6}\b", title)
        p["keywords"] = sorted({k.lower() for k in kws})
    save(vault, args.vault)
    print(f"重建 {len(vault.get('published', []))} 篇已发布记录的关键词")
    return 0


def cmd_ingest(args):
    vault = load(args.vault)
    if not os.path.exists(args.src):
        print(f"[FATAL] 找不到扫描结果 {args.src}")
        return 2
    with open(args.src, encoding="utf-8") as f:
        data = json.load(f)

    existing = {norm(i["name"]) for i in vault.get("items", [])}
    added, dup_pub, dup_pool, junk = 0, 0, 0, 0

    for c in data.get("candidates", []):
        name = c.get("name")
        if not name:
            continue
        if norm(name) in existing:
            dup_pool += 1
            continue
        reason = is_published(c, vault)
        if reason:
            dup_pub += 1
            c.setdefault("notes", []).append(reason)
            c["status"] = "skipped-published"
            vault.setdefault("items", []).append(c)
            existing.add(norm(name))
            continue
        # 未过门槛的进库但状态标低优先
        c["status"] = "pending" if c.get("qualified") else "low-priority"
        c["ingested_at"] = now().isoformat()
        c["first_seen"] = now().strftime("%Y-%m-%d")
        vault.setdefault("items", []).append(c)
        existing.add(norm(name))
        added += 1

    save(vault, args.vault)
    print(f"摄入完成：新增 {added} 个（跳过已发布 {dup_pub}，已在库 {dup_pool}）")
    return cmd_status(args)


def cmd_status(args):
    vault = load(args.vault)
    items = vault.get("items", [])
    pending = [i for i in items if i.get("status") == "pending"]

    today = now()
    fresh, stale = [], []
    for i in pending:
        fs = i.get("first_seen")
        try:
            age = (today - datetime.strptime(fs, "%Y-%m-%d").replace(tzinfo=CST)).days
        except Exception:
            age = 0
        (fresh if age <= FRESH_DAYS else stale).append((age, i))

    fresh.sort(key=lambda t: t[1].get("score", 0), reverse=True)

    print()
    print("=" * 62)
    print(f"宝藏工具素材库　{args.vault}")
    print("=" * 62)
    print(f"  已发布文章      {len(vault.get('published', []))} 篇")
    print(f"  待写（新鲜）    {len(fresh)} 个")
    print(f"  待写（已过期）  {len(stale)} 个  ← 超过 {FRESH_DAYS} 天，热度已凉")
    print(f"  低优先          {len([i for i in items if i.get('status') == 'low-priority'])} 个")
    print()

    if fresh:
        print(f"可用选题（按评分，库存深度 ≈ {len(fresh)} 天）：")
        for rank, (age, i) in enumerate(fresh[:15], 1):
            print(f"  {rank:2d}. [{i.get('score', 0):5.1f}] {i['name'][:46]:46s} "
                  f"{i.get('gate_score', 0)}/9  {age}天前入库")
    else:
        print("可用选题：0 —— 今天必须先扫描补货。")

    if len(fresh) < LOW_STOCK_THRESHOLD:
        print()
        print(f"[!] 库存 {len(fresh)} 个，低于阈值 {LOW_STOCK_THRESHOLD}。")
        print("    建议：提高 --window 到 14 天、降 --min-stars 到 200，或多跑一次扫描。")
        return 1
    return 0


def cmd_next(args):
    vault = load(args.vault)
    pending = [i for i in vault.get("items", []) if i.get("status") == "pending"]
    if not pending:
        print("[!] 没有待写选题，先跑 tool_radar.py 再 ingest。")
        return 1
    pending.sort(key=lambda i: i.get("score", 0), reverse=True)
    top = pending[0]
    print(json.dumps(top, ensure_ascii=False, indent=2))
    print()
    print(f"下一个选题：{top['name']}")
    print(f"  链接   {top.get('url')}")
    print(f"  评分   {top.get('score')}（门槛 {top.get('gate_score')}/9）")
    print(f"  增速   {top.get('star_velocity')} ★/天（{top.get('velocity_basis')}）")
    if not top.get("velocity_exact"):
        print("  [!] 增速是近似值，正文里不要写成精确数字")
    return 0


def cmd_mark(args):
    vault = load(args.vault)
    hit = None
    for i in vault.get("items", []):
        if norm(i.get("name")) == norm(args.name):
            hit = i
            break
    if not hit:
        print(f"[WARN] 库里没有 {args.name}，仍会写入已发布列表")
        hit = {"name": args.name, "keywords": []}
    hit["status"] = "published"
    hit["published_at"] = now().isoformat()
    hit["run_id"] = args.run_id
    if args.title:
        hit["published_title"] = args.title

    kws = hit.get("keywords")
    if not kws:
        kws = re.findall(r"[A-Za-z][A-Za-z0-9\-\.]{3,}", args.name.split("/")[-1])
    vault.setdefault("published", []).append({
        "title": args.title or args.name,
        "run_id": args.run_id,
        "repo": args.name,
        "keywords": sorted({k.lower() for k in kws}),
        "published_at": now().isoformat(),
    })
    save(vault, args.vault)
    print(f"已标记发布：{args.name}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="宝藏工具素材库")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="建库；--seed-from-history 冷启动回填")
    p.add_argument("--vault", required=True)
    p.add_argument("--seed-from-history", action="store_true")
    p.add_argument("--history", default=os.path.expanduser("~/.wewrite/history.yaml"))
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", help="把扫描结果存入库")
    p.add_argument("--vault", required=True)
    p.add_argument("--from", dest="src", required=True)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("status", help="查看库存")
    p.add_argument("--vault", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("rebuild", help="按最新规则重建 published 关键词")
    p.add_argument("--vault", required=True)
    p.set_defaults(func=cmd_rebuild)

    p = sub.add_parser("next", help="取下一个待写选题")
    p.add_argument("--vault", required=True)
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("mark", help="标记已发布")
    p.add_argument("--vault", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--title", default=None)
    p.set_defaults(func=cmd_mark)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
