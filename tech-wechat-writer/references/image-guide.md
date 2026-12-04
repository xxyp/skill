# 配图规范

**核心原则：只使用真实项目图片，禁止自生成。** 所有配图必须来自官方/项目的原始来源。

## 环境准备（第一步就做）

图片处理依赖 Pillow。**直接用 wewrite 自己的 Python 解释器**，它必定有 Pillow（已确认 12.3.0）：

```bash
WEWRITE_PY="C:/Users/lulu/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
"$WEWRITE_PY" -c "import PIL; print(PIL.__version__)"
```

托管裸 Python（`~/.workbuddy/binaries/python/versions/3.13.12/python.exe`）**没有装 Pillow**，用它跑
`table_style.py` 会直接 `ModuleNotFoundError: No module named 'PIL'`。要用就先装：

```bash
"C:/Users/lulu/.workbuddy/binaries/python/versions/3.13.12/python.exe" -m pip install Pillow
```

`table_style.py` 和 `check_format.py` 里的 PIL 导入都是延迟的（`check_format.py` 缺 Pillow 时只跳过封面尺寸校验），
但 `table_style.py` 必须要有 Pillow 才能出图。

## 图片类型与优先级

| 优先级 | 类型 | 典型特征 | 用途 |
|--------|------|---------|------|
| 1 | 品牌/hero 图 | 官方 logo、产品 banner、og-cover | 封面首选 |
| 2 | demo/效果展示图 | 实际运行截图、输入输出对比 | 正文核心竞争力证明 |
| 3 | 官方公告/benchmark 图 | changelog 截图、性能对比表 | 正文数据支撑 |
| 4 | 案例/场景图 | 落地场景配图、行业案例 | 正文案例章节 |
| 5 | 架构/流程图 | 技术架构图、训练流程图 | 正文技术原理章节 |

**每个优先级挑最合适的，常规文章每篇 3-8 张图，重磅模型首发最多不超过 10 张（微信草稿接口正文硬上限 10 张，超出部分会被微信静默丢弃；封面单独走 `--cover`，绝不重复放进正文开头）。**

## 四种来源的下载方法

### 来源 1：GitHub 仓库（用 git/trees API）

GitHub 首页 HTML 渲染慢、图片 URL 藏在 JS 里，直接用 API：

```bash
curl -sL "https://api.github.com/repos/{owner}/{repo}/git/trees/main?recursive=1" \
  | "$WEWRITE_PY" -c "
import json, sys
data = json.load(sys.stdin)
for f in data.get('tree', []):
    p = f['path']
    if p.lower().endswith(('.png','.jpg','.jpeg','.webp','.gif')):
        print(p)
" | head -30
```

选出需要的后下载：

```bash
curl -sL "https://raw.githubusercontent.com/{owner}/{repo}/main/{path}" -o "$IMG_DIR/{描述性文件名}.{ext}"
```

### 来源 2：官方博客/新闻页

方法 A：WebFetch，prompt 要求列出所有图片 URL 并按 banner/benchmark/架构/demo 分类。

方法 B：WebFetch 返回不完整时用 curl 补抓：

```bash
curl -sL "{官方博客URL}" | grep -oP 'https?://[^"<>]+\.(png|jpg|jpeg|webp)' | head -20
# 针对 CDN 域名
curl -sL "{官方博客URL}" | grep -oP '(src|content)="[^"]*"' | grep -i 'oss\|cdn\|static' | head -20
```

### 来源 2b：SPA 官方博客抓不到图时，用 CDN 编号探测（2026-09-20 实测）

`qwen.ai/blog` 这类前端渲染的博客，`curl` 拿到的 HTML 里**一张图都没有**（图片由 JS 在浏览器里注入），WebFetch 能读到正文但同样读不到 `<img>`。别在这上面耗时间，先看官方 README 里有没有 CDN 前缀，然后按编号探测：

