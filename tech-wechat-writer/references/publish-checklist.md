# 发布前检查清单

推送草稿箱是**外部动作**，错了没法撤回。这一节的所有检查都是必经步骤，不是可选项。

## 排版硬规则（5 条，逐条自查）

1. **标题无横线无冒号**：不用 `-` 和 `:` 做分隔。型号名 GLM-5.3 写成 GLM5.3
2. **章节标题纯文字居中**：`## ` + 陈述句，不带数字编号、不带冒号、不带竖线。`professional-clean` 主题会渲染成居中纯文字
3. **代码块黑底白字**：`professional-clean` 主题已处理，正文正常用 fenced code block，不要手动写颜色/背景
4. **表格用图片**：所有对比类数据用 `table_style.py` 生成 PNG，正文用 `![](路径)` 引用
5. **结尾 4 行模块居中加粗**：一键三连 → 欢迎评论 → 点亮星标 → 账号定位，
   每行 `<p align="center"><strong>…</strong></p>`，四行连续不插空行

## 发布默认设置

| 项目 | 默认 | 怎么来的 |
|------|------|---------|
| 作者 | 大模型前线观察 | `~/.wewrite/config.yaml` → `wechat.author`；命令里可显式 `--author` |
| 留言 | 开启，所有人可评 | `need_open_comment=1`、`only_fans_can_comment=0`，`create_draft` 默认写入 |
| 文末广告 | 账号级开启 | 草稿 API 无字段，后台「收入变现 → 流量主 → 广告管理」开一次即可 |
| 留言区广告 | 账号级开通一次，之后每篇自动带 | 草稿 API 无字段（2026-11-02 版 `draft/add` 字段表里没有任何广告字段）。后台「收入变现 → 流量主 → 广告管理 → 公众号留言区广告 → 立即开通」，开通后系统自动插入，不用逐篇设置；前提是文章开启留言，我们推的草稿 `need_open_comment=1` 已满足。文章编辑页「文章设置 → 程序化广告 → 保存为默认设置」对留言区广告有已知不生效的反馈（微信开放社区），别指望它 |
| 配图图注 | 不加任何图注 | 图片下方不写说明文字，解释写进正文 |

## 步骤 0：shell 环境（每次开工先做，2026-09-13 踩到）

本机默认的 bash 环境 PATH 是残缺的，`wewrite`、`head`、`dirname`、`mkdir` 全都会报 `command not found`，还会附带一行 `shell-runtime-bash-env.sh: line 3: dirname: command not found` 的噪声。**每条 Bash 命令开头都要先补 PATH**：

```bash
export PATH="/c/Users/lulu/bin:/usr/bin:/bin:/c/Windows/System32:$PATH"
WEWRITE_PY="C:/Users/lulu/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
```

两个配套坑：

1. **Python 脚本不认 MSYS 路径。** 给 `check_format.py`、`table_style.py` 传 `/c/Users/...` 会直接 `[Errno 2] No such file or directory`。这些路径必须写成 `C:/Users/...`。bash 内置命令（`cp`、`ls`）反过来，两种写法都行。
2. **`check_format.py` 读文件失败时仍会打印 `[OK] 无阻断问题`**，只在上一行打 `[FATAL] 读取失败` 并返回退出码 1。看到 `[OK]` 别放心，必须同时确认退出码是 0。

### wewrite run 状态坑（2026-09-14 踩到）

`wewrite run` 会在某个时点自动 finish（publish 模式下尤其快）。**editorial / seo / provenance 的 patch 必须在 content-eval 之后立刻写**，拖到 preview 或 publish 阶段再写会被拒：`Completed runs only accept visual, image, and publish outputs`。只剩 publish 类 patch 还能补写。

### `current_run` 会漂到别的 run（2026-09-28 踩到）

