---
name: tech-wechat-writer
description: 给定主题和关键词，自动搜索素材、收集官方信息与图片、撰写 1000-2000 字公众号文章并推送到草稿箱。文章风格对标「大模型前线观察」公众号爆款规律（数字+反差+问号标题、第一段甩数据、敢泼冷水、金句结尾），注重数据准确性和事实核查。适用于科技话题速报、产品发布解读、开源项目介绍、大模型/技术趋势分析等场景。触发词：写科技公众号、自动写公众号、主题写作、tech-wechat-writer。
agent_created: true
---

# Tech WeChat Writer — 主题驱动的科技公众号自动写作

## 概述

给定一个主题（和可选关键词），自动完成：搜索素材 → 收集官方信息与图片 → 撰写 1000-2000 字公众号文章 → 事实核查 → 推送到草稿箱。文章风格对标「大模型前线观察」公众号爆款规律，强调数据引用、事实准确、有判断且敢泼冷水、第一人称体验感、金句可传播。

## 何时使用

- 用户给出一个科技主题，要求写一篇公众号文章
- 用户说"写一篇关于 X 的公众号""自动写公众号""帮我写科技文章并推送"
- 用户明确要求端到端：从搜索到成稿到推送草稿箱

## 输入

用户需提供：
1. **主题**（必需）：如"Qwen3.8 发布""GitHub Trending 项目盘点"
2. **关键词**（可选）：辅助搜索的补充关键词，如"2.4T 开源 对标 Fable 5"
3. **参考链接**（可选）：用户提供的原始素材链接

如果用户只给了主题没有关键词，从主题中提取关键词并补充中英文搜索词。

## 完整工作流

### Phase 1：素材搜集

#### 1.1 启动 wewrite 任务

```bash
wewrite diagnose --json 2>&1 | head -60
wewrite run start --topic "{主题}" --mode draft --visual-mode none
wewrite run update --patch '{"flags": {"skip_publish": false, "skip_image_gen": true, "use_writer_model": false, "needs_onboard": true, "diagnosed_at": "YYYY-MM-DD"}}'
```

#### 1.2 多维搜索

执行 **3-5 次 WebSearch**，覆盖以下维度：

| 搜索维度 | 示例查询 |
|---------|---------|
| 核心新闻 | "{主题} 发布 官宣 {年份}" |
| 技术细节 | "{主题} 参数 架构 benchmark 性能" |
| 横向对比 | "{主题} vs {竞品} 对比 评测" |
| 官方来源 | "{主题} 官方 GitHub blog announcement" |
| 行业反应 | "{主题} 评价 反响 影响" |

搜索时注意：
- 优先使用 `topic: "news"` 获取最新信息
- 中英文关键词交替使用，覆盖国内外来源
- 用 `query_keyword_groups` 做多维对比搜索

#### 1.3 深度抓取

对以下类型页面执行 WebFetch，提取详细信息和图片 URL：

- **官方页面**：GitHub repo、官方博客、产品页面、文档
- **权威媒体报道**：智东西、机器之心、36氪、新华财经、IT之家等
- **外媒报道**：TechCrunch、The Information、Bloomberg 等

每次 WebFetch 的 prompt 模板（必须包含图片提取）：

```
提取这个页面的以下信息：
1. 项目/产品名、一句话描述
2. 核心功能、技术特点、参数规格
3. benchmark 数据、定价信息、对比数据
4. 发布时间、开源协议、体验地址

【图片提取——这是最高优先级任务】
5. 列出页面中所有图片的完整 URL，按类型分类：
   - demo/效果展示图（实际运行截图、输入输出对比）
   - 评测/benchmark 对比图（性能数据图表）
   - 架构/流程图（技术架构图、数据流图、训练流程图）
   - 官方介绍图/banner（产品宣传图、官网 hero 图）
   - 其他相关图片
每张图片标注：文件类型（png/jpg/webp）、用途、在页面中的位置。
如果页面是 GitHub README，特别注意根目录下的 assets/、images/、docs/ 目录中的图片。
如果页面是 arXiv 论文页（HTML），用 `grep -oP 'src="[^"]*\.(png|jpg)'` 提取所有图片 URL。
把图片 URL 完整列出，不要省略。
```

#### 1.4 下载项目真实图片

**核心原则：下载官方/项目的真实图片，禁止用 PIL 自生成信息图。封面也从这些真实图片中选。**

图片来源不止 GitHub，要覆盖所有渠道。按来源分四种情况：