```bash
B="https://qianwen-res.oss-cn-beijing.aliyuncs.com/Qwen-Image/image2.1/images"
for i in $(seq -w 1 60); do
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 15 -I "$B/example-$i.png")
  [ "$code" = "200" ] && echo "example-$i.png OK"
done
```

得到的编号顺序通常和 README / 博客的图文顺序一致，可以反推每张图的用途（Qwen-Image-2.1 这次：01=bench 对比图、02=推理效率图、03=注意力架构图、04-06=透明素材、15-16=多参考图合成、18-19=圈选局部编辑输入与结果、42=分镜、43-44=文字渲染）。博客里的 benchmark 图往往就是编号靠前的那张。

`-I` 发 HEAD 请求最省流量；不带 `-I` 会真把文件拉下来。

### 官方 benchmark 图必须分块放大逐条核对（2026-09-20 踩到）

官方对比图动辄 3000px 宽、二十多个柱子，整张 Read 进去会被降采样，**中间区段的分数和参数量一定会读错或漏读**。正确做法是按三分之一切开再读：

```python
from PIL import Image
im = Image.open('example-01.png'); w, h = im.size
for i, (x0, x1) in enumerate([(0, w//3), (w//3, 2*w//3), (2*w//3, w)]):
    im.crop((x0, 0, x1, h)).save(f'b{i}.png')
```

每块单独 Read，逐条抄下分数、模型名、参数量。切块时注意上下两条图例（总分柱 / 参数量柱）在同一个 x 区间内，一块里能同时读到。

对照验证：这次切块读出的 60.28 / 64.69 / 59.82 / 57.84 / 56.78 / 56.21 / 55.33 / 54.57 / 54.07 / 52.06 / 51.99 / 50.81 / 50.29 / 49.23 与 Qwen-Image-Bench 论文排行榜完全吻合，说明读图口径可靠。

**单位坑**：同一份模型，英文博客写「33 GB 下载体积、17.5 GB 文本编码器」用的是十进制 GB，ModelScope 文件列表给的是 GiB。`33 GB ≈ 30.85 GiB`，两者不矛盾。转述时标明口径，否则读者会以为对不上。

### 来源 3：用户分享的公众号文章

用户发来 `mp.weixin.qq.com/s/...` 链接时，**先把文章里的图片保存下来**：

```bash
# 方法 A：直接匹配 mmbiz 域名
curl -sL "{公众号文章URL}" | grep -oP 'https?://[^"<>]+mmbiz\.qpic\.cn[^"<>]+' | head -10

# 方法 B：data-src 属性（微信懒加载，图片真实地址在这里）
curl -sL "{公众号文章URL}" | grep -oP 'data-src="[^"]+"' | head -10

# 方法 C：所有 img 标签
curl -sL "{公众号文章URL}" | grep -oP '<img[^>]+src="[^"]+"' | grep -oP 'src="[^"]+"' | head -10
```

这些图通常有 benchmark 对比图（Arena 排名截图）、官方公告截图、产品 UI 截图。下载后需裁剪去水印，**用 Read 验证内容再决定是否使用**。

### 来源 2c：Framer 建站的官网，图片全在 HTML 里（2026-09-21 实测）

TypeSafe（typesafe.ai）这类用 **Framer** 搭的官网，和上面的 SPA 情况正好相反：`curl` 抓到的 HTML 里
图片链接是齐全的，能一次抓完，不需要探测。图片 CDN 是 `framerusercontent.com/images/<ID>.png`，
去掉 `?scale-down-to=` 之类的查询串就是原图。

```bash
curl -sL -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" "https://typesafe.ai/blog/<slug>" -o blog.html
"$WEWRITE_PY" -c "
import re
h = open('blog.html', encoding='utf-8', errors='ignore').read()
for i in sorted(set(re.findall(r'(?:src|srcset|data-src)=\"([^\"]+)\"', h))):
    if re.search(r'\.(png|jpg|jpeg|webp|svg|mp4)', i, re.I): print(i)
"
```

两个坑：

