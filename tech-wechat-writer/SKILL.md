---
name: tech-wechat-writer
description: 「大模型前线观察」专属公众号端到端写作与草稿推送 Skill，核心面向 AI、Qwen、DeepSeek 及大模型前线动态。内置六大主题分流剧本（重磅模型首发评测、开源神器单品深扒、论文架构与后训练精读、本地部署显存算账、前线格局深度观察、开源周榜生态盘点），融合机器之心、量子位、新智元、刘聪NLP、智东西、智猩猩、袋鼠帝 7 大标杆号爆款钩子与短段节奏技法，配备原生中文去 AI 味规范与 check_format.py 机械校验。同时支持「宝藏工具日更」（tool_radar.py + tool_vault.py）与「Qwen/本地部署日更」（vram_calc.py）。触发词：写科技公众号、自动写公众号、主题写作、tech-wechat-writer、大模型前线观察、写一篇 Qwen、写一篇 DeepSeek、模型发布解读、开源项目介绍、论文精读、宝藏工具、每日工具、本地部署、显存算账、跑得起来吗。
agent_created: true
---

# Tech WeChat Writer（大模型前线观察 · 六大主题重构版）

给定一个主题或线索，端到端完成：**主题分流 → 一手深挖与原图抓取 → 框架与事实核验 → 标杆号技法成稿 → 中文去 AI 味 → 表格转图与预览 → 机械校验 → 推送草稿箱并 API 实测核对**。

本 Skill 是 `wewrite` 的科技垂类增强层。**任务状态机复用 `wewrite`，文风、分主题骨架、配图与排版门禁一律以本文件及 `references/` 为准。**

---

## 第一步：六大主题路由（开工必判，严禁混套模具）

动笔前先将任务归入以下 **6 大主题之一**，并加载 `references/theme-playbooks.md` 对应剧本：

| 主题代号（`--type`） | 适用场景（聚焦 AI / Qwen / DeepSeek） | 对标标杆号技法 | 核心骨架与收尾特征 |
|---------------------|--------------------------------------|---------------|------------------|
| **`model-release`** | Qwen / DeepSeek / 海外旗舰新模型开源或发布 | 机器之心 + 刘聪NLP + 量子位 | 代际反差破冰 → 省流架构定位 & 榜单挑 1~2 点狠打（全表归图）→ Demo 三拍实测 → 显存账与启动命令 |
| **`open-source`** | GitHub 飙星单品、Claude Code/Codex 插件、Agent 工具（含**宝藏工具日更**） | 袋鼠帝 + 智猩猩 + 量子位 | 痛点账单破题 → 大白话是什么 → 效果截图 → 核心一层机制 → 安装教程与地址 → **直接接 4 行模块（零收尾废话）** |
| **`tech-deep`** | Qwen/DeepSeek 技术报告、OPD/SFT/Agentic RL/推理加速论文精读 | 智猩猩 + 机器之心 + 刘聪NLP | 单点技术死穴开场 + 元信息卡 → 1 个日常比喻拆机制 → 2 个消融“过程戏剧”细节 → 复现参考 |
| **`local-deploy`** | XX 显卡/Mac 能不能跑某模型、GGUF 量化、vLLM/llama.cpp 调优（含**本地部署日更**） | 刘聪NLP + 袋鼠帝 + `vram_calc.py` | 硬件口径反差开场 → 能不能跑死判定 + 显存三件套表图 → 量化选型 → 带注释命令 → 速度四要素与真坑 |
| **`industry-lens`** | API 价格战算账、开源 vs 闭源卡位、蒸馏争议、晚发纵深观察 | 智东西 + 机器之心 + 本号辨析体 | 同周期双事件对撞 → 第 3~5 段亮单一核心论点（进 h2）→ 算经济/算力总账 + 第三方交锋 → 1 个设问收束 |
| **`roundup-list`** | GitHub 本周热门 AI 清单、Qwen/DeepSeek 衍生生态盘点（3–5 个项目） | 机器之心「今日开源」 | **零导语、零跨项目点评、零收尾总结！** 标题下直进 `## 纯项目名`（星标+痛点机制+图+命令），末项写完直连 4 行模块 |