---

**来源 1：GitHub 仓库 → 用 `git/trees` API 列文件**

GitHub 首页 HTML 渲染慢、图片 URL 藏在 JS 里，直接用 API：

```bash
# 递归列出仓库所有图片文件
curl -sL "https://api.github.com/repos/{owner}/{repo}/git/trees/main?recursive=1" \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
for f in data.get('tree', []):
    path = f['path']
    if any(path.lower().endswith(ext) for ext in ['.png','.jpg','.jpeg','.webp','.gif']):
        print(f['path'])
" | head -30
```

选出需要的后，用 raw.githubusercontent.com 下载：

```bash
BASE="https://raw.githubusercontent.com/{owner}/{repo}/main"
curl -sL "$BASE/{path}" -o "$IMG_DIR/{描述性文件名}.{ext}"
```

**来源 2：官方博客/新闻页（如 OpenAI、Anthropic、Qwen 官方博客）→ 用 WebFetch 或 curl 抓取**

方法 A：用 WebFetch 获取页面，prompt 要求列出所有图片 URL：
```
提取页面中所有 img 标签的 src URL，按类型分类：
- banner/hero 图
- benchmark 对比图
- 架构图
- demo 效果图
完整列出每个图片的完整 URL。
```

方法 B：如果 WebFetch 返回的 URL 不完整，用 curl 补抓：
```bash
curl -sL "{官方博客URL}" | grep -oP 'https?://[^"<>]+\.(png|jpg|jpeg|webp)' | head -20
# 或针对 CDN 域名
curl -sL "{官方博客URL}" | grep -oP '(src|content)="[^"]*"' | grep -i 'oss\|cdn\|static' | head -20
```

**来源 3：用户分享的公众号文章 → 提取文章中的配图**

用户发来微信公众号链接时（如 `https://mp.weixin.qq.com/s/...`），**先把文章里的图片保存下来**：

```bash
# 方法 A：从文章 HTML 提取 img URL（微信公众号图片通常以 mmbiz.qpic.cn 域名）
curl -sL "{公众号文章URL}" | grep -oP 'https?://[^"<>]+mmbiz\.qpic\.cn[^"<>]+' | head -10

# 方法 B：从页面提取 data-src 属性
curl -sL "{公众号文章URL}" | grep -oP 'data-src="[^"]+"' | head -10

# 方法 C：从页面 img 标签提取所有图片
curl -sL "{公众号文章URL}" | grep -oP '<img[^>]+src="[^"]+"' | grep -oP 'src="[^"]+"' | head -10
```

这些图片通常有：
- benchmark 对比图（如 Arena 排名截图）
- 官方公告截图（如 changelog 通知截图）
- 产品 UI 截图
- 新闻报道的配图

下载后需要裁剪去水印，**用 Read 验证内容再决定是否使用**。

**来源 4：WebSearch 搜索到的新闻文章 → 提取文章配图**

```bash
# 对搜索结果的 URL（如 tech.sina.cn、163.com、new.qq.com）提取图片
curl -sL "{新闻URL}" | grep -oP 'https?://[^"<>]+\.(png|jpg|jpeg|webp)' | grep -v 'avatar\|icon\|logo' | head -15
```

---

**统一的图片优先级筛选（跨所有来源）：**

| 优先级 | 图片类型 | 典型特征 | 用途 |
|--------|---------|---------|------|
| 1 | 品牌/hero 图 | 官方 logo、产品 banner、og-cover | 封面首选 |
| 2 | demo/效果展示图 | 实际运行截图、输入输出对比 | 正文核心竞争力证明 |
| 3 | 官方公告/benchmark 图 | changelog 截图、性能对比表 | 正文数据支撑 |
| 4 | 案例/场景图 | 落地场景配图、行业案例 | 正文案例章节 |
| 5 | 架构/流程图 | 技术架构图、训练流程图 | 正文技术原理章节 |

**策略**：每个优先级挑 1 张最合适的，**每篇文章配 3-6 张图**。

---

**通用处理步骤：**

```bash
IMG_DIR="{run_dir}/images"
mkdir -p "$IMG_DIR"

# 下载后 webp 批量转 png（微信不收 webp）
cd "$IMG_DIR"
python3 -c "
from PIL import Image
import glob
for f in glob.glob('*.webp'):
    im = Image.open(f).convert('RGB')
    im.save(f.replace('.webp', '.png'), 'PNG')
"
rm -f *.webp
```