1. **抓到的图大部分是装饰性的**（点阵背景、hero 装饰）。判断办法是看文件大小：同一个域名下
   4000×4000 却只有十几 KB 的，基本都是点阵底纹，直接跳过。真正的 benchmark 图通常 25KB-120KB。
2. **别指望抓到视频**。Framer 页面里的 `.mp4` 不在 HTML 源码里（由 JS 注入），`grep .mp4` 只会
   捞出一堆 `.woff2` 字体。要视频帧就换渠道，别在这上面耗时间。
3. **首页和博客页面的图不是同一组**。benchmark 图表挂在 `/blog/<slug>` 上，首页只有品牌图，
   两边都要抓。

### 来源 4：搜索结果新闻页

```bash
curl -sL "{新闻URL}" | grep -oP 'https?://[^"<>]+\.(png|jpg|jpeg|webp)' | grep -v 'avatar\|icon\|logo' | head -15
```

### 来源 4b：中文科技媒体的防盗链与「代理缩略图藏原图」（2026-09-22 实测）

国内媒体站的图片大多有防盗链，直连 CDN 会返回一个几百字节的错误页（HTML 或 JSON），
**PIL 会报 `UnidentifiedImageError`**，看起来像图片格式问题，其实是没带 referer。判据是文件大小：正常图几十 KB 到几 MB，错误页普遍 130-500 字节。

**量子位 qbitai.com**：必须带 referer，且 `www.qbitai.com` 路径给原图、`i.qbitai.com` 给压缩版：

```bash
# 错误：返回 ~490 字节
curl -sSL -o x.png "https://i.qbitai.com/wp-content/uploads/2026/09/<hash>.png"
# 正确：带 referer
curl -sSL -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -e "https://www.qbitai.com/" \
  -o x.png "https://www.qbitai.com/wp-content/uploads/2026/09/<hash>.png"
```

正文图与侧栏推荐图混在同一个 `content` 容器里，**按文档顺序提取 `<img>` 才能分清哪张属于本文**；
带 `2026/09/` 这类当月目录不代表就是正文图，仍要 Read 验证（这次就捞到几张侧栏的插画和别家文章的推文截图）。
页面里 `srcset` 会给出同一张图的多个尺寸变体（`-768x329`、`-1536x658`），取不带后缀的原图。

**网易 163.com / dy 文章**：正文图走 `nimg.ws.126.net/?url=<urlencoded>&thumbnail=...` 代理，
把 `url=` 后面的地址 **URL 解码**出来，去掉 `thumbnail` 参数直连，就是全尺寸原图：

```bash
# 代理缩略图（660 宽）
# https://nimg.ws.126.net/?url=http%3A%2F%2Fdingyue.ws.126.net%2F2026%2F0922%2Fxxx.jpg&thumbnail=660x2147483647&quality=80&type=jpg
# → 解码 url 参数后直连拿原图（实测 1714x750）
curl -sSL -A "Mozilla/5.0" -o slide.jpg "http://dingyue.ws.126.net/2026/0922/xxx.jpg"
```

这条通道很实用：同一篇稿子在网易转载页的图往往比新浪、搜狐版本更干净（新浪版常带媒体号水印），
而且尺寸最大。**多平台转载的稿子，优先去网易版捞图。**

**新浪 sinaimg**：`k.sinaimg.cn/.../w{宽}d1q{质量}cms.jpg` 这种带尺寸后缀的形式**只有页面实际引用过的
那几档宽度能用**，凭猜加宽会 404（这次 w700 通、w750/w800/w1000/w1200/w1400 全挂）。
拿不到更大尺寸时就去别的转载平台找，别在原站反复试。

### 来源 4c：Qwen 官方博客图片走两个不同 CDN，且不支持 HEAD

`qwen.ai/blog` 是 SPA，`curl` 拿到的 HTML 里一张图都没有。图片真实地址在两个前缀下：

