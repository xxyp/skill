# 本地部署专栏 · 选题库与事实底稿

配合 `local-deploy-column.md` 使用。**动笔前先读「事实底稿」**，里面是被多来源
交叉验证过的硬事实与容易写错的点。选题按「数据锚点」列出，写稿时可直接取用，
不用重新找料。

## 一、事实底稿（写错这些=事实性错误）

### Qwen3.8-27B（本栏目主力）

| 项 | 事实 | 来源 |
|----|------|------|
| 发布 | 2026-08-13/14 上线 Hugging Face | yottalabs、qwen-ai.chat |
| 仓库 | `Qwen/Qwen3.8-27B` | 官方 |
| 协议 | **Apache 2.0**（商用/修改/再分发均可） | 模型 card |
| 参数 | 28B 稠密 | 官方 card |
| 架构 | 64 层，混合注意力：16 × (3 × Gated DeltaNet → FFN + 1 × Gated Attention → FFN)。**只有 1/4 的块需要全量 KV cache** | 模型 card |
| 注意力 | **官方 config.json（2026-09-29 现读）：num_attention_heads 24、num_key_value_heads 4、head_dim 256**。乘积 1024 与旧反推一致，KV 每 token 64 KiB 不受影响。旧底稿写「32 头 / 8 KV 头 / head_dim 128」是错的，但乘积恰好相同，历史显存账全部无需返工 | config.json 现读 |
| 多模态 | **原生视觉**，支持图像与视频输入；pipeline tag 为 image-text-to-text | 模型 card |
| 上下文 | 262,144 原生，YaRN 可扩至约 1M | 模型 card |
| 思考模式 | 混合思考默认开启，`reasoning_effort` **默认 xhigh** | 官方文档 |
| 授权注意 | 商用无限制；但**不要与 2.4T 的 license 混谈** | — |

Benchmark（官方/vendor 口径，引用时必须标明"官方数据"）：
SWE-bench Pro **61.7** · Agentic terminal coding **73.0** ·
LiveCodeBench v6 **90.3** · GPQA Diamond **89.2**

发布 48 小时社区热度：Unsloth GGUF 量化包下载 **86.8 万次**、
官方 FP8 权重 **12.3 万次**、Hacker News 帖子 **1387 分 / 760+ 评论**。
（来源：jdon 汇总，属社区口径）

**GGUF 量化文件真实大小（GiB）**：

⚠️ **2026-09-18 全量重核，旧表作废**。旧表（UD-Q4_K_XL 16.69、UD-Q3_K_XL
12.52、UD-IQ3_XXS 11.09、IQ4_XS 14.63…）来自 localaimaster，其页面注明
**采集于 2026-08-18**；而 unsloth 仓库 `lastModified = 2026-08-20`，之后部分
动态量化文件被替换成更小的版本。**一切以 HF API 字节数为准**：

```bash
curl -s "https://hf-mirror.com/api/models/unsloth/Qwen3.8-27B-GGUF?blobs=true"
```

下表为 2026-09-18 读到的字节数换算（GiB = 字节 ÷ 1024³）：

| 量化 | GiB | bpw | 量化 | GiB | bpw |
|------|-----|-----|------|-----|-----|
| UD-IQ1_M | 6.27 | 1.92 | UD-Q4_K_S | 14.30 | 4.39 |
| UD-IQ2_XXS | 6.77 | 2.08 | UD-Q4_K_M | 15.33 | 4.70 |
| UD-Q2_K_XL | 9.15 | 2.81 | **UD-Q4_K_XL** | **16.35** | 5.02 |
| **UD-IQ3_XXS** | **10.18** | 3.12 | Q5_K_M | 18.41 | 5.65 |
| UD-IQ3_S | 11.21 | 3.44 | Q6_K | 20.47 | 6.28 |
| **UD-Q3_K_XL** | **12.24** | 3.76 | Q8_0 | 27.05 | 8.30 |
| **UD-IQ4_XS** | **13.27** | 4.07 | BF16(2 分片) | 50.90 | 16.0 |

附件：mmproj-F16 **0.86 GiB**、mmproj-BF16 0.87 GiB、
MTP 草头 `MTP/mtp-Qwen3.8-27B-Q4_0.gguf` **1.28 GiB**。

⚠️ 常见错误：`Q4_K_M` 标称 4bit，实际 UD-Q4_K_M 15.33 GiB ≈ 4.70 bpw。
原因是部分张量保留高精度。**写"4bit 就是四分之一体积"必错。**

⚠️ 来源冲突（2026-09-17 发现，2026-09-18 定位到原因）：hardware-corner.net
称其测试用「Q4_K Small 16.68 GiB」，与 unsloth 文件表的 Q4_K_S（14.30 GiB）
对不上，反而接近 8/18 快照里的 UD-Q4_K_XL（16.69 GiB）。引用该站速度数据时
**保留它的原文口径标注**，不要替它改写成 unsloth 表的档位名；文件大小一律以
HF API 字节数为准。

### Qwen3.5-4B / Qwen3.5-9B（8G/12G 卡的替代模型，2026-09-19 核验）

- **官方 Qwen3.8 家族没有 4B/9B**：HF API `author=Qwen&search=3.8` 只有
  27B / 27B-FP8 / 2.4T-A95B / Flash-Next。搜"Qwen3.8-4B"出来的全是抢注仿冒
  （empero-ai 那个是 Qwen3.5-4B 的第三方改动）。替代模型必须用 Qwen3.5 系列
- 官方仓库 `Qwen/Qwen3.5-4B`、`Qwen/Qwen3.5-9B`：Apache 2.0，image-text-to-text
  原生多模态，原生上下文 262144，2026-03-02 发布，下载量 4B 693 万 / 9B 931 万（2026-09-19）
- 架构（官方 config.json，两档同一模板）：32 层，每 4 层 1 个 full_attention
  （8 个全注意力层），4 KV 头 x 256 head_dim，hidden 4B 2560 / 9B 4096。
  **KV 每 token 32 KiB（FP16），是 27B 的一半**
- GGUF 真实大小（unsloth 仓库 HF API 字节数，2026-09-19 我读的；两仓库
  lastModified 2026-03-02）：
  - 4B：Q6_K **3.28**、Q8_0 4.17、Q4_K_M 2.55 GiB；mmproj-F16 0.63
  - 9B：Q6_K **6.95**、Q8_0 8.87、Q4_K_M 5.29、Q4_0 5.01 GiB；mmproj-F16 0.86
- vram_calc.py 已内置 `qwen3.5-4b` / `qwen3.5-9b` 预设（同日修正了原来指向
  不存在模型的 `qwen3.8-4b` 预设）
- 关键判定（vram_calc，扣 1 GiB 预留 + 1.7 GiB 开销）：
  8G 卡 27B 最小量化 UD-IQ1_M 也放不下（8K 合计 8.11 GiB，差 1.11）；
  12G 卡 27B 只有 UD-IQ2_XXS 2bit 能塞（FP16 KV 40K / q4_0 144K）；
  8G 卡正解 4B Q6_K（上限 65K/122K/230K 按 KV fp16/q8_0/q4_0）；
  12G 卡正解 9B Q6_K（75K/142K/256K 跑满）

### Qwen3.8-27B 在 Apple Silicon 上（Mac 轴，2026-09-20 核验）

**核心事实：统一内存不是全给 GPU 的。** Metal 通过
`recommendedMaxWorkingSetSize` 给出建议工作集，默认约为装机内存的 74-75%：

- 实测 1：MacBook Pro M4 Pro 24GB / macOS 26，`ioreg -l | grep
  recommendedMaxWorkingSetSize` → **17.76 GiB**，占 24 GiB 的 74.0%
  （kartit.net，2026-08-24）
- 实测 2：Apple M5 Pro 64GB / macOS 26.6，Metal 建议工作集 hint **51.84 GB**
  = 48.28 GiB，占 64 GiB 的 75.4%（arXiv 2609.19169 SiliconBench，Table 6）
- 两台机器、两个独立来源，比例都是 74-75%。Apple 不公布公式，随 macOS 版本变过；
  `sysctl iogpu.wired_limit_mb=0` 表示"由内核推算"，不是"无限制"
- Apple 官方定义（Metal 文档原文）：「这个 GPU 设备在不影响运行时性能的前提下
  能分配多少内存的近似值」——是建议阈值，不是硬墙。跨过去不会立刻报错，
  但 M4 Pro 上有个驱动 bug 在等着（见下）

