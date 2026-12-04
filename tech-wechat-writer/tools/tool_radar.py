#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""宝藏工具候选池扫描器（Tool Radar）。

为「每日一篇宝藏工具/Skill/插件」专栏服务：并行扫四路信源，产出结构化候选池，
再按八条硬门槛打分排序，最后输出 top N 供人工/模型确认选题。

设计要点（踩坑沉淀）：
- GitHub 搜索用 created + pushed 双过滤，拿的是「star 增速」不是「star 总量」。
  总量榜永远是那几个老项目，日更专栏需要的是「这两天刚起来的东西」。
- 星速用 snapshot 差值算：第一次跑出 baseline，之后每次比上次多多少星除以天数。
  没有两次快照时降级为「star 总量 / 项目年龄」，会标 approx。
- 所有网络请求都带超时和 try，单路失败不影响其他路。
- 输出 UTF-8 JSON，中文不转义，方便直接 Read 和给模型读。

用法:
    python tool_radar.py --out candidates.json
    python tool_radar.py --out candidates.json --top 8
    python tool_radar.py --out candidates.json --window 3 --min-stars 300
    python tool_radar.py --only github          # 只跑某一路，调试用
    python tool_radar.py --no-hn --no-reddit    # 关掉某几路

退出码:
    0  正常（哪怕某几路失败）
    2  参数错误
    3  所有信源都失败
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) tool-radar/1.0"
CST = timezone(timedelta(hours=8))

# 测试/占位/恶意仓库特征：名字、描述、topic 命中任一即淘汰。
# 实测发现 GitHub 新仓库搜索里「测试仓库刷到 800 星」不是个例，
# 一次扫描 21 个结果里能混进 5 个以上（hello-world / test / asdf 这类），
# 不过滤的话它们会污染候选池、白占榜单名额。
JUNK_NAME_RE = re.compile(
    r"(^|[/_\-.])(test|tests|testing|demo|demos|sample|samples|sandbox|playground|"
    r"hello[-_]?world|my[-_]?(first|test|repo|project)|practice|practise|exercise|"
    r"homework|assignment|tutorial|learn(ing)?[-_]?\w*|course|notes?|dotfiles|"
    r"blog|portfolio|resume|cv|config|template|boilerplate|starter)([/_\-.]|$)",
    re.I,
)
JUNK_DESC_RE = re.compile(
    r"(my first|hello world|just (a )?test|testing (repo|purposes?|ground)|"
    r"用来测试|测试仓库|随便写写|个人练习|学习笔记|课程作业|毕业设计|"
    r"学习记录|复现一下|a test repo|dummy repo|scratch ?pad|"
    r"nothing (here|to see)|do not (use|install)|not (a )?real|"
    r"ai slop|vibe ?cod(e|ing) (test|experiment)|joke|meme|parody)",
    re.I,
)
# 明显恶意/恶搞命名（会带来审核与合规风险，专栏不能碰）
TOXIC_RE = re.compile(
    r"(ai[-_]?sucks|fuck|shit|porn|nsfw|nazi|scam|malware|keylogger|"
    r"rat[-_]?builder|phishing|crack(ed)?[-_]|nulled|hack(ing)?[-_]?tool)",
    re.I,
)
# 非工具类：模型权重/数据集/论文复现，专栏定位是「拿来就能用」
NONTOOL_RE = re.compile(
    r"(^|[/_\-.])(awesome|papers?|datasets?|weights?|checkpoints?|cookbook|"
    r"collection|list|resources?|cheatsheet|roadmap|interview|awesome[-_]?\w+)([/_\-.]|$)",
    re.I,
)


def is_junk(item):
    """判定是否为垃圾/恶意/非工具类候选，返回淘汰原因或 None。"""
    name = item.get("name") or ""
    desc = item.get("desc") or ""
    topics = " ".join(item.get("topics") or [])

    if TOXIC_RE.search(name) or TOXIC_RE.search(desc):
        return "恶意/恶搞/违规内容，专栏不碰"
    if JUNK_NAME_RE.search(name):
        return "疑似测试/练手/教程类仓库，不是可用工具"
    if JUNK_DESC_RE.search(desc):
        return "描述含测试/练手/恶搞特征，不是可用工具"
    if NONTOOL_RE.search(name) and not item.get("homepage"):
        return "合集/清单/资料类仓库，不是单一可用工具"
    if name.count("/") != 1 or len(name.split("/")[-1]) < 3:
        return "仓库名异常"
    if re.search(r"^(test|demo|asdf|aaa|xxx|abc|123)", name.split("/")[-1], re.I):
        return "疑似占位仓库名"
    if topics and not is_ai_related(desc + " " + topics) and not is_ai_related(name):
        # 有 topic 但跟 AI 完全无关，且描述里也没有 AI 词
        return "与 AI/开发者受众无关"
    return None