- `https://qianwen-res.oss-cn-beijing.aliyuncs.com/<模型名>/...`（Qwen-Image 系列用这个）
- `https://qianwen-res.oss-accelerate.aliyuncs.com/<模型名>/...`（Qwen3.8-Flash-Next 用这个）

**最省事的路子是读官方 GitHub 仓库的 README**：里面的 `![...](https://qianwen-res...)` 直接给出可用直链，
比 CDN 编号探测快得多。Qwen 团队把仓库建在 `QwenLM/<模型名>` 下，用 org repos API 一次列全：

```bash
curl -sL "https://api.github.com/orgs/QwenLM/repos?per_page=100&sort=updated" \
  | "$WEWRITE_PY" -c "
import json,sys
for r in json.load(sys.stdin)[:25]: print(r['name'], '|', r['pushed_at'])
"
# 再取 README
curl -sL "https://api.github.com/repos/QwenLM/<模型名>/contents/README.md" \
  -H "Accept: application/vnd.github.raw+json"
```

**`oss-accelerate` 这个 CDN 不支持 HEAD 请求**（`curl -I` 一律返回 `000`），
所以探测文件是否存在必须用 GET 加体积判断，别被 `000` 误导成「文件不存在」：

```bash
sz=$(curl -sSL -o _p.bin -w "%{size_download}" "$URL")
[ "$sz" -gt 5000 ] && echo "存在 $sz 字节"
```

另外 `git/trees` API 列出的图片可能只有 `tech_report.pdf` 之类的文件——这种情况下的架构图、benchmark 图
都在 README 的外链里，不在仓库文件树里。**先看 README，再决定要不要探测。**

## 网络环境：raw.githubusercontent 被墙，改用 jsDelivr（2026-09-13 踩到）

本机走代理，`raw.githubusercontent.com` 会直接报错：

```
curl: (7) CONNECT tunnel failed, response 502
```

`api.github.com` 是通的，所以「API 能列文件但下载不了图」是典型症状，别误判成路径写错。

**替代方案：jsDelivr 的 GitHub CDN，完全等价且更快。**

```bash
curl -sSL "https://cdn.jsdelivr.net/gh/{owner}/{repo}@{branch}/{path}" --output "{描述性文件名}"
```

- 支持任意分支：`@main`、`@master`、`@v4.9.0` 都行
- 也会 302 到真实内容，`curl -L` 必须带
- WebFetch / Read 工具不受这个限制（它们走另一条网络通道），只有 shell 里的 curl 会中招

**`cdn.jsdelivr.net` 自己也会被墙（2026-09-28 实测）**。症状是 `http_code=000`、exit 28（超时），
和 raw.githubusercontent 一样没有提示。这时换 **`fastly.jsdelivr.net`**，路径完全相同，实测秒级返回：

```bash
# 不通
curl -sSL --max-time 25 "https://cdn.jsdelivr.net/gh/Tencent/WeKnora@main/docs/images/readme/architecture-cn-light.svg"   # http=000
# 通
curl -sSL --max-time 40 "https://fastly.jsdelivr.net/gh/Tencent/WeKnora@main/docs/images/readme/architecture-cn-light.svg" # http=200, 36176 B
```

判断链路的办法是给 curl 加 `-w "http=%{http_code} size=%{size_download}\n"`，看到 `000/0` 就是不通，
别反复重试同一个域名。**大文件（>150KB 的 webp）耗时可能超过 40 秒**，`--max-time` 给足 120，
并在循环结束后用 `stat -c%s` 逐个核对体积，`-o` 写空文件是常见偶发问题。

**另外两条备用通道（2026-09-15 实测）**：

1. **Contents API 直接拉文件内容**（症状是 `github.com`/`raw.githubusercontent.com` 直连 Connection reset 时最稳）：
```bash
curl -sL -H "Accept: application/vnd.github.raw+json" \
  "https://api.github.com/repos/{owner}/{repo}/contents/{path}" --output "{文件名}"
```
2. **GitHub 官方 OG 卡片**：README 没有实图（只有 SVG logo 或纯文字）的项目，可用 `https://opengraph.githubassets.com/1/{owner}/{repo}`（1200x600 PNG，带星数/描述），算 GitHub 官方生成的配图，微信上传正常。`opengraph.githubassets.com` 与 `api.github.com` 一样不被墙。