### 两个固定日更栏目的额外动作
1. **宝藏工具日更**（归属 `open-source`，开工先读 `references/daily-tool-column.md`）：
   ```bash
   "$WEWRITE_PY" "$TOOLS/tool_radar.py" --out "$(pwd)/vault/candidates-$(date +%Y%m%d).json" --top 15
   "$WEWRITE_PY" "$TOOLS/tool_vault.py" ingest --vault "$(pwd)/vault/tool-vault.json" --from "$(pwd)/vault/candidates-$(date +%Y%m%d).json"
   "$WEWRITE_PY" "$TOOLS/tool_vault.py" status --vault "$(pwd)/vault/tool-vault.json"
   # 发布后必做归档防重：
   "$WEWRITE_PY" "$TOOLS/tool_vault.py" mark --vault "$(pwd)/vault/tool-vault.json" --name "{owner/repo}" --run-id "$RUN_ID" --title "{标题}"
   ```
2. **本地部署日更**（归属 `local-deploy`，开工先读 `references/local-deploy-column.md` + `references/local-deploy-topics.md`）：
   ```bash
   "$WEWRITE_PY" "$TOOLS/vram_calc.py" -m qwen3.8-27b -q UD-Q4_K_XL --sweep -g 24 --kv fp16
   "$WEWRITE_PY" "$TOOLS/vram_calc.py" -m qwen3.8-27b -q UD-Q4_K_XL -g 24 --max-ctx
   # 发布后必记台账防重：
   echo "| $(date +%Y-%m-%d) | 选题# | 标题 | $RUN_ID | 已推送 |" >> "$(pwd)/vault/local-deploy-log.md"
   ```

> ⚠️ **实测诚实红线**：本机无 NVIDIA 独显，跑不了大显存 GPU 推理。`vram_calc.py` 精算、GGUF 头解析、CLI 工具试装、引擎 `--help` 核验可写「我算了一遍 / 实装核对」；GPU 吞吐速度必须按能力边界表标明「社区实测（附硬件与出处）」或「官方数据」，**严禁编造第一人称 GPU 实测心理戏**。

---

## Phase 0：环境与路径初始化（每次必带 PATH 修复）

本机默认 Bash 的 `PATH` 残缺（缺 `wewrite`/`head`/`dirname`），且 Python 脚本只认 `C:/...` 正斜杠 Windows 路径（不认 `/c/...` MSYS 路径），每次执行前先导出：

```bash
export PATH="/c/Users/lulu/bin:/usr/bin:/bin:/c/Windows/System32:$PATH"
WEWRITE_PY="C:/Users/lulu/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
TOOLS="C:/Users/lulu/.workbuddy/skills/tech-wechat-writer/tools"
HOME_DIR="$(wewrite home)"
OUT_DIR="$(pwd)/outputs/{主题简称}-$(date +%Y%m%d)"

wewrite diagnose --json 2>&1 | head -40
"$WEWRITE_PY" -c "import PIL; print('Pillow', PIL.__version__)"
```

---

## Phase 1：建任务、一手深挖与真实配图抓取

### 1.1 建任务并锁定 `RUN_ID`
```bash
wewrite run start --topic "{主题}" --mode publish --visual-mode none
RUN_ID="$(cat "$HOME_DIR/current_run")"
RUN_DIR="$HOME_DIR/runs/$RUN_ID"
wewrite run update --run-id "$RUN_ID" --patch '{"flags": {"skip_publish": false, "skip_image_gen": true, "use_writer_model": false}}'
```
- **防 `current_run` 漂移**：多任务并发时 `update` / `step` 一律显式带 `--run-id "$RUN_ID"`。
- **用户给的参考链接只作调研入口**：成稿里**严禁出现**「我拿到的图文」「线索原文」「这几组数分属不同出处」等溯源考据话术，也不要截线索文章的文字当配图。