**Mac 口径的运行时开销是 3.0 GiB，不是 CUDA 的 1.7**。两个独立实测点反推：
kartit 跑通的 UD-Q3_K_XL 12.24 + mmproj-F16 0.86 + 16K ctx q4_0 KV 0.28 =
13.38 GiB，实测 wired **16.37 GiB** → 开销 2.99；同篇 Q4_K_M 15.33 + 0.86 时
峰值 19.6 GiB → 开销 3.1。`vram_calc.py` 已内置 `--unified` / `--mac-ladder`。

**Mac 上的量化体积（MLX，2026-09-20 从 mlx-community HF API 现读，
只取 .safetensors 之和）**：

| 量化 | GiB | 备注 |
|------|-----|------|
| MLX-mxfp4 | 14.17 | JustFit 论文用这个 |
| MLX-4bit | 14.95 | 与第三方 index total_size 16,054,262,240 B 互证（差 0.0017%） |
| MLX-oQ4 | 15.50 | |
| MLX-oQ6 | 21.70 | |
| MLX-8bit | 27.48 | |
| MLX-bf16 | 50.96 | 与 Ollama `27b-mlx-bf16` 51.77 GiB（含辅助层）同量级 |
| MLX-MTP-4bit 草稿头 | 0.22 | 投机解码要额外驻留 |

⚠️ **GiB/GB 混用重灾区**：中文文章把 MLX 4bit 写成「16.1GB」（=14.95 GiB）、
8bit 写成「29.5GB」（=27.48 GiB）、BF16 写成「54GB/55.6GB」。
Ollama `qwen3.8:27b` 实际 **16.52 GiB（17.74 十进制 GB）**，被写成"18GB"。
写稿必须写清 GiB 还是十进制 GB。

**24GB Mac 判定表（vram_calc，预算 17.76 GiB，开销 3.0 GiB）**：

| 量化 | 权重 GiB | 权重+开销 | 余量 | q4_0 KV 上限 | FP16 KV 上限 |
|------|---------|----------|------|-------------|-------------|
| UD-IQ3_XXS | 10.18 | 13.18 | +4.58 | 256K 跑满 | 73K |
| UD-Q3_K_XL | 12.24 | 15.24 | +2.52 | 143K | 40K |
| UD-IQ4_XS | 13.27 | 16.27 | +1.49 | 85K | 24K |
| MLX-mxfp4 | 14.17 | 17.17 | +0.59 | 34K | 9K |
| MLX-4bit | 14.95 | 17.95 | **-0.19** | 放不下 | 放不下 |
| UD-Q4_K_M | 15.33 | 18.33 | **-0.57** | 放不下 | 放不下 |
| MLX-8bit | 27.48 | 30.48 | -12.72 | 放不下 | 放不下 |

其他档位（MXFP4 口径）：16GB Mac 放不下（预算 11.84 vs 权重+开销 17.17）；
32GB 起 FP16 KV 能开 104K、q4_0 KV 跑满 256K；48GB 才轮到 8bit（q4_0 KV 256K）。

**Mac 的两个专属坑**：

1. **kernel panic 不是 OOM**。kartit 在 24GB M4 Pro 上加载 Q4_K_M（峰值 19.6 GiB
   = 预算的 110%）三次硬重启，panic 日志
   `pending memory object unexpectedly found in non pending hash`
   （IOGPUGroupMemory.cpp:528, WindowServer），但同一条日志里
   `Compressor Info: 4% of compressed pages limit (OK)` —— 内存压缩器只用 4%，
   **机器根本没缺内存，是 GPU 驱动的 bug**。同族问题在 MLX 也有
   （ml-explore/mlx#3186 M4 Max 大 prefill panic、mlx-lm#883 KV 无界增长拖死
   Mac Studio）。机制：GPU 分配走 wired memory，macOS 的 OOM killer 无法回收、
   甚至看不到压力；普通进程超内存会被杀，GPU 分配超了把内核一起带走
2. **上调 wired limit 是反向操作**。论坛万能答案
   `sudo sysctl iogpu.wired_limit_mb=20480` 在 24GB 机器上是帮倒忙：wired
   内存钉死在物理 RAM 上，不可压缩不可换出，上调不扩大停车位、只是把更多车
   焊死在地上，macOS 失去自救空间。kartit 上调后再次 panic

**Mac 实测数据锚点（全部社区实测，本机无 Mac 无法复现）**：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A22 | **12.60 tok/s**：UD-Q3_K_XL + llama.cpp **b10520** + 16K ctx + `-fa on -ctk q4_0 -ctv q4_0 --jinja`，单流无 MTP，干净系统；IQ4_XS 同配置 **12.87**；同配置带 4.15GB swap **11.26**（-11%）；wired **16.37 GiB** = 预算 92%，喂图后 94% | MacBook Pro M4 Pro 24GB / 273 GB/s / macOS 26 | kartit.net（2026-08-24） |
| A23 | MLX 投机解码 **32.0 tok/s** vs llama.cpp **12.9**（同机） | 同 A22 机器 | kartit.net |
| A24 | prefix cache **14.2x**：4,826 tokens 从 47.907s 到 3.371s | llama.cpp | kartit.net |
| A25 | **带宽定速度**：RTX 5070 Ti 896 GB/s 报 40-50 tok/s，按 273/896 缩放预测 12.2-15.2，**实测 12.60 正落在区间内**；M4 Pro 273 / M2·M3 Max 400 / Ultra 800 GB/s | 缩放关系与实测互证 | kartit.net |
| A26 | JustFit（arXiv 2609.17475，2026-09-15）：24 GiB M4 Pro + Qwen3.8-27B **MXFP4**，mlx-vlm 基线单请求只完成 **30,720** 位置，JustFit 推到 **212,992**（6.93x）；192K 输入+16K 输出三连跑 TG **4.9853 tok/s**、PP 68.311、峰值 20,975 MiB；32K 输入探针 TG **19.11 tok/s**（8K 24.31 / 64K 14.59），峰值中位 16,374 MiB；AIME 2026 **29/30**；双请求 2x(96K+16K) 共 229,376 位置聚合 12.55 tok/s | MLX 压缩 KV + 组件换驻 + 状态保持 | arXiv 2609.17475 |
| A27 | 64GB M5 Pro 上 8bit 权重跑 agent 负载（0.3K-8.9K prompt，256 token 上限）：llama.cpp c=1 out **3.8 tok/s**、TTFT p50 8.1s、ITL p50 104ms（**ITL 反推 ≈9.6 tok/s，与 3.8 是同一运行的两种算法**）；峰值 51.2 GB；BF16 55.6 GB 超过 Metal 建议工作集 hint（51.84 GB），所以被迫用 8bit | 100 prompts/level，2026-08-24/25 跑 | arXiv 2609.19169 |
| A28 | Ollama 官方 tag 真实体积（registry manifest，2026-09-20 我读的）：`27b` **16.52 GiB**、`27b-mlx` 16.93、`27b-mtp-q4_K_M` 16.52、`27b-mtp-q8_0` 27.92、`27b-mlx-bf16` 51.77 GiB | Ollama registry API | 我核对 |



### Qwen3.8-2.4T-A95B（2026-09-21 深度核验，选题 #5 已写）

以下全部为 2026-09-21 从 hf-mirror 现场核验的一手数据（HF API ?blobs=true 字节数、
config.json、LICENSE 原文、模型卡 README）：

- **架构（config.json 实证，vram_calc.py 预设已同步修正）**：92 层，
  `full_attention_interval=4` → **23 个全注意力层**（不再是估算）；Gated Attention
  **4 KV 头 × 256 head_dim**（旧预设写的 8×128 乘积恰好相同，KV 结果不受影响）；
  `mtp_num_hidden_layers=1` 有内置 MTP；`mamba_ssm_dtype` 默认 float32
- **参数总量 2,446,182,725,504**（safetensors 字典），约 2.4462T；每步激活 95B，
  512 专家（10 路由+1 共享），expert intermediate 2048
- **各仓库真实体积（我读的字节数）**：BF16 **4556.39 GiB**（4.892 十进制 TB）、
  官方 FP8 **2324.72 GiB**（F8_E4M3 2396.6B + BF16 49.6B，张量体与总量严丝合缝）、
  nvidia NVFP4 **1345.35 GiB**、Inferact NVFP4 1348.00、RadixArk NVFP4 1382.50、
  Inferact MXFP4 1487.42 GiB。媒体写的「1.32 TiB」「1.45 TB」都是同一批文件
- **4bit 不是 1/4**：nvidia 仓库参数字典 = U8 1185.4B（打包 4bit）+ F8_E4M3 39.9B
  + BF16 35.5B，缩放因子约占仓库 10%；BF16→NVFP4 实际 **3.39 倍**，非理论 4 倍
  （NVIDIA 卡自称"约 2.5 倍"，比实测还保守）