`$(wewrite home)/current_run` 不一定是你刚建的那个任务。这次开工时 `run start` 返回并确认了
`20260928-083646-1c797b`，中途再读却变成了另一个历史 run（一个 Qwen 部署稿的任务）。
后果很隐蔽：所有 `RUN_DIR="$(cat current_run)"` 的后续命令（check_format 统计数字、preview、publish）
**全部作用在错的稿子上**，而且回显看起来完全正常。

判断方法：check_format 打印的「中文字 / 张图 / 个 h2」和你刚写的稿子对不上。

```bash
# 每次要落盘或校验前，先确认指向
echo "current_run = $(cat "$(wewrite home)/current_run")"
grep -m1 '^topic:' -A2 "$(wewrite home)/runs/$(cat "$(wewrite home)/current_run")/state.yaml"
# 不对就切回来
wewrite run resume {你的_run_id}
```

**另外：`provenance` 字段 patch 不进去。** `wewrite run update --patch '{"provenance":{"verified_sources":10,"unverified_sources":0}}'` 会被 CLI
自己的记账逻辑覆盖，回读永远是 `verified_sources: 0 / unverified_sources: N`（N = sources.yaml 条目数）。
别在它上面反复试，真实来源明细写进 `sources.yaml` 就够了。

## 步骤 1：机械校验（必须先过）

```bash
python "C:/Users/lulu/.workbuddy/skills/tech-wechat-writer/tools/check_format.py" \
  "{run_dir}/article-illustrated.md" --type tutorial --cover "{run_dir}/images/cover.png"
```

`--type` 支持六大主题：`model-release`（2200-4000 字，配图 5-10 张）/ `open-source`（1200-2400 字，配图 3-8 张）/ `tech-deep`（2000-3500 字，配图 4-10 张）/ `local-deploy`（1300-2300 字，配图 3-7 张）/ `industry-lens`（1500-2800 字，配图 3-8 张）/ `roundup-list`（1500-3000 字，配图 4-10 张），同时向后兼容 `hot` / `tutorial` / `deep` / `release`。

**微信正文配图硬上限 10 张**（2026-11 实证更新）：超过 10 张图时，`wewrite validate` 会警告且微信后台会静默丢弃第 11 张及之后的末尾配图！因此任何主题（含 `model-release` / `release`）正文图片一律以 **10 张封顶**（超出直接报 ERROR）。同时确保：
- 正文图片路径一律用正斜杠 `C:/...` 或相对路径 `images/...`（严禁用反斜杠 `\`，否则 `\.` 会被吃掉导致漏传）；
- GIF 动图必须先用 PIL 抽中段/末帧转 PNG，新闻站伪 `.jpg`（实为 WebP）重存为真 PNG/JPEG，否则报 `errcode 40137`；
- 封面只走 `--cover` 上传，正文开头不重复放封面图，同一张图不在正文引用两次。

**退出码非 0 就是有 ERROR，修完再走下一步。** 常见输出：

| 报错 | 含义 | 修法 |
|------|------|------|
| 章节标题带数字编号 | 写了 `## 一、xxx` | 改成陈述句，居中由主题渲染 |
| 正文用了分隔线 | 写了 `---` | 删掉，用空行分隔 |
| 出现 markdown 表格 | 表格没转图片 | 用 table_style.py 生成 PNG |
| 结尾 4 行模块缺失项 | 结尾模块没写或写错 | 按固定格式补上，顺序不能变 |
| 结尾模块未居中加粗 | 写成了普通段落或只用 `**加粗**` | 每行改成 `<p align="center"><strong>…</strong></p>` |
| 图片文件不存在 | 路径写错或图没下载 | 核对 images/ 目录 |

这个脚本解决的是"规则写了但没执行"——2026-08-14 那篇 GLM5.3 带着 7 个编号标题和 2 处 `---` 就过审了，就是因为只靠自觉遵守。

## 步骤 2：微信兼容性校验

```bash
wewrite validate "{run_dir}/preview.html" --json
```

校验 HTML 是否会被微信编辑器/草稿箱过滤或改写。有问题会标出具体元素（常见：自定义 class、`<p align>` 内联样式、不受支持的标签）。