**每张图片用 Read 工具验证**——能显示、尺寸合理、内容跟预期一致。发现不对立刻删掉重找。

**记录图片映射：**

| 图片文件 | 插入位置 | 用途 | 来源 |
|---------|---------|------|------|
| `qwen38-arena.jpg` | 导语后 | Arena 排名截图 | 用户发的公众号文章 |
| `project-demo.png` | "实测对比"章节后 | 效果对比 | GitHub 仓库 |
| `table-pricing.png` | "价格"章节后 | 定价表 | table_style.py 生成 |

**❌ 禁止行为：**
- ❌ 用 PIL 自生成信息图/卡片代替下载官方图片
- ❌ 下载了图片但不 Read 验证就直接用
- ❌ GitHub 项目只靠扒 HTML 找图（用 git/trees API）
- ❌ 用户发了公众号文章但不提取里面的图片
- ❌ 图表/表格用 markdown 渲染而不转为图片

#### 1.4b 图片映射清单

下载完成后，建立一个简单映射记录每张图片和文章章节的对应关系：

```
| 图片 | 类型 | 用于章节 | 来源 |
|------|------|---------|------|
| demo-screenshot.png | 效果展示 | 03 实测效果 | GitHub README |
| benchmark-chart.png | 评测对比 | 02 性能数据 | arXiv 论文 |
| architecture.png | 架构图 | 01 技术原理 | 官方博客 |
| official-banner.png | 封面候选 | 封面 | 官网 |
```

#### 1.5 记录来源

所有网页素材记录到 `sources.yaml`：

```yaml
sources:
  - title: 文章标题
    url: 完整URL
    source_name: 来源名称
    date: YYYY-MM-DD
    used_for: 该来源用于文章的哪些内容
```

### Phase 2：撰写文章

#### 2.1 选题检查（写文前必须过）

读取 `references/style-guide.md`，对照「每日选题 7 条检查清单」评估选题。**满足 3 条以上才继续写。** 不满足则换选题。

#### 2.2 建立写作框架

读取 `references/style-guide.md`，按「大模型前线观察」爆款风格撰写。先保存 `brief.yaml`：

```yaml
topic: 主题
angle: 切入角度
framework:
  1. 导语（hook + 核心事实）
  2-N. 正文段落（每段一个子主题）
  N. 结尾（前瞻判断或行业意义）
section_count: 4-6
estimated_length: 1000-2000字
style: 大模型前线观察爆款风格
requirements:
  - 每个数字必须标注来源
  - 不对未经验证的细节做断言
  - 配图位置标注
```

#### 2.2 建立 claims 清单

将所有事实性声明记录到 `claims.yaml`，每条标注来源和验证状态：

```yaml
- claim: 具体声明
  source: 来源
  verified: true/false
```

**关键规则**：
- 没有来源支持的数字、日期、引述一律不写入文章
- 自媒体提到的细节如果权威来源未确认，标记 `verified: false` 并在文章中不采用
- 跨来源冲突时，优先采用官方来源和权威媒体

#### 2.4 撰写正文并嵌入配图和互动触点

按 `references/style-guide.md` 中的风格指南撰写 `article.md`。

**字数控制**：热点速报 800-1200 字 / 实测教程 1500-2500 字。

**互动触点嵌入**：必须在文章三个位置插入互动引导（模板参考 style-guide.md）：

| 位置 | 类型 | 作用 |
|------|------|------|
| 文章 1/3 处 | 点赞引导 | 提升互动率 |
| 文章 2/3 处 | 评论引导（三选一） | 提升留言率 |
| 文末 | 在看引导 | 提升推荐量 |

**文末关注引导模块**：每篇文章末尾必须添加关注引导模块（标准版或爆款版），**不可省略**。这是将爆款流量转化为粉丝的关键。

**搜索优化**：标题前半段含核心关键词，文末加 3-5 个话题标签。

**配图嵌入规则**：根据 1.4b 的图片映射清单，**按内容相关性**将真实图片插入到对应的文章章节中：

| 图片类型 | 插入位置 | 示例 |
|---------|---------|------|
| 架构/流程图 | 在解释技术原理的章节开头或中间 | "K3 基于 KDA 注意力机制构建——" [插架构图] |
| 评测/benchmark 图 | 在对比性能数据的段落之后 | "在 OmniDocBench 上拿了 96.58 分" [插评测对比图] |
| demo/效果展示图 | 在展示实测效果的章节 | "下面是输入一张扫描文档，输出的 Markdown" [插 demo 图] |
| 官方 banner/介绍图 | 导语之后、第一个章节之前 | 开头对项目/产品做总体介绍后 |