### 1.2 一手材料全覆盖（介绍/技术稿深度由调研决定）
不要只看二手新闻摘要，必须把下面的一手源摸透：
1. **官方仓库与资产**：查 GitHub 仓库 `README.md`、`assets/`、`benchmark-data.json`、配套 cookbook 与启动配置（匿名 API 403 限流时改用 `mcp__github__get_file_contents` 或 `mcp__github__search_repositories`）。
2. **arXiv / 技术报告 PDF**：用 PyMuPDF `page.get_text()` 直接提取文本层里的完整 `Table N` 分值与消融实验设置，矢量插图用像素投影自动定界转高清 PNG（见 `image-guide.md`）。
3. **社区真实体感与账单（Hacker News Algolia API）**：抓一手实测、Token 账单与踩坑原话（`web_fetch` 抓 HN 网页易反爬失败，直接走 API）：
   ```bash
   curl -s "https://hn.algolia.com/api/v1/search?query=<关键词>&tags=story" | "$WEWRITE_PY" -c "
   import sys, json
   for h in json.load(sys.stdin).get('hits', [])[:6]:
       print(h['objectID'], '|', h['points'], 'pts |', h['num_comments'], 'cmts |', h['title'])
   "
   ```
   拿到 `objectID` 后请求 `https://hn.algolia.com/api/v1/items/<objectID>` 递归提取 `children` 评论。

### 1.3 下载真实官方配图（硬上限 10 张，禁 AI 生成）
详细下载通道（GitHub Contents API / `fastly.jsdelivr.net`、Qwen OSS CDN、IT之家 RSS、腾讯新闻转载页 `inews.gtimg.com`、网易原图解码、SVG 转 PNG、GIF 抽帧）见 `references/image-guide.md`：
- **格式净化**：微信接口不收 `.webp`、`.gif` 及伪装成 `.jpg` 的 WebP（报 `40137`）。所有下载图片统一用 `$WEWRITE_PY` PIL 验证并转为真 PNG/JPEG。
- **逐张 Read 核验**：大图（>2000px 宽的柱状图）必须切块放大读数；官方附图里常藏着正文没写的 P50/P95 硬数据。
- **数量封顶**：正文总图数（含表格图）控制在 **3–10 张**（超 10 张微信会静默吞掉末尾图！）；封面图裁成 `900×500` 存 `images/cover.png`，**绝不重复插进正文开头**。

### 1.4 记录来源（`{run_dir}/sources.yaml`）
记录 `title / url / source_name / date / used_for`（YAML 字段内避免裸英文双引号，写完用 `yaml.safe_load` 校验）。

---

## Phase 2：定主题剧本与事实清单

1. **选题门控**：对照 `references/topic-system.md` 第 3 节 6 条清单，补齐缺失的一手增量。
2. **建立框架（`{run_dir}/brief.yaml`）**：先读 `references/theme-playbooks.md` 对应主题章节与 `references/anti-ai-slop-zh.md` 第 2 节黄金钩子，写入：
   ```yaml
   topic: 主题名称
   theme: model-release | open-source | tech-deep | local-deploy | industry-lens | roundup-list
   benchmark_style: 机器之心+刘聪NLP | 袋鼠帝+智猩猩 | 量子位 等
   opening_hook: 痛点账单 | 越级数字反差 | 海外沸腾现场 | 单点技术死穴 | 双事件同框
   sections:
     - 小节标题（纯文字无编号无冒号） → 核心交付点与对应配图
   ```
3. **建立事实表（`{run_dir}/claims.yaml`）**：每条关键数字、对比关系、发布日期标注一手出处与 `verified: true`。查无实据的自媒体传言一律剔除，绝不用模型记忆补洞。

---

## Phase 3：撰写初稿（标杆号质感 + 零八股模具）