**例外**：结尾 4 行模块的 `<p align="center"><strong>…</strong></p>` 是刻意写法，草稿箱接口能正常渲染，
`validate` 对它的提示可以忽略（2026-08 起的历史文章都是这么推的，线上显示正常）。

### 已知坑：粘贴加固会撑坏代码块

`wewrite preview` 默认开启粘贴加固（leaf 包裹），它会往代码块内的**每个空格后面**插入 `<span leaf=""><br/></span>`。结果是 `npx skills add foo -g` 这样的一行命令在微信里被拆成 5 行，读者根本没法复制。

`wewrite validate` **不会**报这个问题，只能肉眼或靠脚本发现。文章里只要有代码块，生成预览后必须做一次修复：

```bash
WEWRITE_PY="C:/Users/lulu/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
cd "{run_dir}" && "$WEWRITE_PY" - <<'PY'
import re
p = 'preview.html'
html = open(p, encoding='utf-8').read()
pat = re.compile(r'(<pre\b.*?</pre>)', re.S)
n = 0
def fix(m):
    global n
    b = m.group(1)
    n += b.count('<span leaf=""><br/></span>')
    return b.replace('<span leaf=""><br/></span>', '')
open(p, 'w', encoding='utf-8').write(pat.sub(fix, html))
print(f'修复代码块内误插 br: {n} 处')
PY
```

只动 `<pre>` 区间，正文段落的粘贴加固保持原样。修完重跑一次 `wewrite validate`。

备选是直接加 `--no-paste-safe` 生成，但那样全文段落都丢掉加固，粘贴到微信后格式容易散，不推荐。

## 步骤 3：IP 白名单确认（踩过的坑）

微信 API 要求调用方 IP 在公众号后台白名单内，否则报 **40164 invalid ip**。

```bash
curl -s https://api.ipify.org && echo
```

拿到的 IP 需要用户确认已在「公众号后台 → 设置与开发 → 基本配置 → IP白名单」中。

**已知失败记录**：2026-08-11 用 IP `223.74.154.61` 推送失败（40164）。如果当前 IP 与上次成功推送的 IP 不同，**先让用户加白名单再推**，不要直接冲。

推送失败时的降级路径：源文件、封面图和 preview.html 都在输出目录里，让用户在公众号后台手动导入。

## 步骤 3.5：代理环境（踩过的坑）

本机装了 Clash 之类的代理但**没启动**时，`wewrite publish` 会直接失败：

```
ProxyError('Unable to connect to proxy', NewConnectionError("HTTPSConnection(host='127.0.0.1', port=7890): ..."))
```

原因是 Python 的 requests 会从 Windows 系统代理设置里读到 `127.0.0.1:7890`，而 curl 只读环境变量（shell 里没有），所以会出现「curl 能连微信 API、wewrite 连不上」的怪现象。排查时不要被 curl 的成功误导。

修法是推送命令前加 `NO_PROXY`：

```bash
NO_PROXY="*" no_proxy="*" wewrite publish ...
```

2026-09-11 推送 DeepSeek V4.1 Flash 那篇时踩到，第一次推送报 ProxyError，加 NO_PROXY 后成功。

## 步骤 4：推送

```bash
wewrite run permission publish allow
wewrite run step publish in_progress

wewrite publish "{run_dir}/article-illustrated.md" \
  --cover "{run_dir}/images/cover.png" \
  --theme professional-clean \
  --title "{标题}" \
  --author "大模型前线观察" \
  --digest "{120 字节内摘要}" 2>&1 | tail -40
```

回显最后三行会打印 `author` / `留言` / `文末广告` 状态：留言应为「已开启（所有人可评）」，
作者应为「大模型前线观察」，文末广告那行是提示语（账号级设置，API 管不了）。
文末广告和留言区广告都只能在后台「收入变现 → 流量主 → 广告管理」各开一次，开了以后新文章自动带，
CLI 没有对应参数也别自己编字段。留言区广告还依赖 `need_open_comment=1`，别加 `--no-comment`。
不想开留言才加 `--no-comment`；只让关注者评论加 `--fans-only-comment`。