# 赞助/推广位，出现在榜单里没有信息量
BLOCKLIST = {
    "sponsors/sentry", "sponsors/algolia", "sponsors/datadog",
    "sponsors/digitalocean", "sponsors/fastly", "sponsors/shopify",
}

# AI 相关关键词：命中才认为是本专栏受众能用的东西
AI_KEYS = (
    "ai", "llm", "agent", "gpt", "claude", "gemini", "qwen", "deepseek",
    "llama", "ollama", "prompt", "rag", "embedding", "vector", "diffusion",
    "inference", "transformer", "mcp", "copilot", "cursor", "token",
    "model", "neural", "machine-learning", "machine learning", "vision",
    "speech", "whisper", "fine-tune", "finetune", "lora", "quantiz",
)


# ------------------------------------------------------------------ 基础

def http_get(url, timeout=25, headers=None):
    h = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.9"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def http_json(url, timeout=25, headers=None):
    return json.loads(http_get(url, timeout=timeout, headers=headers))


def now_str():
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def is_ai_related(haystack):
    t = (haystack or "").lower()
    return any(k in t for k in AI_KEYS)


def repo_age_days(iso):
    """ISO 时间 → 距今天数，解析失败返回 None。"""
    if not iso:
        return None
    try:
        s = iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max((datetime.now(timezone.utc) - dt).days, 0)
    except Exception:
        return None


# ------------------------------------------------------------------ 信源 1：GitHub