在 Markdown 中嵌入图片：

```markdown
![图片描述](images/文件名.png)
*图片说明文字（来源：来源标注）*
```

每张图必须有：描述性 alt 文字 + 来源标注的图注。

**禁止行为**：
- 禁止用 PIL/Pillow 自生成信息图、卡片图、时间线图
- 禁止在图片上叠加文字生成新图
- 所有插图必须来自下载的官方/项目原始图片

**例外：表格可以用图片承载。** 微信公众号编辑器对 markdown 表格渲染极差（列宽被截、字符竖排），所有结构化对比类数据必须用图片表格。详见 2.3b。

#### 2.3b 生成表格图片

如果文章需要结构化对比（benchmark、价格、参数等），用 `~/.workbuddy/skills/tech-wechat-writer/tools/table_style.py` 生成图片：

```python
import sys
sys.path.insert(0, '~/.workbuddy/skills/tech-wechat-writer/tools')
from table_style import make_comparison_table

make_comparison_table(
    headers=['模型', '调整前价格', '调整后价格', '变化说明'],
    rows=[
        ['GPT-5.6 Luna', '输入 $1.00\n输出 $6.00', '[GREEN]输入 $0.20\n[GREEN]输出 $1.20', '[RED]🔻 输入降价 80%\n[RED]🔻 输出降价 80%'],
        # ... 更多行
    ],
    output_path='images/table-pricing.png',
    col_widths=[1.3, 1.2, 1.2, 1.3],
)
```

**颜色前缀**：`[RED]`红 / `[GREEN]`绿 / `[ORANGE]`橙
**emoji 自动检测**：emoji 字符用 seguiemj 字体，中文用 msyh 字体，两者混排不丢字
**样式特征**：表头分色（灰/蓝/绿/黄）、降价绿色、新增 emoji ⚡、降价 emoji 🔻、圆角白底卡片

生成后在 article.md 中用标准图片语法引用：
```markdown
![表格说明](images/table-pricing.png)
*表格说明文字。（来源：xxx）*
```

#### 2.4 标记步骤完成

```bash
wewrite run step topic completed
wewrite run step write completed
```

### Phase 2.5：No AI Slop 检测与去味

写完后、审稿前，必须跑一遍 no-ai-slop 检测。这个阶段分两步：先 detect 找模式，再 edit 修。

#### 2.5a 读取正文并检测

用 no-ai-slop 的 detect 模式扫描 `article.md`，输出命中的模式清单。检查以下 15 类 pattern：

| 类别 | 检查项 |
|------|--------|
| 结构 | Robotic rhythm（重复句式/段落骨架）、Throat-clearing openers、Rhetorical setups |
| 结尾 | Fake-profound kicker（假深度金句）、Summary-recap endings（结尾复读前文） |
| 句式 | Binary contrasts、Colon reveals（冒号抖包袱）、Dramatic fragmentation、Negative listing |
| 用词 | Em dash 滥用（——超 3 处）、Synonym cycling、Weasel attribution（无源引用）、Importance puffery（夸大重要性）、Weak verbs |
| 格式 | Formatting slop（emoji 标题、过量的加粗/列表）、Bold sprinkling |

#### 2.5b 按结果修复

针对命中的模式逐条修：

- **Robotic rhythm**：打散重复句式，不同章节用不同开头方式（叙述句/设问/直接甩数据）
- **Fake-profound kicker**：删除隐喻式金句，用最具体的事实句收束
- **Summary-recap ending**：删除结尾复述，停在最后一个实质判断上
- **Em dash 滥用**：全文字数不超的短文控制在 3 处以内，其余换句号或逗号
- **Throat-clearing**：直接删掉"说白了""这么说吧""说人话就是"，后面的句子就能开头
- **Rhetorical setups**："你可能会问""有人会说"→ 删掉引导，直接讲观点
- **Bold sprinkling**：加粗只用于关键数字和结论判断，不做段落内高频加粗

修复后直接覆盖 `article.md`，同步到 `draft.md` 和 `article-illustrated.md`。

#### 2.5c 归档

```bash
cp "{run_dir}/article.md" "{run_dir}/article-noaislop.md"
```

保留去味前版本方便对比。做完后进入 Phase 3。