### 重要更正：`--title` 和 `--digest` 其实是生效的（2026-09-13 实测）

`wewrite publish` 回显的这两行是**假的**，它打印的是从 Markdown 自动解析出来的值，不是你传进去的参数：

```
Title: Claude Code          ← 自动解析的 result.title，不是 --title
Digest: 微软取消了 5000 名…  ← 自动解析的 result.digest，不是 --digest
```

看源码 `wewrite/toolkit/cli.py`：第 81-82 行在创建草稿**之前** `print(result.title)` / `print(result.digest)`，而第 120-121 行才是真正的赋值 `title = args.title or result.title`、`digest = args.digest or result.digest`。所以参数优先级没问题，只是回显误导。

之前记录的「`--digest` 经常不生效，一律后台手改」是**误判**——那是被回显骗了，草稿里其实是对的。

**推送后必须实际验证草稿**（不要相信回显）：

```bash
"$WEWRITE_PY" - <<'PY'
import sys, json, urllib.request
sys.path.insert(0, r'C:\Users\lulu\.wewrite\repo\src')
from wewrite.toolkit.config import load_config
from wewrite.toolkit.wechat_api import get_access_token
cfg = load_config(); w = cfg.get('wechat') or cfg.get('wechat_credentials') or {}
token = get_access_token(w['appid'], w['secret'])
url = f'https://api.weixin.qq.com/cgi-bin/draft/batchget?access_token={token}'
req = urllib.request.Request(url, data=json.dumps({"offset":0,"count":1,"no_content":0}).encode(),
                             headers={'Content-Type':'application/json'})
for it in json.loads(urllib.request.urlopen(req, timeout=30).read()).get('item', [])[:1]:
    for a in it.get('content', {}).get('news_item', []):
        print('TITLE :', a.get('title')); print('DIGEST:', a.get('digest'))
        print('AUTHOR:', a.get('author')); print('URL   :', a.get('url'))
PY
```

`draft/batchget` 返回**最新一篇**（offset=0）。核对标题、摘要、作者三项，不一致再让用户去后台改。

注意标题长度：CLI 里 32 字的截断检查（`cli.py` 第 177-179 行）只存在于 `image-post` 分支，`publish` 不截断，超长直接交给微信。2026-09-13 那篇标题 33 个字（`AI编程token账单失控，这3个开源Skill一周涨了2.7万星`）原样入库成功。所以别指望 CLI 帮你把关，标题长度自己盯。

## 步骤 5：收尾

```bash
wewrite run update --patch '{"publish":{"preview_html":"...","cover_image":"images/cover.png","published":true,"media_id":"记录的media_id"}}'
wewrite run step publish completed
```

## 输出目录

不要硬编码路径。用当前工作区：

```bash
OUT_DIR="$(pwd)/outputs/{主题简称拼音}-{YYYYMMDD}"
mkdir -p "$OUT_DIR/images"
cp "{run_dir}/article.md" "$OUT_DIR/"
cp "{run_dir}/article-illustrated.md" "$OUT_DIR/"
cp "{run_dir}/preview.html" "$OUT_DIR/"
cp "{run_dir}/sources.yaml" "$OUT_DIR/"
cp "{run_dir}/images/"* "$OUT_DIR/images/"
```

归档后写工作记录到 `{workspace}/.workbuddy/memory/YYYY-MM-DD.md`（同样用 `$(pwd)` 定位，不要写死 C 盘路径）。

## 交付报告

向用户报告：标题和字数 / 来源数量与验证情况 / 配图列表（每张的来源和插入位置）/ 封面来源裁剪 / 草稿 media_id / 文件位置 / 审稿修正的问题。

**必须提醒**：草稿在公众号后台「草稿箱」，需手动确认发布。标题与摘要用 `draft/get` 核对即可，参数一直生效，**不要让用户去后台手改摘要**（见上文更正章节）。