依次对照 `references/theme-playbooks.md`（管结构）、`references/writing-craft.md`（管标杆号技法）与 `references/style-guide.md`（管底线硬规则）撰写 `{run_dir}/article.md`：

1. **开篇直接进场（禁开头 3 行目录地图、禁“近日 XX 发布”）**：
   - `roundup-list` 标题下直接进第一个 `## 纯项目名`；其余主题前 120 字用痛点账单、参数视觉锤或社区现场直接抓人。
2. **短段呼吸感 + 单句换气段（学量子位/机器之心）**：
   - 手机屏每段 ≤ 3~4 行（建议 ≤ 110 字，警戒线 140 字）；全文穿插 **3–6 个单句短段（8–22 字）**调节节奏，打破均质方砖段。
3. **图表载全量，正文只打 1~2 个七寸（2026-11-12 铁律）**：
   - **严禁把榜单上的十几项跑分挨个抄成文字墙！** 全量对比一律放进官方榜单图或 `table_style.py` 表格图，正文每张图只挑 **1~2 个最反常识、最有冲击力的对比**用「绝对值 + 倍数」讲透。
4. **Demo 实测走「三拍节奏」**：
   - ① 一句背景（测什么痛点）→ ② Prompt / 命令独立成块 + 真实结果图 → ③ 一两句口语点评收口。
5. **留住 1~2 个“过程戏剧”细节 + 1 个日常主比喻**：
   - 优先保留“先踩坑/失败 → 定位原因 → 逆袭跑通”的真实过程细节；复杂机制配 1 个日常直觉类比讲透。
6. **正向指路不泼冷水**：
   - 零局限/劝退章节，把门槛写成「什么硬件选哪一档最爽、哪个开关必开」。
7. **收尾精准服从主题 + 固定 4 行模块**：
   - `open-source` 与 `roundup-list` 在项目地址/最后一个事实后**立刻刹车**，不写总结段；其余主题一句干脆选型判断或单一设问收束，紧贴写入居中加粗 4 行 HTML 模块（中间无空行、上方无 `---`、保持 `align="center"` 英文直引号）：

```html
<p align="center"><strong>一键三连『点赞』『转发』『小心心』，让更多人看到。</strong></p>
<p align="center"><strong>欢迎在评论区留下你的想法！</strong></p>
<p align="center"><strong>✨ 点亮星标 ✨</strong></p>
<p align="center"><strong>公众号「大模型前线观察」，每日追踪大模型前沿动态。</strong></p>
```

写完标记：
```bash
wewrite run step topic completed --run-id "$RUN_ID"
wewrite run step write completed --run-id "$RUN_ID"
```

---

## Phase 4：原生中文去 AI 味（必过关）

对照 `references/anti-ai-slop-zh.md` 逐段清洗初稿中的中文 AI 病灶（不再只跑英文 `no-ai-slop` 走过场）：

| 中文 AI 病灶 | 清洗动作 |
|-------------|---------|
| **README 翻译说明书腔** | 砍掉 `旨在`、`提供一套…解决方案`、`赋能`、`生态闭环`、`展现出卓越性能`，还原成具体动作与省钱/省时结果 |
| **机械顺序词连排** | 删光 `首先是 / 接下来是 / 第三部分是 / 第一样是 / 此外 / 与此同时 / 总而言之`，改用事理追问钩子衔接 |
| **调研考据与元叙述** | 彻底清除 `我拿到的图文 / 线索原文 / 这三组数分属三处 / 这里必须说清楚 / 本文将从三方面` |
| **榜单数据复读墙** | 图表上下若有连续报分数的长段，砍掉 80% 细碎分值，只留 1~2 个核心反差句 |
| **均质方砖段 & 破折号泛滥** | 拆开 >120 字的厚重段落，补入单句短段；全文 `——` 压在 3 处以内；加粗收到 4–8 处核心锚点 |
| **引号规范** | 中文正文引号统一用弯引号 `“ ”` 或 `「 」`，同时检查未误伤结尾 HTML 的 `align="center"` |