def load_snapshot(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    out = {}
    for r in data.get("candidates", []):
        if r.get("source") == "github" and r.get("name") and r.get("stars"):
            out[r["name"]] = r["stars"]
    return out


def save_snapshot(path, repos, snapshot_path):
    if not snapshot_path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(snapshot_path)), exist_ok=True)
    payload = {
        "saved_at": now_str(),
        "candidates": [
            {"source": "github", "name": f"{r['owner']}/{r['repo']}", "stars": r["stars"]}
            for r in repos
        ],
    }
    with open(snapshot_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def scan_github(days=7, min_stars=500, per_page=30):
    """GitHub 新星：created + pushed 双过滤。

    created 限定「最近 days 天内建的仓库」→ 抓新项目
    pushed   限定「最近 days 天内有提交」→ 顺手把半途而废的死人项目筛掉
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    results, seen = [], set()

    queries = [
        # 新建 + 活跃
        f"q=created:>{since}+pushed:>{since}+stars:>{min_stars}&sort=stars&order=desc",
        # 新建 + AI 主题词（避免被非 AI 的爆款综艺项目挤掉）
        f"q=created:>{since}+pushed:>{since}+stars:>{max(min_stars // 2, 100)}+topic:ai&sort=stars&order=desc",
        f"q=created:>{since}+pushed:>{since}+stars:>{max(min_stars // 2, 100)}+topic:llm&sort=stars&order=desc",
        f"q=created:>{since}+pushed:>{since}+stars:>{max(min_stars // 2, 100)}+topic:agent&sort=stars&order=desc",
    ]

    for q in queries:
        url = f"https://api.github.com/search/repositories?{q}&per_page={per_page}"
        try:
            data = http_json(url)
        except Exception as e:
            yield {"_error": f"search failed: {q[:40]}... {e}"}
            continue
        for it in data.get("items", []):
            full = it.get("full_name", "")
            if not full or full in seen:
                continue
            seen.add(full)
            results.append({
                "source": "github",
                "name": full,
                "owner": (it.get("owner") or {}).get("login", ""),
                "repo": it.get("name", ""),
                "url": it.get("html_url", ""),
                "desc": it.get("description") or "",
                "stars": it.get("stargazers_count", 0),
                "forks": it.get("forks_count", 0),
                "lang": it.get("language") or "",
                "license": ((it.get("license") or {}).get("spdx_id") or "").strip(),
                "topics": it.get("topics") or [],
                "created_at": it.get("created_at", ""),
                "pushed_at": it.get("pushed_at", ""),
                "age_days": repo_age_days(it.get("created_at")),
                "homepage": it.get("homepage") or "",
                "archived": bool(it.get("archived")),
                "_id": it.get("id"),
            })
        time.sleep(1.2)  # 匿名搜索 API 限速 10 次/分钟

    # 去掉归档仓库
    results = [r for r in results if not r["archived"]]
    # 按 star 增速排序，降序
    results.sort(key=lambda r: r.get("star_velocity", 0), reverse=True)
    for r in results:
        yield r


def enrich_velocity(repos, snapshot, snapshot_mtime=None, min_gap_hours=12):
    """用快照差值算真实 star 增速；没有可比快照时降级为近似值。

    snapshot_mtime 是上次快照文件的修改时间。两次快照间隔不足 min_gap_hours 时
    不用差值（分母太小会把增速放大成天文数字），退回近似口径。
    """
    for r in repos:
        total = r["stars"]
        age = r["age_days"]
        prev = snapshot.get(r["name"])
        vel_ok = False

        if prev is not None and total > prev and snapshot_mtime:
            gap_days = (time.time() - snapshot_mtime) / 86400
            delta = total - prev
            if gap_days >= min_gap_hours / 24 and delta > 0:
                r["star_velocity"] = round(delta / gap_days, 1)
                r["velocity_basis"] = f"快照差值（+{delta} 星 / {gap_days:.1f} 天）"
                r["velocity_exact"] = True
                r["delta_stars"] = delta
                vel_ok = True

        if not vel_ok:
            # 降级：star 总量 / 项目年龄。标注 approximate，正文里不要当精确值用。
            if age and age > 0:
                r["star_velocity"] = round(total / age, 1)
                r["velocity_basis"] = f"star/age 近似（{total} 星 / {age} 天）"
            else:
                r["star_velocity"] = float(total)
                r["velocity_basis"] = "star 总量（无年龄数据）"
            r["velocity_exact"] = False
    return repos


# ------------------------------------------------------------------ 信源 2：Hacker News

def scan_hn(limit=30):
    try:
        d = http_json(
            "https://hn.algolia.com/api/v1/search"
            "?tags=story&numericFilters=points%3E120,created_at_i%3E{}"
            "&hitsPerPage={}".format(
                int((datetime.now(timezone.utc) - timedelta(days=3)).timestamp()), limit
            )
        )
    except Exception as e:
        yield {"_error": f"hn failed: {e}"}
        return

    for hit in d.get("hits", []):
        title = hit.get("title") or ""
        if is_ai_related(title):
            yield {
                "source": "hn",
                "name": title,
                "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
                "hn_thread": f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
                "desc": title,
                "points": hit.get("points", 0),
                "comments": hit.get("num_comments", 0),
                "created_at": hit.get("created_at", ""),
            }


# ------------------------------------------------------------------ 信源 3：Reddit

def scan_reddit(subs=("LocalLLaMA", "LLMDevs"), limit=25, retries=1):
    """Reddit 在本机网络下经常 WinError 10060 超时，属于预期内。
    失败就跳过，不影响其他信源。"""
    for sub in subs:
        d = None
        for attempt in range(retries + 1):
            try:
                d = http_json(
                    f"https://www.reddit.com/r/{sub}/top.json?t=week&limit={limit}",
                    timeout=20,
                    headers={"Accept": "application/json"},
                )
                break
            except Exception as e:
                if attempt >= retries:
                    yield {"_error": f"reddit/{sub} unreachable ({e})，已跳过这一路"}
                else:
                    time.sleep(1.5)
        if d is None:
            continue
        for ch in (d.get("data") or {}).get("children", []):
            p = ch.get("data") or {}
            title = p.get("title") or ""
            if p.get("stickied") or p.get("pinned"):
                continue
            if not is_ai_related(title):
                continue
            yield {
                "source": "reddit",
                "name": title,
                "url": "https://www.reddit.com" + (p.get("permalink") or ""),
                "desc": (p.get("selftext") or "")[:300],
                "points": p.get("score", 0),
                "comments": p.get("num_comments", 0),
                "subreddit": sub,
                "created_at": datetime.fromtimestamp(
                    p.get("created_utc", 0), timezone.utc
                ).isoformat() if p.get("created_utc") else "",
            }
        time.sleep(0.8)


# ------------------------------------------------------------------ 信源 4：GitHub Trending 页

def scan_gh_trending(since="weekly", retries=2, timeout=40):
    """HTML 解析 Trending 页，作为 API 之外的补充（能捞到老项目突然回热）。

    github.com 直连在本机经常超时（实测 The read operation timed out），
    失败属于预期内，重试两次仍失败就跳过这一路，不阻断主流程。
    """
    html = None
    for i in range(retries + 1):
        try:
            html = http_get(f"https://github.com/trending?since={since}",
                            timeout=timeout, headers={"Accept": "text/html"})
            break
        except Exception as e:
            if i >= retries:
                yield {"_error": f"github trending failed after {retries + 1} tries: {e}"}
                return
            time.sleep(2)

    blocks = re.findall(r'<article class="Box-row".*?</article>', html, re.S)
    for b in blocks[:30]:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="/([^"]+)"', b, re.S)
        if not m:
            continue
        full = m.group(1).strip()
        if full in BLOCKLIST:
            continue
        dm = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', b, re.S)
        desc = re.sub(r"<[^>]+>", " ", dm.group(1)).strip() if dm else ""
        sm = re.search(r'([\d,]+)\s*</a>\s*</span>\s*<span[^>]*>\s*([\d,]+)', b, re.S)
        stars = int(sm.group(1).replace(",", "")) if sm else 0
        today = re.search(r'([\d,]+)\s*stars?\s*today', b, re.S)
        yield {
            "source": "github-trending",
            "name": full,
            "owner": full.split("/")[0],
            "repo": full.split("/")[-1],
            "url": f"https://github.com/{full}",
            "desc": desc,
            "stars": stars,
            "stars_today": int(today.group(1).replace(",", "")) if today else 0,
            "lang": "",
            "license": "",
            "trending_window": since,
        }


# ------------------------------------------------------------------ 门槛筛选

def gate(g):
    """八条硬门槛，逐条判定。

    返回 (通过条数, [通过的门槛名], [淘汰原因])
    门槛设计原则：宁可放过、不可错杀在筛选阶段 —— 后面还有人工/模型复核。
    这里主要是把「明显不能写」的砍掉，把「能写」的排序上来。
    """
    passed, reasons = [], []

    desc = (g.get("desc") or "")
    topic_blob = (desc + " " + " ".join(g.get("topics") or []) + " " +
                  g.get("lang", "") + " " + (g.get("name") or ""))
    lang = (g.get("lang") or "")
    lic = (g.get("license") or "")
    url = (g.get("url") or "")
    stars = g.get("stars", 0) or 0
    vel = g.get("star_velocity", 0) or 0
    home = (g.get("homepage") or "")

    # 0 不是垃圾/恶意/资料合集（新增前置门槛，实测必要）
    junk = is_junk(g)
    if junk:
        return 0, [], [junk]

    # 有描述是底线：没有描述的仓库写不出文章
    if not desc.strip() or len(desc.strip()) < 12:
        return 0, [], ["仓库无描述，写不出内容"]

    # 1 上手门槛低：有安装方式 / 是工具而非论文 / 不强制 GPU
    low_barrier = True
    if re.search(r"\b(paper|arxiv|dataset only|benchmark only)\b", desc, re.I):
        low_barrier = False
    if re.search(r"\brequires? (a )?(gpu|a100|h100|cluster)\b", desc, re.I) and not home:
        low_barrier = False
    if g.get("source") in ("hn", "reddit") and not url:
        low_barrier = False
    if low_barrier:
        passed.append("上手门槛低")
    else:
        reasons.append("看起来是论文/数据集/需要大算力，不是拿来就能用的工具")

    # 2 受众面广：AI 相关 + 不是纯垂直小众
    if is_ai_related(topic_blob):
        passed.append("受众面广（AI 相关）")
    else:
        reasons.append("与 AI/开发者受众关联弱")

    # 3 真实增速：有可验证的热度证据
    hot_signal = vel >= 20 or stars >= 800 or (g.get("points") or 0) >= 200
    if hot_signal:
        passed.append("有热度证据")
    else:
        reasons.append("热度证据不足（star/增速/投票都偏低）")

    # 4 有可量化数字：描述里带数字或体量数据
    has_number = bool(re.search(r"\d", desc)) or stars > 0 or (g.get("stars_today") or 0) > 0
    if has_number:
        passed.append("有可量化数字")
    else:
        reasons.append("找不到可量化数字，标题写不出反差")

    # 5 有反差点：快/省/小/替代/免费等价值词
    contrast_words = (
        "fast", "faster", "lightweight", "tiny", "small", "cheap", "free",
        "offline", "local", "minimal", "zero", "no-dependency", "replace",
        "alternative", "100x", "10x", "realtime", "instant", "one-command",
        "no config", "zero config", "drop-in", "self-host", "privacy",
        "快", "轻量", "本地", "免费", "替代", "极简", "零依赖", "一键",
    )
    if any(w in desc.lower() for w in contrast_words):
        passed.append("有反差点")
    else:
        reasons.append("描述平淡，缺少反差卖点（快/轻/免费/替代）")

    # 6 有命令可复制：GitHub 仓库几乎都有 README
    if g.get("source", "").startswith("github"):
        passed.append("有可复制命令")
    elif re.search(r"(npm i|pip install|curl |docker run|brew install|git clone|npx )", desc, re.I):
        passed.append("有可复制命令")
    else:
        reasons.append("暂未确认有可复制的安装/使用命令")

    # 7 有真实图片素材：GitHub 仓库基本都有（README 截图/banner）
    if g.get("source", "").startswith("github"):
        passed.append("有真实图片素材")
    else:
        reasons.append("图文素材待确认（非 GitHub 来源需现场找图）")

    # 8 长期价值：不是一次性新闻/低质量搬运
    long_value = True
    if re.search(r"\b(released?|announc\w+|launch\w*)\b", desc, re.I) and vel < 15 and stars < 500:
        long_value = False
    if re.search(r"\b(drama|shutdown|acquir\w+|lawsuit|hiring|funding round)\b", desc, re.I):
        long_value = False
    if long_value:
        passed.append("长期价值")
    else:
        reasons.append("偏一次性新闻，工具属性弱")

    # 源码可商用（加分不淘汰）
    if lic and lic not in ("NOASSERTION", "NONE", ""):
        passed.append(f"许可明确（{lic}）")

    return len(passed), passed, reasons


def score_candidate(g):
    n_pass, passed, reasons = gate(g)
    g["gate_passed"] = passed
    g["gate_failed"] = reasons
    g["gate_score"] = n_pass
    g["qualified"] = n_pass >= 5

    if n_pass == 0:
        g["score"] = 0.0
        return g

    import math

    base = n_pass * 10

    # 增速加权：对数缩放，避免一个现象级项目把榜单全占。
    # 关键：上面算过 JUNK 过滤，这里不会再有「4 天刷 800 星的测试仓库」。
    vel = g.get("star_velocity", 0) or 0
    if vel > 0:
        base += min(math.log10(vel + 1) * 8, 32)

    # HN / Reddit 投票
    if g.get("points"):
        base += min(math.log10(g["points"] + 1) * 6, 24)

    # Trending 页的今日星数
    if g.get("stars_today"):
        base += min(math.log10(g["stars_today"] + 1) * 8, 28)

    # 新项目加成：越新越值得写（专栏需要新鲜感）
    age = g.get("age_days")
    if age is not None and age <= 30:
        base += 15
    elif age is not None and age <= 90:
        base += 8

    # 加速度不可信时略微降权，避免近似值虚高的项目压过真实高增速项目
    if not g.get("velocity_exact") and vel > 100:
        base -= 8

    g["score"] = round(base, 1)
    return g


# ------------------------------------------------------------------ 主流程

def main():
    ap = argparse.ArgumentParser(description="宝藏工具候选池扫描器")
    ap.add_argument("--out", "-o", default="candidates.json", help="输出 JSON 路径")
    ap.add_argument("--snapshot", default=None,
                    help="上次快照路径（默认 <out 同目录>/.tool-radar-snapshot.json）")
    ap.add_argument("--window", type=int, default=7, help="GitHub 新建窗口天数（默认 7）")
    ap.add_argument("--min-stars", type=int, default=400, help="GitHub 最低星数（默认 400）")
    ap.add_argument("--top", type=int, default=12, help="输出候选数量（默认 12）")
    ap.add_argument("--only", default=None,
                    choices=["github", "trending", "hn", "reddit"], help="只跑某一路")
    ap.add_argument("--no-hn", action="store_true")
    ap.add_argument("--no-reddit", action="store_true")
    ap.add_argument("--no-trending", action="store_true")
    args = ap.parse_args()

    if not args.snapshot:
        args.snapshot = os.path.join(
            os.path.dirname(os.path.abspath(args.out)), ".tool-radar-snapshot.json"
        )

    snapshot = load_snapshot(args.snapshot)
    snap_mtime = os.path.getmtime(args.snapshot) if os.path.exists(args.snapshot) else None

    buckets = {}
    errors = []

    def collect(name, gen):
        try:
            items = list(gen)
        except Exception as e:
            errors.append(f"{name}: {e}")
            return
        ok = []
        for it in items:
            if isinstance(it, dict) and it.get("_error"):
                errors.append(it["_error"])
            else:
                ok.append(it)
        buckets[name] = ok

    print(f"[{now_str()}] 扫描四路信源…")

    if args.only in (None, "github"):
        collect("github", scan_github(days=args.window, min_stars=args.min_stars))
        print(f"  GitHub 新星        {len(buckets.get('github', []))} 个")
    if args.only in (None, "trending") and not args.no_trending:
        collect("github-trending", scan_gh_trending("weekly"))
        print(f"  GitHub Trending    {len(buckets.get('github-trending', []))} 个")
    if args.only in (None, "hn") and not args.no_hn:
        collect("hn", scan_hn())
        print(f"  Hacker News        {len(buckets.get('hn', []))} 条")
    if args.only in (None, "reddit") and not args.no_reddit:
        collect("reddit", scan_reddit())
        print(f"  Reddit             {len(buckets.get('reddit', []))} 条")

    gh = buckets.get("github", [])
    enrich_velocity(gh, snapshot, snapshot_mtime=snap_mtime)

    # 合并 + 去重（GitHub 项目按 owner/repo 合并，保留 API 版的完整信息）
    all_items = []
    for key in ("github", "github-trending", "hn", "reddit"):
        all_items.extend(buckets.get(key, []))

    merged, by_name = [], {}
    junk_dropped = []
    for it in all_items:
        key = (it.get("name") or "").lower()
        if not key:
            continue
        # 垃圾/恶意/资料合集在合并阶段就丢掉，不占榜单名额
        why = is_junk(it)
        if why:
            junk_dropped.append({"name": it.get("name"), "reason": why})
            continue
        if key in by_name:
            prev = by_name[key]
            # 补全字段：Trending 页能补 stars_today，API 能补 license
            for f in ("stars_today", "points", "license", "lang", "star_velocity", "homepage"):
                if not prev.get(f) and it.get(f):
                    prev[f] = it[f]
            prev.setdefault("also_seen_on", []).append(it.get("source", ""))
            continue
        by_name[key] = it
        merged.append(it)

    if not merged:
        print("[FATAL] 所有信源都没有返回结果。检查网络/代理，或换 --only 单路排查。")
        for e in errors:
            print("  -", e)
        return 3

    scored = sorted((score_candidate(g) for g in merged),
                    key=lambda r: r["score"], reverse=True)
    qualified = [r for r in scored if r["qualified"]]

    out = {
        "generated_at": now_str(),
        "window_days": args.window,
        "min_stars": args.min_stars,
        "sources": {
            "github": len(buckets.get("github", [])),
            "github-trending": len(buckets.get("github-trending", [])),
            "hn": len(buckets.get("hn", [])),
            "reddit": len(buckets.get("reddit", [])),
        },
        "errors": errors,
        "total_scanned": len(merged),
        "junk_dropped_count": len(junk_dropped),
        "junk_dropped": junk_dropped[:30],
        "qualified_count": len(qualified),
        "candidates": scored[: args.top],
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    # 存快照供下次算真实增速
    save_snapshot(args.out, [r for r in gh if r.get("stars")], args.snapshot)

    print()
    print(f"扫描 {len(merged)} 个去重候选（另剔除 {len(junk_dropped)} 个垃圾/合集），"
          f"过线（≥5 条门槛）{len(qualified)} 个")
    print(f"Top {min(args.top, len(scored))}：")
    for i, r in enumerate(out["candidates"], 1):
        vel = r.get("star_velocity")
        vel_s = f"{vel:.0f}★/天" if vel else "—"
        exact = "" if r.get("velocity_exact") else "~"
        flag = "✓" if r["qualified"] else " "
        print(f"  [{flag}] {i:2d}. {r['score']:5.1f}  {vel_s:>9}{exact:1s}  "
              f"{r['gate_score']}/9  {r['name'][:58]}")
    print()
    print(f"写入 {args.out}")
    if errors:
        print(f"（{len(errors)} 条信源告警，见 JSON 的 errors 字段）")

    if not qualified:
        print()
        print("[提示] 今天没有 ≥5 条门槛的候选。按专栏规则：不硬写，"
              "改发「本周宝藏清单体」或复用素材库里的待写项。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