另一个坑：**`curl -o` 在长 for 循环里偶发写空文件**（回显 200 但 size=0）。改成 `curl -sSL "$url" > "$file"` 重定向，或把 `-o` 路径写成绝对路径并逐张校验 size。

## SVG 官方图表转 PNG（无头 Chrome）

项目官方仓库里的 benchmark 图常是 `.svg`，微信不吃 SVG，Pillow 也读不了（`cairosvg` 装了也白装，Windows 上缺 `libcairo-2.dll`）。**用本机 Chrome 无头模式截图**，效果最好：

```bash
CHROME="/c/Program Files/Google/Chrome/Application/chrome.exe"
cat > "_w.html" <<'EOF'
<html><body style="margin:0;padding:0;background:#ffffff">
<img src="chart.svg" width="1720" height="976">
</body></html>
EOF
"$CHROME" --headless --disable-gpu --hide-scrollbars \
  --default-background-color=FFFFFFFF \
  --screenshot="C:\\path\\to\\images\\chart.png" \
  --window-size=1720,976 \
  "file:///C:/path/to/images/_w.html"
rm -f _w.html
```

要点：

- `--screenshot` 的值**必须是绝对 Windows 路径**（`C:\...`）。写相对路径或 `/c/...` 会报 `Failed to write file: 拒绝访问 (0x5)`
- `<img>` 的 `width`/`height` 设成原始 viewBox 的 **2 倍**，得到 2x 分辨率，微信里才不糊
- `--default-background-color=FFFFFFFF` 保证透明底变白底，否则深色主题下会出问题
- 转完用 Read 看一眼，确认渲染完整、没有裁切

Edge 的路径是 `/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`，参数一致。

### 备选：纯 Python 转 SVG（没有 Chrome 时用，2026-09-28 实测）

Chrome 不可用（或不想为一张图起浏览器）时，`svglib` + `reportlab` 可以全程在 Python 里完成。
本机 `$WEWRITE_PY` 环境已具备，装依赖：

```bash
"$WEWRITE_PY" -m pip install svglib rlPyCairo pycairo
# 关键：必须把 cairocffi 卸掉，否则起不来（原因见下）
"$WEWRITE_PY" -m pip uninstall -y cairocffi
```

```python
from svglib.svglib import svg2rlg
from reportlab.graphics import renderPM
d = svg2rlg('chart.svg')
sc = 2.4                      # 2.4x 出图，微信里不糊
d.width *= sc; d.height *= sc; d.scale(sc, sc)
renderPM.drawToFile(d, 'chart.png', fmt='PNG')
```

三个必踩的坑：

1. **`rlPyCairo` 会优先 import `cairocffi`，而 cairocffi 在 Windows 上抛 `OSError: no library called "cairo-2" was found`。
   源码里只有 `except ImportError`，接不住 OSError，所以 pycairo 的 fallback 永远不触发。**
   解法就是上面那句 `pip uninstall -y cairocffi`，它才会回落到 pycairo。
2. **中文会全部渲染成方块（tofu ████）**，因为 SVG 里写的 `font-family="Inter, -apple-system, ..."` 一个都不在本机。
   必须注册一个中文字体，并把 SVG 里的 `font-family` 属性整体替换掉：

```python
import re
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
pdfmetrics.registerFont(TTFont('SimHei', 'C:/Windows/Fonts/simhei.ttf'))  # 单文件 TTF，别用 msyh.ttc
h = open('chart.svg', encoding='utf-8').read()
h = re.sub(r'font-family\s*=\s*"[^"]*"', 'font-family="SimHei"', h)
h = re.sub(r"font-family\s*=\s*'[^']*'", 'font-family="SimHei"', h)
open('chart.patched.svg', 'w', encoding='utf-8').write(h)
```

   判据是**文件体积**：换成中文字体后出图会明显变大（这张架构图 291KB → 533KB）。
   不管走哪条路，出图后**必须 Read 看一遍**，方块字和裁切只有肉眼能发现。