清洗后保存备份：`cp "$RUN_DIR/article.md" "$RUN_DIR/article-noaislop.md"`。

---

## Phase 5：事实核查、审稿与爆款标题定稿

### 5.1 交叉核验与 `content-eval`
逐个核对正文数字、单位（`GB` vs `GiB`、`with tools` vs `no tools`）与图表一致。保存 `draft.md` 与 `assessment.yaml`，运行 `wewrite content-eval` 直至 `publishable=true`（注意先确认 `current_run` 仍指向 `$RUN_ID`）。

### 5.2 按主题拟定爆款标题（`references/headline-craft.md`）
- 若用户在选题清单里已给好打磨成熟的标题 → 跑 `headline_check.py` 确认无格式 ERROR 后**直接采用原句**。
- 若自由拟题 → 按 `headline-craft.md` 第 3 节对应主题公式写出 **6–8 条候选**，满足：**无横线无冒号、整数视觉锤、强动作/高诱惑交付物、≤32 字（硬上限 34）**，用脚本批量自检：
  ```bash
  "$WEWRITE_PY" "$TOOLS/headline_check.py" --file "$RUN_DIR/article.md"
  ```
- 选定最优标题后，同步更新 `# 标题`、首屏第一段钩子与 `--digest`（≤120 UTF-8 字节），并在 **`finish` 之前**写入元数据（`finish` 后 run 会锁死）：
  ```bash
  wewrite run update --run-id "$RUN_ID" --patch '{"editorial":{"decision":"pass","pass_number":1,"publishable":true},"seo":{"title":"最终标题","alt_titles":["备选1","备选2"],"digest":"120字节内摘要","tags":["Qwen","DeepSeek","大模型"]}}'
  wewrite run step review completed --run-id "$RUN_ID"
  wewrite run finish --run-id "$RUN_ID"
  ```

---

## Phase 6：表格转图、配图合成与预览

1. **表格生成与预检**：对比表用 `$WEWRITE_PY` 调 `table_style.py` 生成 PNG（颜色前缀 `[RED]/[GREEN]/[ORANGE]` 仅放行首），**必须紧接运行预检**：
   ```bash
   "$WEWRITE_PY" "$TOOLS/check_tables.py" "$RUN_DIR/gen_tables.py"
   ```
   确保 `0` 硬断、`0` 超高折行，再用 `Read` 目视确认图片清晰无串列。
2. **配图嵌入与路径正斜杠**：将图片写入 `article-illustrated.md`（路径一律用正斜杠 `images/xxx.png` 或 `C:/...`，严禁用 `\`；每图带描述性 `alt`，**图下不加任何说明行/来源行**）。
3. **生成预览（HTML 手动导入时修复 `<pre>` 断行）**：
   ```bash
   wewrite preview "$RUN_DIR/article-illustrated.md" --theme professional-clean --no-open -o "$RUN_DIR/preview.html"
   ```
   （若需手动导入 `preview.html`，按 `publish-checklist.md` 脚本剥除 `<pre>` 内的 `<span leaf=""><br/></span>`。）

---

## Phase 7：发布前机械门禁（任一不过绝不推送）

```bash
# 1. 排版硬规则 + 中文 AI 腔机械扫描（按本文实际主题传 --type，ERROR 退出码 1）
"$WEWRITE_PY" "$TOOLS/check_format.py" "$RUN_DIR/article-illustrated.md" \
  --type model-release --cover "$RUN_DIR/images/cover.png"

# 2. 微信 HTML 兼容性与 10 图上限检查
wewrite validate "$RUN_DIR/preview.html" --json