- **KV 每 token 92 KiB（FP16）**，256K 单流 23.00 GiB，只有 27B（64 KiB）的 1.44 倍
  ——模型大 87 倍，KV 只贵四成。**校准**：Fixstars 8×B300 实测 GQA KV 池 33.72
  容纳 1,537,600 tokens，与 23 层×每卡 1 KV 头×256×K+V×2B 算出的 33.725 GiB
  完全一致（差 0.015%）。⚠️ 该博客数字标 GB，按 GiB 读才吻合
- **门槛判定（vram_calc，节点毛容量 8×275.04≈2200 GiB）**：NVFP4 单节点可跑
  （余约 830 GiB，理论 36 路满上下文并发）；FP8 需 2 节点；BF16 需 3 节点
  （两节点 4400 GiB 连权重都装不下——vLLM 博客说"至少两节点"只对 FP8 成立）
- **license 原文（Qwen3.8-Max License）**：①月活≥1 亿或月收入≥2000 万美元 →
  界面显著展示模型名；②MaaS/AI Work Assistant 业务连续 12 个月收入≥5000 万美元
  → 需另行授权；内部使用豁免。**与 27B 的 Apache 2.0 不能混谈**
- **官方模型卡原文**：开源权重 text-only 且思考不可关；视觉、可关思考、默认 1M
  上下文是托管版 Qwen3.8-Max 的增量能力。采样参数 temperature 1.0 / top_p 0.95 /
  top_k 20；agent 任务建议推理 262K + 回答 128K 输出预算
- **下载对比**：27B 733 万次 vs 2.4T 5.5 万次（约 132 倍，2026-09-21 HF API）

新增数据锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A29 | 8×B300 单节点实测：权重 167.44/卡（×8=1339.5 GiB，与我读的 NVFP4 1345.35 差 0.4%）、MTP 草稿 7.32/卡、Mamba 状态池 29.40/卡、GQA KV 池 33.72/卡；启动 65 分钟（加载 57.5+2.3） | NVFP4，SGLang TP=8 | Fixstars（2026-08-13） |
| A30 | 吞吐：随机 8K/1K 并发 10 总 6184.5 tok/s、并发 50 峰值 11833.1；真实 agent 负载并发 1 总 1249.0/输出 238.6、TTFT 中位 116ms、ITL 10.1ms；为同硬件 Kimi-K3 的约 2 倍 | NVFP4+SGLang+NEXTN(MTP 3 步 4 草稿) | Fixstars |
| A31 | NEXTN 开启后 SGLang 并发上限 48，超出排队；并发 50 时 TTFT 中位 414→2253ms | SGLang 文档（Fixstars 引用） | 社区实测 |
| A32 | 官方每 GPU 超 4000 tok/s、每用户超 350 tok/s 是 **72 卡 GB300 NVL72、FP8**（ISL/OSL 8k/1k，TensorRT-LLM，MTP）；Pareto 图副标题自带口径 | 官方数据 | NVIDIA 开发者博客 |
| A33 | NVFP4 精度对照（官方数据）：GPQA Diamond 92.55→92.58、AA-LCR 71.5→71.63、Terminal Bench 2.1 76.03→76.4；AWS p6-b300 只能容量预留不能按需租 | nvidia 模型卡 | 官方数据 |

- 2026-08-12 发布 open weights，首次把 Max 级模型开放自托管
- 2.4T 总参数 / **95B 激活**，512 专家，每步用 10 个路由专家 + 1 个共享专家
- 92 层，混合注意力（多数层用有界递归状态，少数层保留全注意力）
- 262K 原生 → 约 1M 扩展；thinking **强制开启**（不能关）
- **协议是自定义的 Qwen3.8-Max License，不是 Apache**。对大型 MaaS 运营商有商业条件
- BF16 权重约 **4.89 TB**，必须 NVFP4 量化才能塞进 8 卡节点
- NVIDIA 官方在 GB300 NVL72 上报告 FP8 每 GPU **>4000 tok/s**、每用户 **>350 tok/s**（官方数据）
- ⚠️ 别把托管服务 Qwen3.8-Max 的视觉/非思考/内置工具当成开源权重的能力

### Qwen3.5 全家在纯 CPU 上（2026-09-22 实测，选题 #20 已写）

本机是第一篇「我实测」素材：无独显的 i5-10210U（4C8T，基础 1.6GHz，ARK 标 TDP-up
2.10GHz@25W，Win11 报告时钟 2112MHz）、2×8GB 三星 DDR4-3200 双通道
（ChannelA/B-DIMM0，WMI 可读）、15.84 GiB 物理内存、日常可用 5.06 GiB（68% 占用，
GlobalMemoryStatusEx）。**CPU 口径运行时开销实测 0.2 GiB**（llama-server 加载 4B Q4_K_M
8K 上下文，跑完一条请求后工作集 2.765 GiB 减权重 2.553），不是 CUDA 的 1.7。

**实测阶梯（llama.cpp b11095 / build 58367713a，Q4_K_M，t=4，pp256+tg128 单流，r=2）**：

| 档位 | 权重 GiB | pp256 | tg128 | 有效带宽(权重×tg) |
|------|---------|-------|-------|------------------|
| 0.8B | 0.50 | 56.15 | 16.66 | 8.7 GB/s |
| 2B | 1.19 | 25.89 | 8.64 | 10.9 GB/s |
| 4B | 2.55 | 11.61 | 4.29 | 11.7 GB/s |
| 9B | 5.29 | 6.41(r=1) | 2.48(r=1) | 14.1 GB/s |

- 线程（4B，同口径）：t2 8.00/3.14 → t4 11.58/4.46 → t8 **17.89/4.71**。
  prefill 吃核心（4→8 线程 +54%），decode 卡带宽（+6%）