3. **Git Bash 的 `/tmp` 对 Windows 原生 Python 是不可见的**。`cd /tmp/x` 后 PATH 看得见文件，
   但 Python 里 `glob('/tmp/x/*.svg')` 返回空列表，且**不报错**，表现为「脚本什么都没做」。
   实测 `/tmp` 真实位置是 `C:\Users\lulu\AppData\Local\Temp`。**一律用工作区内的绝对 Windows 路径
   （如 `D:\...\wkimg`）在 bash 与 Python 之间传递文件**，或用 `cd /tmp/x && pwd -W` 取真实路径。

## 下载后处理

```bash
IMG_DIR="{run_dir}/images"
mkdir -p "$IMG_DIR"

# webp 批量转 png（微信不支持 webp）
cd "$IMG_DIR" && "$WEWRITE_PY" -c "
from PIL import Image
import glob
for f in glob.glob('*.webp'):
    Image.open(f).convert('RGB').save(f.replace('.webp', '.png'), 'PNG')
" && rm -f *.webp
```

**每张图片用 Read 工具验证**——能显示、尺寸合理、内容跟预期一致。发现不对立刻删掉重找。

## 图片映射清单

下载完成后建立映射，记录每张图和章节的对应关系：

```
| 图片 | 类型 | 用于章节 | 来源 |
|------|------|---------|------|
| demo-screenshot.png | 效果展示 | 03 实测效果 | GitHub README |
| benchmark-chart.png | 评测对比 | 02 性能数据 | arXiv 论文 |
| architecture.png | 架构图 | 01 技术原理 | 官方博客 |
| official-banner.png | 封面候选 | 封面 | 官网 |
```

## 插入位置

按**内容相关性**嵌入，不是随意堆放：

| 图片类型 | 插入位置 |
|---------|---------|
| 官方 banner/介绍图 | 导语之后、第一个章节之前 |
| 架构/流程图 | 解释技术原理的章节开头或中间 |
| 评测/benchmark 图 | 对比性能数据的段落之后 |
| demo/效果展示图 | 展示实测效果的章节 |

```markdown
![图片描述](images/文件名.png)
```

每张图必须有描述性 alt 文字（`check_format.py` 校验）。**配图下方不加任何图注**：
不写 `*（来源：xxx）*`、不写 `*图：xxx*` 这类说明行。图片要表达的内容，直接写进正文段落。

## 封面

从已下载图片中选一张。优先级：官方 banner/hero 图 > 架构图 > demo 效果图。

选定后**仅做裁剪和缩放**到 900×500：

```python
from PIL import Image
im = Image.open(cover_path).convert('RGB')
w, h = im.size
target_ratio = 900 / 500
if w / h > target_ratio:
    new_w = int(h * target_ratio)
    left = (w - new_w) // 2
    im = im.crop((left, 0, left + new_w, h))
else:
    new_h = int(w / target_ratio)
    top = (h - new_h) // 2
    im = im.crop((0, top, w, top + new_h))
im.resize((900, 500), Image.LANCZOS).save(cover_png_path, 'PNG')
```

**禁令**：不用 draw.text() 加文字、不生成新背景/卡片/图形。封面必须是原始图片的裁剪/缩放版。

## 表格转图片

**微信公众号编辑器表格渲染极差**：列宽固定、文本被截断（"Benchmark" 渲染成 "Be nch m ark"），移动端竖排字符堆叠。**所有对比类表格都用图片承载，不写 markdown 表格。**

工具：`~/.workbuddy/skills/tech-wechat-writer/tools/table_style.py`

脚本用 `$WEWRITE_PY` 跑（需要 Pillow）：