# 3. 查看当前出口 IP（备查 40164 白名单）
"$WEWRITE_PY" -c "import urllib.request; print(urllib.request.urlopen('https://ifconfig.me/ip', timeout=10).read().decode().strip())"
```
- `check_format.py` 退出码非 0 必须全修清零；对报出的 AI 腔 / 文字墙 / 报菜名 WARN 也要主动打磨干净。

---

## Phase 8：直推草稿箱与 API 实读验证

校验全过后**直接推送草稿箱，无需停下来反复问用户“要不要推”**（加 `NO_PROXY` 防本机未启动的系统代理报 `ProxyError 10061`）：

```bash
wewrite run resume "$RUN_ID"
wewrite run permission publish allow --run-id "$RUN_ID"
wewrite run step publish in_progress --run-id "$RUN_ID"

NO_PROXY="*" no_proxy="*" wewrite publish "$RUN_DIR/article-illustrated.md" \
  --cover "$RUN_DIR/images/cover.png" \
  --theme professional-clean \
  --title "{最终标题}" \
  --author "大模型前线观察" \
  --digest "{120字节内摘要}" 2>&1 | tail -40
```

- **抓准草稿 `media_id`**：取 `Draft created! media_id:` 那一行（上面 `-> media_id:` 是封面的，别混）。
- **已建草稿后续修改铁律**：若文章已推入草稿箱，后续改标题、改文字或换表格图，**严禁重跑 `wewrite publish` 制造重复草稿**，一律走微信 `cgi-bin/draft/update` 原地更新（详见 `headline-craft.md` 与 `publish-checklist.md`）。
- **API 实读验真**：推送后跑 `publish-checklist.md` 步骤 4 的 `draft/batchget` / `draft/get` 校验脚本，确认线上草稿 `title`、`digest`、`author` 及 `mmbiz.qpic.cn` 正文图数量与本地完全一致。
- **归档收尾**：将成稿、配图、`preview.html`、`sources.yaml` 拷入 `$OUT_DIR`，并追加工作记录到当前工作区记忆日志。

---

## 参考资料按需加载索引

| 文件 | 何时读取 | 核心职责 |
|------|---------|---------|
| `references/theme-playbooks.md` | **Phase 2 & Phase 3 必读** | **六大主题专属剧本**（模型首发/开源单品/论文精读/本地部署/前线观察/周榜清单）与标杆号打法 |
| `references/anti-ai-slop-zh.md` | **Phase 3 & Phase 4 必读** | **中文去 AI 味 8 大病灶手术刀** + 7 大标杆号 5 种黄金开场钩子 + 60 秒快检表 |
| `references/style-guide.md` | Phase 3 撰写前 | 账号统一人设、排版 6 条硬规则、短段呼吸感、图文错位分工、无独显诚实边界 |
| `references/writing-craft.md` | Phase 2 & Phase 3 | 7 大标杆公众号（机器之心/量子位/新智元/刘聪NLP/智东西/智猩猩/袋鼠帝）偷师清单与正向表达心法 |
| `references/headline-craft.md` | Phase 5.2 定标题 / 改标题 | 六大主题标题公式、整数视觉锤铁律、本号爆款语料、`draft/update` 原地改标题流程 |
| `references/topic-system.md` | Phase 1 & Phase 2.1 找选题 | Qwen & DeepSeek 专属情报雷达、六大主题排期配比、选题 6 条门控清单 |
| `references/image-guide.md` | Phase 1.3 & Phase 6 | 多源原图抓取通道、大图切片读数、SVG/GIF/WebP 转换、900×500 封面、`table_style.py` 规范 |
| `references/publish-checklist.md` | Phase 7 & Phase 8 | Bash PATH 与路径防坑、`<pre>` 粘贴修复、代理绕过、API 验真脚本、原地更新草稿 |
| `references/daily-tool-column.md` | 宝藏工具日更模式 | `tool_radar.py` + `tool_vault.py` 流水线、8 条门槛、恶意库黑名单、增速口径 |
| `references/local-deploy-column.md` | 本地部署日更模式 | L0–L4 能力边界表、`vram_calc.py` 算账命令、Mac 统一内存折算、速度四要素 |
| `references/local-deploy-topics.md` | 本地部署日更选题 | Qwen 家族架构底稿、社区实测锚点与候选选题台账 |