- 量化（4B，t=4）：Q4_K_M 11.61/4.29 → Q6_K 7.98/**3.76** → Q8_0 9.32/**3.14**。
  ⚠️ prefill 非单调：Q6_K 比 Q8_0 慢（K 量化反量化更贵，prefill 是算力瓶颈）
- 有效带宽 11.7 GB/s 只有 ARK 官方上限 45.8 GB/s 的 1/4；模型越大越接近真实上限
- 0.8B 权重是 4B 的 1/5.2 但速度只有 3.9 倍——每 token 固定开销吃掉收益
- 判定（预算 5.06 GiB、开销 0.2、8K ctx fp16 KV）：0.8B 0.79✅ / 2B 1.48✅ /
  4B 3.00✅（64K 也放得下，fp16 KV 上限 74K）/ 9B 5.74❌缺 0.68 /
  27B UD-IQ1_M 6.72❌。9B 靠 mmap 兜底能跑，2.48 tok/s 不构成能用
- thinking 坑（Qwen3.5 默认开）：不关 `--reasoning` 时 64 token 预算全部花在
  reasoning_content、正文为空（我复现）。llama-server b11095 有
  `--reasoning off` / `--reasoning-budget N`（L0 核验）
- llama.cpp Windows CPU 版 zip 仅 18.5 MB，解压即用

新增数据锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A34 | Qwen3-4B-Q4_K_M 单流 5.3 tok/s（i5-8250U/16G/Win10）；同文 RTX 4090 单流 48.7 | llama.cpp，-ngl 0 / 99 | CSDN 社区实测 |
| A35 | Qwen3.5-4B-Q4_K_M 纯 CPU 6.41 tok/s、核显 Vulkan 8.57（i5-1235U/32GB DDR5-4800） | llama.cpp server | 社区实测帖（原始链接未留存） |
| A36 | itsfoss 八机型汇总：2B 以下 18-36、3-4B 约 7-10、7-8B 约 3-4 tok/s（普通 i5 笔记本） | CPU-only 汇总 | localaimaster 转 itsfoss 2026-05 |
| A37 | 带宽上限公式 tok/s ≤ 带宽÷权重字节；decode 带宽瓶颈、prefill 算力瓶颈；实际约为上限 60-70%（桌面） | 方法论 | dev.to/multigrid + openclawdc |
| A38 | i5-10210U 官方：DDR4-2666/LPDDR4-2933、双通道、最大内存带宽 45.8 GB/s、AVX2 | 官方规格 | Intel ARK |

**vram_calc.py 升级（2026-09-22）**：新增 `qwen3.5-2b` / `qwen3.5-0.8b` 预设
（24 层、6 全注意力、2 KV 头×256，KV 每 token 12 KiB；量化体积全部 HF API 字节数核对）。

- 2026-03-02 发布 Qwen3.5 小模型系列（0.8B/2B/4B/9B），Apache 2.0，
  image-text-to-text，262144 原生上下文，thinking 默认开启
- 官方小尺寸横评（模型卡图，切块核对）：GPQA Diamond 4B **76.2** / 9B 81.7 /
  上代 30B-A3B 73.4 / gpt-oss-20b 71.5；MMMU-Pro 4B 66.3 > GPT-5 nano 57.2
- 官方 Qwen3.8 家族没有 4B/9B；搜「Qwen3.8-4B」全是抢注仿冒
- 量化体积（HF API 字节数 + 落盘双核）：0.8B Q4_K_M 0.496 / 2B 1.193 /
  4B 2.553 / 9B 5.290 GiB；4B 的 Q6_K 3.284 / Q8_0 4.175

### RTX 3090 24GB 上的口径阶梯（2026-09-23 核验，选题 #6 已写）

**同一张 3090 上并存六个社区数字，全部为真，口径不同**：25~30（Q5 UD GGUF + llama.cpp
版本未标 + 81,920 ctx + 单流 MTP）、31→41.3（Q4_K_M + llama.cpp 版本未标 + 单流，
MTP +33%）、38.39（Avuja INT4 + vLLM 0.27.1 + 147,456 + 单流无 MTP）、82（vLLM 单用户，
版本未标）、105（双卡，疑单用户）、417（vLLM 批处理短上下文）。前三个与后三个的
引擎版本/上下文大多缺失，写稿时缺项必须如实标「未标」。

新增锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A39 | vLLM 0.27.1（club-3090 补丁）+ Avuja INT4 + fp8_e4m3 KV + max-model-len **147,456** + max-num-seqs 1：解码 **38.39** tok/s 均值（3h 连跑）/42.3@10K/34@90K；prefill 871.93 均值/1000.26@10K/743.59@90K；BenchLocal 75 场景过 **71**（effort=low） | RTX 3090 245W、WSL2、E5-2690v4 | r/LocalLLaMA u/Altruistic_Heat_9531（2026-09-13，prismix.dev 存档） |
| A40 | **口径交叉验证（本栏目目前最准的一次）**：预算 22.74（=0.9475×24）− 权重 17.414 − FP8 KV（147,456×32 KiB=4.50 GiB）= 开销 0.83 GiB；代回 vram_calc 得单流上限 **147,324**，与其配置 **147,456** 差 132 token（0.09%）；作者自述天花板 154K 未用满 | 同 A39 | 我算 + 社区配置互证 |
| A41 | **90K OOM 对账**：社区口径 Q4_K_M 不开 KV 量化 90K 就 OOM；我按 UD-Q4_K_M（15.33 GiB）+ fp16 KV 算 **96K**，同量级，差 6K 来自桌面预留与开销怎么扣 | vram_calc | jdon 转述社区实测 + 我算 |
| A42 | **同样叫 4bit 差 1.06 GiB**：Avuja INT4-AutoRound 7 个 LM 分片 **18,698,400,496 B = 17.414 GiB** > unsloth UD-Q4_K_XL 16.35；vram_calc.py 新增 INT4-AutoRound 预设（bpw 5.34，另有 model_extra_tensors 0.791 GiB 不计入） | HF API 字节数，lastModified 2026-09-06 | 我读（2026-09-23） |
| A43 | **并发账**：8 路×8K ctx 的 KV = 4.00 GiB，恰好吃满 UD-Q4_K_XL 的 4.95 GiB 池减开销后的余量；64 路需 32 GiB，超预算 27 GiB；417 tok/s ≈ 十来路短请求聚合（417÷单流 40 上下，推算） | vram_calc --concurrency | 我算 |
| A44 | L0：llama.cpp **b11095** 参数表有 `--spec-type` 候选 `draft-mtp`、`-fa`、`-ctk/-ctv`、`-ctkd/-ctvd`（草稿头 KV 可单独设精度）；vLLM 的 `--kv-cache-dtype fp8_e4m3` = 每 token 32 KiB，llama.cpp 对应 q8_0 = 34 KiB | 本机 --help 核验 | 我核对（2026-09-23） |

vLLM 侧两个坑（A39 作者自述）：①编译缓存（Inductor/Triton + CUDA Graph）占显存，
JIT 编译 OOM 重跑一次可能复用缓存通过；反复试配置后缓存可涨到 5-6 GB，定稿要清缓存
重跑。②GDN 线性注意力的 KV/状态池 vLLM「预测得不太好」，`--gpu-memory-utilization`
（他用 0.9475）要一格一格磨。

### 量化质量阶梯（2026-09-24 核验，选题 #12 已写）

8 月 15 日至 9 月 2 日至少五拨人独立测了 Qwen3.8-27B 的量化质量，结论互相咬合。汇总页：
vramcalculator.com/qwen-3-8-27b-quantization。核心事实：

- **顶部塌缩**：Q6_K_M（23.1GB）与 Q4_K_XL（17.6GB）在 300 题上差 0.4 分（p=0.76），5.5GB 买不到东西
- **及格线在 UD-Q2_K_XL 9.83GB**（Marie 恢复率 96.0%）；原话「低于 9-9.5GB 你放弃得太多」
- **断崖**：UD-IQ2_XXS 74.3%（Marie 判 avoid，LiveCodeBench 略低于 Qwen3-4B-Thinking）、
  UD-IQ1_M 300 题 43.0%（-37.3，p<0.0001）；Unsloth 官方 Div-300@32 从 Q2_K_XL 约 25% 掉到 IQ2_S 的 8-10%
- **2bit 的条件**：单轮问答只差 0.9 分，agent 阶梯低 31 分（噪声底 3），低 thinking 再掉 8 分（p=0.003）
- **档位名是配方名**：UD-Q2_K_XL 内含 15 种格式，Q2_K 只占 7.2%，最大成分是 IQ3_XXS 25.3%；
  两家 Q4_K_M 差 2.16GB；AtomicChat IQ2_S 11.14GB > Unsloth IQ3_XXS 10.93GB（阶梯交叉）
- **厂家比档位重要**：同为 IQ2_S，AtomicChat 恢复 95.9% 过线，ISTA-DASLab 92.2% 挂掉
- **token 效率**：同 950 题，Q4_K_XL 9.47M / Q2_K_XL 11.89M / IQ1_M 15.41M token（+26% / +63%，比值我算）
- **KLD 不是排行榜**：ByteShape（EMNLP 2026 Industry Track）UD-IQ3_S 的 KLD 比同尺寸低约 20%，任务分反而更低
- **MTP 摘除**：8.37GB 及以下量化内置 MTP 草头被摘（省约 500MB），另下 Q4_0 草头 1.37GB；Q2_K_XL 不受影响
- **unsloth 文件大小以 HF 页面十进制 GB 为准**（6.19/6.73/7.27/8.37/9.83/10.9/13.1/14.3/16.5/17.6/29/54.7），
  2026-09-24 我读 API 字节数与页面完全一致

新增锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A45 | 300 题预注册对照（4×RTX 3090，置换检验 2 万次）：BF16 80.3% 基准、FP8 81.3(+1.0 p=0.49)、UD-Q6_K_M 80.8(+0.4 p=0.76)、UD-Q4_K_XL 79.6(-0.7 p=0.58)、UD-Q3_K_XL 79.9(-0.4 p=0.79)、UD-Q2_K_XL 79.4(-0.9 p=0.54)、UD-IQ1_M 43.0(-37.3 p<0.0001) | superalesha | vramcalculator 汇总 |
| A46 | agent 阶梯 /720（240 题，一半 agent，噪声底 3）：Q4_K_XL 660、Q4_K_M 652、IQ4_XS 650、Q3_K_XL 643、Q2_K_XL 629（低 31 分）；Q2_K_XL 低 thinking 掉 8.0 分 p=0.003 | superalesha | BitTide 转述 |
| A47 | Marie 15 个 GGUF（950 题、>150M token、RTX Pro 6000、约 8 天、95% 阈值）：bartowski IQ3_XXS 97.7 / IQ4_XS 99.1、AtomicChat IQ2_S 95.9 过、ISTA-DASLab IQ2_S 92.2 挂、UD-Q3_K_XL 100.0、UD-Q4_K_XL 101.0、UD-Q2_K_XL 96.0、UD-IQ3_XXS(UD) 95.5、UD-IQ2_XXS 74.3、UD-IQ1_M 53.4 | Marie newsletter 2026-08-29 | klotz 书签转引 |
| A48 | 张量成分（GGUF header 直读）：UD-Q2_K_XL 的 2.5bit 以下格式占 19.8%（它活了下来）、UD-IQ2_S 41.7%、UD-IQ2_XXS 63.9%、UD-IQ1_M 71.4%（它崩了）、UD-IQ3_XXS 8.9% | vramcalculator 读 unsloth 文件 | 我核对口径 |
| A49 | d4nnyy 36 文件 top-1 agreement：AD-IQ2_S 87.18%、AD-IQ1_M 76.34%；同名义 Q4_K_M 三家 KLD：lmstudio 16.8GB/0.02094、ggml-org 19.0GB/0.01470、AtomicChat 17.1GB/0.01126 | AtomicChat | vramcalculator 汇总 |
| A50 | Unsloth 官方 top-1 曲线：UD-IQ1_S 保留约 72% top-1 但 Div-300@32 只剩个位数——「1bit 保留 72% 精度」的传播话术坑在这里 | 官方数据 | unsloth.ai Dynamic 3.0 文档 |

### 引擎横评素材（2026-09-25 核验，选题 #14 已写）

**引擎轴核心事实**：引擎不改权重占用，改的是 KV 精度菜单、量化格式生态和并发能力。24GB 卡
UD-Q4_K_XL 的上下文上限随 KV 精度差 3.2 倍（vram_calc --max-ctx，2026-09-25 我算）：
fp16 79K（每 token 64 KiB）→ llama.cpp q8_0 149K（34 KiB）→ vLLM fp8 158K（32 KiB）→
llama.cpp q4_0 256K 跑满（16 KiB）。**想跑满 256K 只有 llama.cpp q4_0 一条路**。
量化生态：llama.cpp 只吃 GGUF；NInfer 只吃自家 NVFP4 格式；vLLM 两者都认但 GGUF 是二等公民。

新增锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A51 | 双 R9700（2×32GB，9950X，Ubuntu 26.04）三段阶梯：llama.cpp 默认 HIP 构建 + Q8_0 + 短提示单流 19.2；gfx1201 重编译 + tensor split + 16K ctx 单流 29.7；Radiance vLLM MXFP4 补丁（小版本未标）+ 256K + 投机解码（深度未标）184.9；prefill 590→1458→3948 | llama.cpp 版本未标 | alexkmiller.com（2026-09-07） |
| A52 | RTX 5090 32GB 三引擎：NInfer（NVFP4+FP8 KV+240K+MTP3 76%+2 并发）decode 1K 158 / 32K 213 / 128K 202；llama.cpp（Q5_K_M+q8_0 KV+196K+parallel=1，MTP 开但 gate check 失败）114/109/72；vLLM 短 ctx 约 70（wall-clock 不入表）。显存 NInfer 30.5 / llama.cpp 31.6 / vLLM 29.6（原文标十进制 GB）。质量 250+ 项配对 bootstrap p 0.69-1.0 无显著差异 | r/LocalLLaMA u/bengizmoed（2026-09-05，prismix 存档） | 社区实测 |
| A53 | **NInfer 快全部归因 MTP3**：裸 NVFP4 kernel 66-70 tok/s 与 vLLM 相当；限制：仅 Linux + 单卡 Blackwell + CUDA 13.1+，无 json_mode（400），有 /v1/messages/count_tokens；仓库 Neroued/ninfer（2026-09 达 2k stars），模型 neroued/Qwen3.8-27B-nvfp4-NInfer 约 20 GB 为第三方量化 | 原帖自述 + README 转述 | 社区实测 |
| A54 | ⚠️ 转述冲突修正：thenextgentechinsider 写 llama.cpp「q5_1 KV」是错的，原帖表格为 **q8_0**。引引擎配置一律回原帖核对。另 SGLang 5090 NVFP4 实测 prose 144 / 代码 256 tok/s（社区口径） | llamaperf 汇总 + 原帖 | 我核对 |

**llama.cpp 版本动态（L0，2026-09-25 本机核验）**：b11095（0.4.1-dev）的 --spec-type
候选已扩到五种：draft-mtp / draft-eagle3 / draft-dflash / draft-dspark / ngram 系列。
DFlash2 +20% 生成但 -38% 上下文（llamaperf 转述）。**A4 的 R9700 素材已被 #14 消耗大半，
#15（双 R9700 专篇）再写会重复，建议改角度或放弃**；#11/#13 锚点仍完整。

### reasoning_effort 与思考 token 的显存账（2026-09-28 核验，选题 #17 已写）

- **官方三档**：`reasoning_effort` 只有 low / medium / xhigh，**默认 xhigh**（模型卡原文，2026-09-28 hf-mirror 现读）；llama.cpp b11095 的 `--reasoning-effort` 还接受 minimal~max，比文档更细（L0）
- **preserve_thinking 默认开**：官方原文「retains thinking blocks from all historical messages」→ 多轮 agent 里历史思考全部留在上下文累积 KV；`--no-reasoning-preserve`（llama.cpp）对应官方 preserve_thinking=False
- **Willison 实测（2026-08-16，M5 Max 128GB + DGX Spark，LM Studio Q4_K_M 17GB，262K ctx，单流无 MTP）**：xhigh 鹈鹕 21 min / 22,276 思考 token / 3,223 输出；关思考 137 s / 3,715 输出；LM Studio 默认 8,192 上下文被思考吃满；MTP（llama-server draft-mtp）比 LM Studio 默认快约 72%；15-30 tok/s 区间
- **两种口径（我换算）**：25,499÷1,260s=20.2 tok/s（解码）vs 3,223÷1,260s=2.6 tok/s（有效输出），差 7.8 倍——思考 token 也算生成 token，速度数字必须标「思考开没开」
- **官方平衡 Tip（引用防一边倒）**：多轮 agent 调低思考不一定省总时间（每轮快了但失败重试更多）；Willison bbox 测试开思考才框得准
- **74K→79K 演进**：#1 算 74K 用的是旧文件 16.69 GiB；unsloth 08-20 替换后 16.35 GiB → 今天重算 81,100 token=79K。引用旧文章口径时注意文件版本

新增锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A60 | 单轮重度 xhigh（鹈鹕口径）= 25,499 token；KV 成本 fp16 1.56 GiB（思考 1.36）/ q8_0 0.83 / q4_0 0.39；24G UD-Q4_K_XL 装 3/6/10 轮；16G UD-Q3_K_XL fp16 只装 0.7 轮（17,367 token），q4_0 2.4 轮 | vram_calc 桌面口径 + 64 KiB/token（A21） | 我算（2026-09-28） |
| A61 | 16G 卡权重加一档到 UD-IQ4_XS（13.27 GiB），KV q4_0 上限只剩 1,747 token、fp16 只剩 491——「KV 精度是开不开得起 xhigh 的主要矛盾」 | vram_calc，扣 1 GiB 预留 + 1.7 开销 | 我算（2026-09-28） |
| A62 | llama.cpp b11095 reasoning 全家桶：`--reasoning-effort`（minimal/low/medium/high/xhigh/max，默认 default 跟模板）、`--reasoning-budget N`（-1 不限/0 立即结束/N 预算）、`--reasoning-preserve/--no-reasoning-preserve` | 本机 --help 核验 | 我核对（L0，2026-09-28） |

### CPU offload 的税（2026-09-29 核验，选题 #13 已写）

- **官方 llama-bench 扫层表是本话题的权威锚点**（llama 7B mostly Q4_0，3.56 GiB，CUDA，tg128）：
  ngl 10/20/30/31/32/33/34/35 = 13.45 / 21.36 / 40.04 / 48.19 / 54.78 / 60.62 / 71.76 / **131.66** tok/s；
  pp512 同步给 373→2400。34→35 一步 tg 差 6.3 ms（+83%），30→34 平均每层 2.8 ms → **CPU 侧等效吞吐约 39 GB/s**（我换算）；prefill 一步差 2.7 倍，agent 场景伤害更大
- **GGUF 头解析（L1，可复用技法）**：HTTP Range 只读量化文件前 16 MB，解析张量表即可拿到每层真实字节。UD-Q4_K_XL 实测 866 张量、总体积与文件大小逐字节一致：**output.weight 994.6 MiB = 4.3 倍平均层（231.7 MiB）**、token_embd 682.0 MiB（两者合计占全模型 10%，不随 -ngl 走）、64 主层 180.8~334.7 MiB、MTP 层 blk.64 全层 334.8 MiB（⚠️ 2026-10-10 复核更正：本行早先写的「MTP nextn 块 41.1 MiB」只是其中 nextn.eh_proj 一张张量，blk.64 还带自己的一套 attn/ffn，见下文 MTP 小节）。脚本在当次运行 tmp/offload/parse_gguf.py
- **llama.cpp 新默认值（L0，b11095 本机核验）**：`-ngl` 默认 **auto**、`--fit` 默认 **on**（fit-target 1024 MiB / fit-ctx 下限 4096）——显存不够时静默降层砍上下文而非报错；`--fit-target` 有未修回归（issue #27171，2026-08-16，修复 PR #27207 未合）；`llama-fit-params -m ... -c N` 可预演它替你做的决定。**稠密模型推荐一律显式写死 -ngl 与 -c**
- **offload 税模型（我算）**：每 token 时间 ≈ GPU 侧 + f×W/B_cpu；27B 每层 231.7 MiB 按 39 GB/s ≈ 6 ms/层；16G 卡 UD-Q4_K_XL 差 3.61 GiB ≈ 16 层 ≈ +96 ms/token → 全上卡 25 ms 基准下速度约 1/5
- **MoE 对照**：DeepSeek V4 Flash 3090 + 128GB DDR5，UD-IQ3_S，`--n-cpu-moe 39`，gpu-layers 44，12.5 tok/s——专家卸载是 MoE 合法操作，dense 丢层不是

新增数据锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A63 | 少一层 131.66→71.76 tok/s（-46%，时间 +83%）；prefill 881→2400（2.7 倍） | llama 7B mostly Q4_0 / CUDA / tg128+pp512 | llama-bench README 官方原表（2026-09-29 raw 拉取核对） |
| A64 | UD-Q4_K_XL 张量构成：输出头 994.6 MiB / 词嵌入 682.0 / 平均层 231.7（180.8~334.7）/ nextn 41.1 | 我用 Range 请求解析 GGUF 头，总体积逐字节吻合 | 我核对（L1） |
| A65 | RX 9070 XT 16G：UD-Q3_K_XL + 64K + q4_0 KV + MTP n=2 + b10640，全上卡 **48.78** tok/s（acceptance 75.3%），丢层给 CPU 后约 **11**（-77%）；21K prompt PP 795 / TG 39 | ROCm/WSL2 | roksblog.de（2026-08-26 更新） |
| A66 | 8G/12G/16G/24G 全上卡最大档（32K q4_0，桌面口径）：无 / UD-IQ2_XXS 6.77 / UD-Q3_K_XL 12.24 / Q6_K 20.47；UD-Q4_K_XL 在 16G 差 3.61 GiB ≈ 16 层 | vram_calc | 我算（2026-09-29） |

### MTP 投机解码（2026-10-10 核验，选题 #8 已写，#9 折入）

**核心事实：MTP 不是白捡，它花的是长上下文余量。** 草稿头有两种形态，显存差 4 倍：

- **独立草稿文件**（llama.cpp `-md` / `--spec-type draft-mtp`）：unsloth `MTP/mtp-Qwen3.8-27B-Q4_0.gguf` = **1,369,590,656 B = 1.2756 GiB**（2026-10-10 我读 HF API + Range 解析头部，张量总体积 1,358,645,248 B 与文件字节数差 0）。**18 张量里 80.4% 是重复的词嵌入 521.00 MiB + 输出头 521.00 MiB（都被压到 Q3_K）**，真正的草稿层 blk.64 只有 253.69 MiB、其中 nextn.eh_proj 28.12 MiB。原因：草稿头被当独立模型加载，必须自带 token_embd/output.weight，无法复用主模型那两份（主文件里是 682.03 / 994.63 MiB）
- **内嵌在主量化文件**：UD-Q4_K_XL 头解析 `block_count=65`、`nextn_predict_layers=1`，**blk.64 全层 334.8 MiB**（Q6_K attn/ffn + Q8_0 k/v + nextn.eh_proj 41.02 MiB）。unsloth ≤8.37GB 的小量化把头摘了，那种要按独立口径算
- **L0（b11095）**：`--spec-type` 默认 **none**、候选十种（draft-mtp / draft-eagle3 / draft-dflash / draft-dspark / draft-simple / ngram 系四种，逗号分隔可组合）；`--spec-draft-n-max` 默认 **3**；`-ctkd/-ctvd` 草稿 KV 单独设，默认 f16；`--spec-draft-hf` 可直接从 HF 拉草稿；**老参数 `--draft-n/--draft-max` 已移除**（--help 明说改用 --spec-draft-n-max）
- **版本门槛**：b10502 之前没有 draft-mtp（bowmanslayer 模型卡）；社区实测集中 b11095~b11235；llama-completion 不接受 -md

新增数据锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A67 | **24G 卡 MTP 显存账（我算）**：UD-Q4_K_XL + 8K/fp16，关 18.55 GiB → 内嵌头 n=1 19.23（+0.68）→ 独立头 n=3 20.48（+1.93）；余量 4.45→3.77→2.52 | vram_calc.py `--mtp off/embed/standalone`，扣 1 GiB 预留 + 1.7 开销 | 我算（2026-10-10） |
| A68 | **MTP 吃掉的是上下文上限（我算）**：24G fp16 KV 79K→48K（差 3 万 token）、q4_0 KV 256K 跑满→172K；16G IQ3_XXS q4_0 KV 177K→内嵌 122K→独立 68K；16G Q3_K_XL 60K→内嵌 4.8K→独立放不下（**这就是 16G 用户必须 IQ3_XXS 的原因**） | vram_calc --max-ctx | 我算 |
| A69 | **两个实测点夹住我的估算**：4090 24G + llama.cpp b11200 + 独立草稿文件 17.0→20.0 GiB（+3.0，差出的 1.4 GiB 是草稿模型自己的 CUDA 上下文与验证缓冲，无人公布拆解，别编解释）；Ollama 0.34.4 内置草稿头只 +1.1 GiB。64K+MTP 起不来报 `failed to create MTP context`，正好落在我算的 48K/79K 之间 | RTX 4090 24G，UD-Q4_K_XL 8K/f16 | computingforgeeks（2026-09） |
| A70 | **同一接受率、三后端正负翻转**：3090 Q4_K_M 单流 512t greedy，CUDA 41.2→n=1 56.1（+36%，接受 75%）→n=2 54.6→n=3 48.6→n=4 45.1；同卡 Vulkan 39.1→40.4（+3%）/33.7/28.3；M1 Max 64G Metal 11.17→9.96（-11%）/8.80（-21%）；接受率都是 75-77%，差在 batched verification 成本 | 同一份文件、同一提示 | bowmanslayer 模型卡（我读原文） |
| A71 | 深度阶梯的每步 token 数 =(1-a^(n+1))/(1-a)（我算）：3090 组峰值在 n=2（1.75/2.03/1.88/1.68），32G 卡另一组峰值恰在 n=3（1.86/2.35/2.43/2.27/2.04）——最优深度没有统一答案 | 接受率取自 A70 与 32G 卡实测 | 我换算 |
| A72 | 16G 现成组合：5060 Ti + UD-IQ3_XXS + 98K ctx + q4_0 KV + n=3，4K 提示 63.89 / 32K 45.48 / 64K 39.06 tok/s（llama.cpp 版本未标）；作者警告 `--spec-default` 走的是 ngram-mod 预设不是 MTP，且 ngram-mod 只有 +1.7% | RTX 5060 Ti 16G，单流 | njannasch.dev（2026-08-15） |
| A73 | 真实负载（98 个 agent 编码请求）：RX 7900 XTX 24G + IQ4_XS 17.1 GiB（MTP 头 Q8_0 内嵌）+ 262K ctx + q4_1 KV + n=2 + b11235 Vulkan：65-131K 窗解码中位 41.2 t/s、131-171K 36.0、接受率中位 85%、VRAM 24.2/24.6 GB——**MTP 和长上下文可以同时要，前提是 KV 压低 + 头内嵌 + 视觉扔 CPU** | 服务端计时，非合成 bench | prismix 存档（u/W61k3r，2026-10-02） |
| A74 | vLLM 0.30.0 + NVFP4 + 262K（96G Blackwell）：单用户 60.8→114.3（+88%，接受 54%），**16 用户 711→707（增益归零）**；MTP 始终吃 KV 池（1,012,444→904,129 token） | vllm bench serve | computingforgeeks |
| A75 | 边界陷阱：98K+q8_0+MTP 启动成功（23.5 GiB）但首个请求 CUDA OOM——「启动成功」不等于「能服务」 | 24G 4090 | computingforgeeks |

### 视觉开销素材（2026-09-27 核验，选题 #19 已写）


**投影器（mmproj）三份文件（L1，HF API 字节数现读）**：unsloth mmproj-F16
927,607,488 B = **0.864 GiB**（页面十进制 0.93 GB）、mmproj-BF16 0.867 GiB；
ggml-org/Qwen3.8-27B-GGUF 官方包另有 **Q8_0 投影器 629,247,008 B = 0.586 GiB**
（页面 0.63 GB），比 F16 省约 1/3。投影器一份通吃所有量化档；不加 --mmproj
模型静默忽略图片。vram_calc.py 已支持 `--vision`（vision_gib 0.86）。

新增锚点：

| # | 数据 | 口径 | 来源 |
|---|------|------|------|
| A55 | **16G 卡带视觉判定**：UD-Q3_K_XL + q8_0 KV，不带投影器上限 32,690 tokens，带后 6,168（一次加载丢 2.6 万 token）；24G UD-Q4_K_XL：fp16 79K→65K、q8_0 149K→123K、q4_0 256K→233K | vram_calc --vision，桌面口径 | 我算（2026-09-27） |
| A56 | **每图 KV 成本 = 图像 token 数 × 每 token KV**（64/34/16 KiB @fp16/q8_0/q4_0）；1024 token @q8_0 = 35.65 十进制 MB 与 smeltcore 的 35 MB 互证；去投影器省 0.864 GiB ≈ 26,570 q8_0 token 与其 26,600 互证 | 16G 卡位 | 我算 + smeltcore |
| A57 | **无上限翻车**：动态分辨率一张图可膨胀到 vision slot 35,679 token（fp16 口径 2.18 GiB，q4_0 0.54 GiB），主通道 30,432 合计 66,111 击穿 66K shared-KV，报 Context size exceeded 非 OOM；设 --image-max-tokens 4096 后稳定 4,042-4,084；主请求视觉并发 decode 19.7-20.3 tok/s | 5060 Ti 16G，llama.cpp b10435，第三方 NVFP4 Q5K，q4_0 KV，2 并发 | QQZ2026 模型卡（2026-08-16） |
| A58 | 视觉塔耐量化：哥特体手写书法逐档转录，AD-IQ3_S 起全部精确（含换行）；编码图片时 find_slot non-consecutive position 与 unused blk.64 警告均为预期行为 | AtomicChat 自测 | AtomicChat 模型卡 |
| A59 | 投影器常驻约 0.9 GB（4090 Q3_K_XL+mmproj 32k 共占 15.9 GB），纯文本不触发编码器零速度损失；4090 Q4_K_M 文字 38→带图约 25 tok/s（引擎版本未标，口径不全） | 4090 24G | CSDN Unleashed 帖 + juejin |

其他要点：--image-min-tokens 1024 不可省（llama.cpp clip.cpp 警告 Qwen-VL 家族
低于 1024 图像 token grounding 不可靠）；16G 卡可 --no-mmproj-offload 把视觉
编码器留 CPU；kartit M4 Pro 喂图 wired 92%→94%（一次性开销 <2% 预算，见 A22）。
HF cdn-thumbnails.hf-mirror.com 社交缩略图本次全部返回 9 字节坏文件，
官方图改用 qianwen-res.oss-accelerate.aliyuncs.com（模型卡 README 内链）。

### 其他 Qwen 型号（用于对比与降级）

- `Qwen3.6-27B`、`Qwen3.6-35B-A3B`（35B 总/3B 激活）、`Qwen3.5` 全系
  （397B-A17B / 122B-A10B / 35B-A3B / 27B / 9B / 4B / 2B / 0.8B）均 Apache 2.0
- `Qwen3-Coder-Next` 80B/3B 激活，SWE-Bench Verified 70.6%
- 老牌本地甜点：`Qwen3-30B-A3B`（30B/3B 激活）、`Qwen3-32B`

### ⚠️ 两个必须避开的坑

1. **第三方抢注仓库**：Hugging Face 上存在名字像官方的第三方仓库。例如
   `empero-ai/Qwen3.8-4B` 是基于 `Qwen/Qwen3.5-4B` 的第三方蒸馏/finetune，
   **不是 Qwen 官方发布的 4B**。下载前必须确认组织名是 `Qwen`。
   官方发布前还出现过抢注占位仓库，至今仍有残留（yottalabs 提到过）。
2. **改卡不是官方型号**：`RTX 4090 48G`、`2080Ti 22G` 都是改装卡，官方
   4090 是 24GB。引用这类硬件数据时必须标注，否则读者买不到。

## 二、实测数据锚点（写稿直接引用，务必带来源与口径）

每条都标了**能不能当"实测"写**——本机无 GPU（见能力边界表），
除标注"本机可复现"外，其余一律写成「社区实测 + 来源 + 硬件」。

| # | 数据 | 口径 | 来源 | 可写性 |
|---|------|------|------|--------|
| A1 | **105 tok/s** | Qwen3.8-27B，**双 RTX 3090**，vLLM 批处理 | jdon 汇总 | 社区实测 |
| A2 | 单 3090：llama.cpp Q4_K_M **31 tok/s** → 开 `--spec-type draft-mtp` **41.3 tok/s**（+33%） | 单卡单流，无需重下模型 | jdon | 社区实测 |
| A3 | 单 3090：vLLM 批处理 **417 tok/s** / 单用户 **82 tok/s** | 同卡同模型，仅引擎与并发不同 | jdon | 社区实测 |
| A4 | 双 R9700：llama.cpp Q8_0 默认 **19.2** → gfx1201+tensor split **29.7** → vLLM+MXFP4 **184.9** tok/s；prefill 590 → 1458 → **3948** | 同模型同硬件，只换软件配置 | alexkmiller.com（2026-09-07） | 社区实测，**最适合做"软件比硬件重要"的选题** |
| A5 | NInfer vs llama.cpp @RTX 5090：1K **158 vs 114**（1.4x）；128K **202 vs 72**（2.8x）；prefill **7265**（4.7x）；TTFT@128K **33.6s vs 85.9s**；MTP3 接受率 **76%**；质量差异 p 0.69-1.0 不显著 | 仅 Blackwell 单卡优化 | thenextgentechinsider | 社区实测 |
| A6 | 4090 48G（**改卡**）：llama.cpp Ridge-3.7bpw 短 ctx 单流 **41.5**，MTP 上限 **98.4**；vLLM FP8 **32.6**／双流 **51.2**；**100K+ 掉到 1.8-3.2 tok/s** 且崩 1 次（`chunk_gated_delta_rule_fwd` CUDA assert） | vLLM **0.19.1** 的 GDN/fla Triton kernel 在 Ada(sm89) 上的病理；同族 0.26.1rc1 在 Blackwell 192K 有 ~70 tok/s | xujun.org 四卡横评 | 社区实测，**版本病理类选题首选** |
| A7 | MTP 草稿深度扫参（5090 mobile）：n=2 整体 50.9（代码 56.4／散文 42.5）；n=3 48.3（59.4／37.9）；n=4 47.3（60.2／33.4） | 建议日常 n=2，纯代码 n=3 | jdon | 社区实测 |
| A8 | KV cache 量化：不开，24GB 3090 上上下文超 **90K 就 OOM**；开 q4_0 后 262K 能塞进去 | 权重约 17GB 占掉大部分 | jdon | 社区实测 |
| A9 | ~~量化质量阶梯无断崖~~ **⚠️ 2026-09-24 修正**：2.9 个百分点出自 @witcheer 单张 5090 的七档**短提示**横评，他自己测长文埋点就翻了车（Q6_K 埋点 45 找回 45，UD-IQ3_XXS 只找回 33）；另外四波独立实测（superalesha/Marie/Migdał/d4nnyy）都证明断崖在 2bit，见新增小节「量化质量阶梯」 | witcheer speed page（vramcalculator 汇总） | 社区实测，**原表述已废弃，别再当"无断崖"证据用** |
| A10 | Q4_K_S 实测总 VRAM：4K/8K **18G**、16K **19G**、32K **20G**、64K **22G**、128K **26G**、256K **34G**（来源标 **GB**，口径存疑） | 未开 KV 量化 | acecloud | 实测，用作 `vram_calc.py` 校准基准 |
| A11 | 显存门槛直答：「RTX 5070 能跑吗」→「**不行，至少需要 24GB**」 | 官方/作者问答 | jdon | 社区实测 |
| A12 | 16GB 显卡建议：`IQ4_XS` 15.7GB 或 `IQ3_XXS` 13.8GB（**RAM+VRAM 合计**口径） | 非纯 VRAM | jdon | 社区实测 |
| A13 | 功耗账：双 3090 满载 **700W**（350W×2），一天 10 小时约 **7 度电** ≈ 5-7 元/天 ≈ **150-200 元/月** | 中国平均电价 | jdon | 社区估算 |
| A14 | 默认 `reasoning_effort=xhigh` 的坑：有人到 **36K+ token 还没输出一行代码** | 官方卡承认默认 xhigh | jdon、官方文档 | 可引用 |
| A15 | 视觉投影器约 **0.86 GiB**（用图像输入时才加载） | localaimaster 读 GGUF 仓库 | localaimaster | 可引用 |
| A16 | **16GB 卡单卡实测**：RTX 5060 Ti 16G + llama.cpp **b10573**（容器）+ UD-IQ4_XS 13.27 GiB + 64K + KV **q4_0**，显存 **15769/16311 MiB**，解码 **24.9 tok/s**、5K prompt 下 PP 888 / 解码 21.9 | paulsprogrammingnotes.com（2026-08-23） | 社区实测，**16GB 单卡最硬的一条** |
| A17 | **16GB 卡 73K 上下文**：RTX 5060 Ti 16G（Debian 无桌面，fit-target 128 MiB）+ UD-Q3_K_XL + **73,728** ctx + KV q4_1（草稿 q5_1）+ MTP n=2，一个周末跑通 100 万+ token 的 agent 编码 | r/LocalLLaMA（经 bittide.aicompass.dev 转述，2026-08-17） | 社区实测，未给 tok/s |
| A18 | **16GB 卡 100K + 50 tok/s**：RTX 4070 Ti SUPER 16G + **beellama.cpp**（fork）+ jrell 定制 IQ4_XS "Smaller" + **100,000** ctx + KV kvarn5/kvarn4 + kv-tail 1024 + MTP n=2，**47 到 50 tok/s**，显存 15.93 GiB（剩 70 MiB） | r/LocalLLaMA u/qaf23（prismix.dev 存档，2026-08-29） | 社区实测，量化是第三方定制件 |
| A19 | **16GB 卡 140K 上下文**：RTX 5060 Ti 16G eGPU（雷电 4）+ Win11 + UD-IQ3_XXS + KV **q5_1** + `GGML_CUDA_FA_ALL_QUANTS=ON`，**140K+** ctx；prefill 从 UD-Q3_K_XL 的 700 到 800 tok/s 掉到约 **400 tok/s** | r/LocalLLaMA（经 thenextgentechinsider 转述，2026-08-30） | 社区实测，二手转述 |
| A20 | **量化文件大小已经变过一轮**：unsloth 仓库 2026-08-20 替换了部分动态量化文件。8/18 快照（localaimaster 表）UD-IQ3_XXS 11.09 GiB，现仓库实测 **10.18 GiB**；8/18 的 UD-Q3_K_XL 12.52，现为 **12.24**。二手显存表不可信，要读 HF API 字节数 | HF API 字节数（2026-09-18 我读的） | 我核对 |
| A21 | KV 每 token 成本与架构：f16 **64 KiB/token**（16 个全注意力层 × 1024 维 × 2 字节 × K 和 V），q8_0 32 KiB，q4_0 16 KiB。第三方仓库 bowmanslayer 独立给出同一数字（4 KV 头 × 256 维），与 `vram_calc.py` 按 8 KV 头 × 128 维算的**完全一致**（乘积相同） | bowmanslayer GGUF 卡 + vram_calc.py | 我核对 + 社区口径互证 |

**本机可复现的实测（L1/L2/L4）**：

- `vram_calc.py` 的全部输出（显存账、上界判定）—— 这是本栏目独有的、可复现的硬数据
- 量化文件真实大小与哈希（下载后实测，注意下到 D 盘）
- CPU 跑 4B 以下小模型的 tok/s 与内存峰值（llama.cpp CPU 模式）

## 三、首批选题（21 个，可直接开工）

**进度（以 `vault/local-deploy-log.md` 台账为准）**：已写 1 / 2 / 3 / 4 / 5 / 6 / 8（含 9，MTP 与深度扫参合并成一篇）/ 12 / 13 / 14 / 17 / 18 / 19 / 20。
剩余：#11（KV 量化，与 #1/#14 重叠多，需换角度）、#16（电费账）、#21（抢注仓库）；
#7、#10 建议放弃（#10 的版本病理已由 #18 消耗）；#15 建议改角度或放弃（A4 素材已被 #14 用掉大半）。

价值排序说明：**门槛判定类**搜索需求最大；**口径纠错类**差异化最高；
**踩坑类**可信度最高。同一轴不连写两天。

### 门槛判定类

| # | 标题方向 | 角度 | 数据锚点 |
|---|---------|------|---------|
| 1 | 24GB 卡跑 Qwen3.8 27B，真实边界是 74K 不是 262K | 用计算器把权重+KV+开销三层账算清，证明"原生 262K"在消费卡上是纸面参数 | `vram_calc.py --sweep`；A8、A10 |
| 2 | 16GB 显存跑 27B 的三种活法，最后一种我不推荐 | Q3_K_XL / IQ3_XXS / IQ4_XS 三条路各自的上下文上限与速度代价 | 文件大小 12.24、10.18、13.27（2026-09-18 重核）；计算器上限；A16 到 A19 |
| 3 | 12GB 和 8GB 就别碰 27B 了，换这两个模型 | 算给读者看：最小 GGUF 8.4 GiB 装不下，附替代模型清单 | A11；清单：Qwen3-30B-A3B 等 |
| 4 | Mac 统一内存跑 27B，24GB 版为什么不够 | 标称统一内存 ≠ 可用，macOS 会先占走一块 | A10 口径；Ollama mlx 18GB 版 |
| 5 | 2.4T 的 Qwen3.8 到底要什么机器 | 4.89TB 权重 → 必须 NVFP4 + 8 卡节点；**顺带纠 license 的错** | 事实底稿 2.4T-A95B |

### 口径纠错类（栏目差异化核心）

| # | 标题方向 | 角度 | 数据锚点 |
|---|---------|------|---------|
| 6 | 同一块 3090 上的四个数字，41 82 105 417 差在哪 | 把四个互相矛盾的 tok/s 拆成同一口径，讲清"脱离配置谈速度没意义" | A1、A2、A3 |
| 7 | 那个 105 tok/s 是怎么来的 | 双卡 + 批处理的数字被当成单卡单流传播，追一遍原始口径 | A1 |
| 8 | 开一个参数白捡 33%，Qwen3.8 内置的 MTP 怎么开 | `--spec-type draft-mtp` 不用重下模型、不用改格式 | A2 |
| 9 | MTP 草稿开多深最划算 | n=2/3/4 扫参，代码比散文快 30% 的原因 | A7 |
| 10 | vLLM 不总是更快，100K 上下文掉到 1.8 tok/s | 引擎版本病理，升级建议；教读者别盲信"vLLM 最快" | A6 |

### 优化技巧类

| # | 标题方向 | 角度 | 数据锚点 |
|---|---------|------|---------|
| 11 | KV cache 量化，不开它 90K 就 OOM | 三种 KV 精度下的显存对比 + 精度代价讨论 | A8；计算器 KV 对比 |
| 12 | 从 Q8 砍到 2bit，质量到底损失多少 | 2.9 个百分点、92.7%、无断崖——量化没那么可怕 | A9 |
| 13 | CPU offload 的代价，什么时候是自欺欺人 | 速度掉一个量级的具体边界；16GB 卡的现实处境 | A12；能力边界表 |
| 14 | 本地推理引擎横评，llama.cpp vLLM SGLang NInfer 怎么选 | 按场景给决策表，不按"谁最快"排 | A4、A5、A6 |
| 15 | 双 R9700 从 19 到 185 tok/s，一行硬件都没换 | 软件配置的价值，最佳"别急着买卡"案例 | A4 |
| 16 | 本地部署的电费账 | 700W、7 度电、150-200 元/月，对比 API 成本 | A13 |

### 参数与陷阱类

| # | 标题方向 | 角度 | 数据锚点 |
|---|---------|------|---------|
| 17 | 默认参数让模型想 36K token 不写代码 | `reasoning_effort` 调参实战 | A14 |
| 18 | 引擎版本比模型版本更要命 | 同一引擎不同小版本性能差一个数量级 | A6 |
| 19 | 视觉能力要花多少显存 | 0.86 GiB 投影器 + 视觉编码器的隐性成本 | A15 |
| 20 | 从零跑通一个 4B 本地模型（没有显卡也能跑） | CPU 路线实测 + 适合谁；**注意确认官方仓库** | 事实底稿「抢注仓库」；本机可做 L2 |
| 21 | 下载前先确认是不是官方仓库 | 抢注/仿冒仓库案例，给核验清单 | 事实底稿「两个必须避开的坑」 |

## 四、台账格式

写在**工作区** `vault/local-deploy-log.md`，不放技能目录：

```markdown
| 日期 | 选题# | 标题 | run_id | 状态 |
|------|-------|------|--------|------|
| 2026-09-17 | 1 | 24GB 卡跑 Qwen3.8 27B 的真实边界 | 20260917-... | 已推送 |
```

状态取值：`已推送` / `草稿未推` / `放弃(原因)`。
选题用掉后在上面表格里保留记录，**不要删行**——台账是唯一的去重依据。