---

### Phase 3：事实核查与审稿

#### 3.1 交叉验证

逐项核对文章中的：
- 数字（参数、分数、价格、排名）→ 对照 claims.yaml 和原始来源
- 日期 → 确认与报道一致
- 引述 → 确认是原话，非转述
- 对比关系 → 确认"A 超过 B"等判断有数据支撑

发现冲突时的处理：
1. 优先补查更多来源确认
2. 查不到就删除该声明或缩小范围
3. 跨来源冲突时采用更权威的来源，并在 claims.yaml 中记录冲突
4. 绝不用模型记忆补洞

#### 3.2 编辑审稿

```bash
cp "{run_dir}/article.md" "{run_dir}/draft.md"
wewrite run step review in_progress
```

撰写 `assessment.yaml`：

```yaml
decision: pass  # 或 revise
pass_number: 1
dimensions:
  accuracy: 1-5
  viewpoint: 1-5
  usefulness: 1-5
  voice: 1-5
  readability: 1-5
blockers: []
major_issues: []
notes: "审稿说明"
```

生成审稿报告：

```bash
wewrite content-eval --draft "{run_dir}/draft.md" --final "{run_dir}/article.md" \
  --assessment "{run_dir}/assessment.yaml" --output "{run_dir}/review-report.json" --json
```

**只有 `publishable=true` 才能进入下一步。** 如果不通过，直接修改文章后重新审稿，最多两轮。

#### 3.3 封存正文

```bash
wewrite run update --patch '{"editorial":{"decision":"pass","pass_number":1,"publishable":true},"seo":{"title":"标题","alt_titles":["备选1","备选2"],"digest":"40字内摘要","tags":["标签"],"quality_score":0},"provenance":{"verified_sources":N,"unverified_sources":0}}'
wewrite run step review completed
wewrite run finish
```

### Phase 4：配图与预览

#### 4.1 生成带图副本

```bash
cp "{run_dir}/article.md" "{run_dir}/article-illustrated.md"
```

在 `article-illustrated.md` 中，根据图片映射清单（1.4b），将图片引用插入到对应的章节位置。**只插入下载的真实图片，不生成任何新图片。**

#### 4.2 准备封面图

从已下载的图片中选一张作为封面。**封面优先级：**

| 优先级 | 图片来源 | 说明 |
|--------|---------|------|
| 1 | 官方 banner/hero 图 | 最代表项目形象，视觉效果好 |
| 2 | 架构图 | 有信息量的同时也有设计感 |
| 3 | demo 效果展示图 | 直观展示项目价值 |

选定封面原图后，用 Pillow **仅做裁剪和缩放**到 900×500（微信封面标准比例），**不在图片上叠加任何文字或元素**：

```python
from PIL import Image
im = Image.open(cover_path).convert('RGB')
w, h = im.size
target_ratio = 900 / 500
current_ratio = w / h
if current_ratio > target_ratio:
    # 原图太宽，居中裁剪
    new_w = int(h * target_ratio)
    left = (w - new_w) // 2
    im = im.crop((left, 0, left + new_w, h))
else:
    # 原图太高，居中裁剪
    new_h = int(w / target_ratio)
    top = (h - new_h) // 2
    im = im.crop((0, top, w, top + new_h))
im = im.resize((900, 500), Image.LANCZOS)
im.save(cover_png_path, 'PNG')
```

**封面操作禁令**：
- 禁止用 draw.text() 在封面上加文字
- 禁止用 PIL 生成新背景、新卡片、新图形
- 封面必须是原始图片的裁剪/缩放版，不含任何后期叠加

#### 4.3 生成预览

```bash
wewrite preview "{run_dir}/article-illustrated.md" --theme professional-clean --no-open -o "{run_dir}/preview.html"
```

验证预览中的图片数量是否正确，图片是否显示正常。

#### 4.4 复制到输出目录

```bash
OUT_DIR="C:/Users/lulu/WorkBuddy/Claw/{主题简称}-{日期}"
mkdir -p "$OUT_DIR/images"
cp "{run_dir}/article.md" "$OUT_DIR/"
cp "{run_dir}/article-illustrated.md" "$OUT_DIR/"
cp "{run_dir}/preview.html" "$OUT_DIR/"
cp "{run_dir}/sources.yaml" "$OUT_DIR/"
cp "{run_dir}/images/"* "$OUT_DIR/images/"
```

### Phase 5：推送到草稿箱