```python
import sys
sys.path.insert(0, 'C:/Users/lulu/.workbuddy/skills/tech-wechat-writer/tools')
from table_style import make_comparison_table

make_comparison_table(
    headers=['模型', '调整前价格', '调整后价格', '变化说明'],
    rows=[
        ['GPT5.6 Luna', '输入 $1.00\n输出 $6.00', '[GREEN]输入 $0.20\n[GREEN]输出 $1.20', '[RED]输入降价 80%'],
    ],
    output_path='images/table-pricing.png',
    col_widths=[1.3, 1.2, 1.2, 1.3],
)
```

- **颜色前缀**：`[RED]`红 / `[GREEN]`绿 / `[ORANGE]`橙（仅这三个标签有效，且必须写在单元格首行开头或 `\n` 换行后的子行开头，不要写 `[YELLOW]` 或放在行中）
- **生成后必跑预检**：用 `"$WEWRITE_PY" C:/Users/lulu/.workbuddy/skills/tech-wechat-writer/tools/check_tables.py gen_tables.py` 检查无硬断截词、无超高折行（≥4 行时主动精简文案），再 `Read` 肉眼确认图片
- **emoji 自动检测**：emoji 用 seguiemj 字体，中文用 msyh，混排不丢字
- **样式**：表头分色（灰/蓝/绿/黄）、降价绿色 #059669、涨价红色 #DC2626、圆角白底卡片
- 一篇文章 1-2 张表格图都可以；**数据少于 3 行时不需要表格，直接叙述**；**表格已在正文里的，正文只挑 1~2 个最炸反差点讲透，严禁再把整表数字抄成文字墙！**

### 坑：列宽不够会横向串列，不会自动换行

单元格里的 `\n` 能换行（表头长的列靠这个压两行），但**单个长词不会折行，会直接压到右边一列上**。典型症状是第一列项目名（如 `context-mode`）盖住第二列文字。

调 `col_widths` 是唯一的解，别指望它自适应：短标签的列给 0.9-1.1，长词所在的列给 1.9 以上。改完**必须 Read 出图确认**没有串列再往下走。实在挤不开就缩短文案（`反复灌进上下文的原始工具输出` → `反复灌入的原始输出`）比调列宽更省事。

引用方式与普通图片一致，alt 写清表格内容，图下不加任何说明行。

## 禁止行为

- ❌ 用 PIL/Pillow 自生成信息图、卡片图、时间线图、对比图
- ❌ 在原始图片上叠加文字、框线、箭头
- ❌ 下载了图片但不 Read 验证就直接用
- ❌ GitHub 项目只靠扒 HTML 找图（用 git/trees API）
- ❌ 用户发了公众号文章但不提取里面的图片
- ❌ 用 AI 生成封面（8/14 那篇踩过，封面是 AI 生成的 `A_minimalist_tech_cover_image_*.png`）
- ❌ 图表/表格用 markdown 渲染而不转图片

**唯一例外**：表格可以用 `table_style.py` 生成图片承载（数据是你自己整理的，不是伪造的）。

## 网络受限时的图片源备选（2026-09-14 实测）

直连不通时的可用替代，按优先级：

- **Hugging Face 不通** → 用 `hf-mirror.com` 镜像，模型卡和 `cdn-thumbnails.hf-mirror.com/social-thumbnails/models/<org>/<name>.png` 缩略图都能拿
- **Wikipedia / arxiv 不通** → 放弃人物照片，改用其他官方图
- **官方公告页**（deepseek.com、anthropic.com 等）curl 直接抓 HTML，grep `\.(png|jpg|webp)` 抠图链，比 WebFetch 更快更全（WebFetch 可能漏掉 lazy-load 的 src）
- **官方论文 PDF** → `pymupdf` 渲染整页成 PNG 当配图（标题页/图表页），矢量图不会在 `page.get_images()` 里出现，直接渲染页面即可
- 下载时带 `-A "Mozilla/5.0"` UA，部分站点无 UA 会拒绝