#### 5.1 授权

```bash
wewrite run permission publish allow
wewrite run step publish in_progress
```

封面已在 Phase 4.2 准备好（从下载的原始图片裁剪为 900×500）。

#### 5.2 推送

```bash
wewrite publish "{run_dir}/article-illustrated.md" \
  --cover "{run_dir}/images/cover.png" \
  --theme professional-clean \
  --title "{标题}" \
  --digest "{40字内摘要}" 2>&1 | tail -40
```

#### 5.3 收尾

```bash
# 更新任务状态
wewrite run update --patch '{"publish":{"preview_html":"...","cover_image":"images/cover.png","published":true,"media_id":"记录的media_id"}}'
wewrite run step publish completed

# 复制封面到输出目录
cp "{run_dir}/images/cover.png" "$OUT_DIR/images/"
```

#### 5.4 记录记忆

```bash
# 更新当日工作记录
MEM_FILE="C:/Users/lulu/WorkBuddy/Claw/.workbuddy/memory/YYYY-MM-DD.md"
echo "- 写公众号文章：{主题}。{来源数}个来源交叉验证，配图{N}张，已推送草稿箱。输出目录：{OUT_DIR}。wewrite run_id: {run_id}。" >> "$MEM_FILE"
```

## 输出交付

完成后向用户报告：
1. **标题**和**字数**
2. **来源数量**和验证情况
3. **配图列表**：每张图的来源（官方地址/论文/截图）和插入位置
4. **封面**：从哪张原始图片裁剪而来
5. **草稿 media_id**
6. **文件位置**（输出目录路径）
7. **审稿中发现并修正的问题**（如有）
8. 提醒用户：草稿在公众号后台「草稿箱」，需手动确认发布

## 排版格式硬规则（每篇必须遵守）

撰写和发布阶段逐条自查，这 5 条是硬性排版要求：

1. **标题无横线无冒号**：标题里不能用横线（-）和冒号（:）做分隔。型号名如 GLM-5.3 写成 GLM5.3。
2. **章节标题纯文字居中**：h2 用陈述句，不带数字编号（一二三）、不带冒号、不带横线/竖条装饰。`professional-clean` 主题会把 `## ` 标题渲染成居中纯文字。
3. **代码块黑底白字**：代码块背景 `#000000`、文字 `#ffffff`；行内代码保持浅底即可。由 `professional-clean` 主题处理，正文正常用 fenced code block，不要手动写颜色/背景样式。
4. **表格用图片**：公众号 markdown 表格渲染差，所有表格用图片（PNG）呈现，正文用 `![](图片路径)` 引用（见 2.3b）。
5. **文末引导语**：每篇结尾加 1-2 句自然的关注/在看/转发引导，如「觉得有启发？点个「在看」，转发给朋友。关注本号，持续追踪大模型前沿动态。」——不要整块海报式模块。

## 关键约束

1. **事实优先**：没有来源的数字不写，不确定的细节不猜。
2. **选题筛选**：写文前对照 7 条选题清单，满足 3 条以上才写。
3. **字数控制**：热点 800-1200 字 / 实测 1500-2500 字。
4. **真实图片 4 种来源**：GitHub 仓库（git/trees API）、官方博客（WebFetch+curl）、用户发的公众号文章（提取 mmbiz 图片）、搜索结果新闻（curl grep）。下载后 Read 验证、webp 转 png。封面从真实图裁剪不叠文字。禁止 PIL 自生成。3-6 张/篇。
5. **互动触点**：每篇 3 个互动触点（1/3 处点赞、2/3 处评论、文末在看）+ 文末关注模块。
6. **风格一致**：严格遵循 `references/style-guide.md`。
7. **端到端自动**：从搜索到推送草稿箱一气呵成。
8. **独立任务目录**：每篇文章用独立 wewrite run。
9. **排版硬规则**：标题无横线冒号、h2 居中纯文字、代码黑底白字、表格用图片、文末引导语——见「排版格式硬规则」章节。

## 资源

### references/
- `style-guide.md` — 「大模型前线观察」公众号爆款风格写作指南，提炼自11篇高阅读量文章的共性规律+12篇低阅读量文章的反面教材+一手稀缺素材vs分析文章的选题策略，包含选题方向与避坑、标题公式、开头套路、结构规范、泼冷水要求、金句结尾、一手素材策略、高阅读量自检清单、低阅读量避坑清单等。撰写正文前必读。
