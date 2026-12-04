#!/usr/bin/env python3
"""本地部署显存账计算器 (vram_calc)

给「本地部署专栏」用的硬核算账工具：把一篇部署文章最需要的三个数字算准：

  1. 权重占多少
  2. KV cache 占多少（随上下文线性增长，是 OOM 的主因）
  3. 目标卡到底能撑多长上下文

设计要点（与市面上多数"显存表"的区别）：

  - **混合注意力按真实的 full-attention 层数算 KV**。Qwen3.8-27B 是
    16 x (3 x Gated DeltaNet + 1 x Gated Attention)，只有 1/4 的块需要
    全量 KV cache。按 64 层 dense 去算会把 KV 高估 4 倍，直接劝退所有
    24GB 用户。这是本脚本存在的最大理由。
  - 权重优先用**实测文件大小**（来源可查），拿不到才用 bpw 估算并标 est。
  - 单独列出**运行时开销**与**视觉投影器**，因为实测总占用总比"权重+KV"
    高 1.5-2 GiB，不列出来就又算不准。

用法：

  # 单点判定：24GB 卡 + Q4 + 128K + FP16 KV 放得下吗
  python vram_calc.py -m qwen3.8-27b -q UD-Q4_K_XL -c 131072 --kv fp16 -g 24

  # 上下文扫描，出一张文章可用的表
  python vram_calc.py -m qwen3.8-27b -q UD-Q4_K_XL --sweep -g 24 --kv fp16
  python vram_calc.py -m qwen3.8-27b -q UD-Q4_K_XL --sweep -g 24 --kv q4_0

  # 反查：24GB 卡在这个量化下最大能开多长上下文
  python vram_calc.py -m qwen3.8-27b -q UD-Q4_K_XL -g 24 --max-ctx

  # Apple Silicon：统一内存不是全给 GPU 的。--unified 走 Metal 工作集口径
  python vram_calc.py -m qwen3.8-27b -q MLX-4bit --unified 24 --sweep --kv q4_0
  python vram_calc.py -m qwen3.8-27b -q MLX-4bit --unified 24 --kv q4_0 --max-ctx
  # 统一内存阶梯表：各档 Mac 能跑什么量化、上下文上限
  python vram_calc.py -m qwen3.8-27b --mac-ladder

  # 对照社区实测校准（验证公式没算错）
  python vram_calc.py --calibrate

  python vram_calc.py --list
"""

from __future__ import annotations

import argparse
import json
import sys

GIB = 1024 ** 3

# ---------------------------------------------------------------------------
# 模型架构预设
# ---------------------------------------------------------------------------
# 参数来源见 PRESETS_NOTE。full_attn_layers 是**需要全量 KV cache 的层数**，
# 混合注意力模型（Gated DeltaNet / 线性注意力 + 全注意力混排）只有一部分层
# 会随上下文线性增长 KV，其余层用有界递归状态，不随 token 数增长。
MODELS: dict[str, dict] = {
    "qwen3.8-27b": {
        "display": "Qwen3.8-27B",
        "params_b": 28.0,
        "layers": 64,
        "full_attn_layers": 16,  # 16 组 x (3 GatedDeltaNet + 1 GatedAttention)
        "hidden": 5120,
        "heads": 32,
        "kv_heads": 8,
        # head_dim 由实测显存数据反推校准得到，不是从二手架构表抄的。
        # 来源给的 "32 heads x hidden 5120" 会推出 head_dim=160，用 160 拟合
        # 同一组实测数据偏差跨度达 5 GiB；用 128 偏差跨度只有 1 GiB。
        # 结论：来源的 heads 数或 hidden 至少有一个是错的。跑 --calibrate 可复现。
        "head_dim": 128,
        "native_ctx": 262144,
        "yarn_ctx": 1010000,
        "vision_gib": 0.86,  # 图像输入时额外加载的视觉投影器
        "license": "Apache-2.0",
        "note": "稠密 28B，原生多模态（图/视频输入），混合思考默认开启",
    },
    "qwen3.8-2.4t-a95b": {
        "display": "Qwen3.8-2.4T-A95B",
        "params_b": 2446.18,  # HF API safetensors.parameters.total = 2,446,182,725,504
        "active_params_b": 95.0,
        "layers": 92,
        # 官方 config.json 已核（2026-09-21）：num_hidden_layers=92,
        # full_attention_interval=4 → 23 个 full_attention 层，不再是估算
        "full_attn_layers": 23,
        "hidden": 8192,
        "heads": 64,
        "kv_heads": 4,   # 官方 config.json：num_key_value_heads=4
        "head_dim": 256,  # 官方 config.json：head_dim=256
        "native_ctx": 262144,
        "yarn_ctx": 1010000,
        "vision_gib": 0.0,  # 官方模型卡：text-only，多模态只在托管版 Qwen3.8-Max
        "license": "Qwen3.8-Max License（自定义，非 Apache）",
        "note": "MoE 512 专家/每步 10 路由+1 共享，强制思考不可关。"
                "KV 每 token 92 KiB(FP16)，只有 27B 的 1.44 倍——"
                "混合注意力让 KV 成本与模型规模几乎脱钩",
    },
    "qwen3.5-4b": {
        "display": "Qwen3.5-4B",
        "params_b": 4.2,
        "layers": 32,
        "full_attn_layers": 8,
        "hidden": 2560,
        "heads": 16,
        "kv_heads": 4,
        "head_dim": 256,
        "native_ctx": 262144,
        "vision_gib": 0.63,  # 图像输入时额外加载的视觉投影器
        "license": "Apache-2.0",
        "note": "官方 Qwen3.5 小模型（2026-03 发布）。⚠️ 官方 Qwen3.8 家族"
                "没有 4B，只有 27B/2.4T/Flash-Next；网上搜到的 Qwen3.8-4B "
                "全是第三方抢注或仿冒。8GB 卡的正解",
    },
    "qwen3.5-9b": {
        "display": "Qwen3.5-9B",
        "params_b": 9.0,
        "layers": 32,
        "full_attn_layers": 8,
        "hidden": 4096,
        "heads": 16,
        "kv_heads": 4,
        "head_dim": 256,
        "native_ctx": 262144,
        "vision_gib": 0.86,
        "license": "Apache-2.0",
        "note": "官方 Qwen3.5 中档（2026-03 发布），原生多模态。"
                "12GB 卡的正解",
    },
    "qwen3.5-2b": {
        "display": "Qwen3.5-2B",
        "params_b": 1.9,   # GGUF 字典 1.88B（llama.cpp b11095 实读）
        "layers": 24,
        "full_attn_layers": 6,  # config.json full_attention_interval=4 → 24/4
        "hidden": 2048,
        "heads": 8,
        "kv_heads": 2,     # 官方 config.json：num_key_value_heads=2
        "head_dim": 256,
        "native_ctx": 262144,
        "vision_gib": 0.4,  # 同家族视觉投影器量级，粗估
        "license": "Apache-2.0",
        "note": "官方 Qwen3.5 入门档（2026-03 发布），原生多模态。"
                "KV 每 token 12 KiB(FP16)。没有独显的机器上的实用上限",
    },
    "qwen3.5-0.8b": {
        "display": "Qwen3.5-0.8B",
        "params_b": 0.75,  # GGUF 字典 752M（llama.cpp b11095 实读）
        "layers": 24,
        "full_attn_layers": 6,
        "hidden": 1024,
        "heads": 8,
        "kv_heads": 2,
        "head_dim": 256,
        "native_ctx": 262144,
        "vision_gib": 0.4,
        "license": "Apache-2.0",
        "note": "官方 Qwen3.5 最小档（2026-03 发布）。KV 每 token 12 KiB(FP16)。"
                "CPU-only 机器上唯一有「流畅」体感的档位",
    },
    "qwen3.6-27b": {
        "display": "Qwen3.6-27B",
        "params_b": 27.0,
        "layers": 64,
        "full_attn_layers": 64,  # 上代稠密，全层 KV
        "hidden": 5120,
        "heads": 32,
        "kv_heads": 8,
        "head_dim": 128,
        "native_ctx": 262144,
        "vision_gib": 0.0,
        "license": "Apache-2.0",
        "note": "上一代稠密 27B。全层 KV，长上下文比 3.8 更吃显存",
        "estimate": ["layers", "hidden", "heads", "kv_heads"],
    },
    "qwen3.6-35b-a3b": {
        "display": "Qwen3.6-35B-A3B",
        "params_b": 35.0,
        "active_params_b": 3.0,
        "layers": 48,
        "full_attn_layers": 48,
        "hidden": 4096,
        "heads": 32,
        "kv_heads": 4,
        "head_dim": 128,
        "native_ctx": 262144,
        "vision_gib": 0.0,
        "license": "Apache-2.0",
        "note": "MoE 35B/3B 激活，激活量小但权重体积全量加载",
        "estimate": ["layers", "hidden", "heads", "kv_heads"],
    },
    "qwen3-30b-a3b": {
        "display": "Qwen3-30B-A3B",
        "params_b": 30.5,
        "active_params_b": 3.3,
        "layers": 48,
        "full_attn_layers": 48,
        "hidden": 2048,
        "heads": 32,
        "kv_heads": 4,
        "head_dim": 128,
        "native_ctx": 131072,
        "vision_gib": 0.0,
        "license": "Apache-2.0",
        "note": "老牌本地甜点 MoE，消费级显卡友好",
        "estimate": ["layers", "hidden"],
    },
    "qwen3-32b": {
        "display": "Qwen3-32B",
        "params_b": 32.8,
        "layers": 64,
        "full_attn_layers": 64,
        "hidden": 5120,
        "heads": 40,
        "kv_heads": 8,
        "head_dim": 128,
        "native_ctx": 131072,
        "vision_gib": 0.0,
        "license": "Apache-2.0",
        "note": "2025 世代本地甜点稠密模型",
        "estimate": ["layers", "hidden", "heads"],
    },
}

# ---------------------------------------------------------------------------
# 量化预设
# ---------------------------------------------------------------------------
# 两种口径：
#   file_gib —— 实测文件大小（GiB），优先使用，来源见 SOURCES
#   bpw      —— bits per weight 兜底估算（GGUF K-quant 的真实 bpw 高于标称，
#                因为部分张量保留高精度；用 4.5 代表 Q4_K_M 是经验值）
QUANTS: dict[str, dict] = {
    "UD-IQ2_XXS": {"bpw": 2.06, "label": "2bit 动态量化", "quality": "能跑，别指望推理质量"},
    "UD-Q2_K_XL": {"bpw": 2.6, "label": "2bit K 量化"},
    "UD-IQ3_XXS": {"bpw": 3.06, "label": "3bit 动态量化", "quality": "约保留 Q8 的 92.7% 能力"},
    "UD-Q3_K_XL": {"bpw": 3.7, "label": "3bit K 量化", "quality": "16GB 卡的价值之选"},
    "UD-IQ4_XS": {"bpw": 4.07, "label": "4bit 动态量化（Unsloth）"},
    "IQ4_XS": {"bpw": 4.15, "label": "4bit 动态量化（= UD-IQ4_XS 同文件）"},
    "UD-Q4_K_XL": {"bpw": 4.9, "label": "4bit K 量化（Unsloth 动态）", "quality": "24GB 卡的标准答案"},
    "Q4_K_S": {"bpw": 4.4, "label": "4bit K 量化（小）"},
    "Q4_K_M": {"bpw": 4.5, "label": "4bit K 量化（中）", "quality": "社区公认甜点档"},
    "AWQ-INT4": {"bpw": 4.5, "label": "AWQ 4bit（GPU 服务向）"},
    "GPTQ-INT4": {"bpw": 4.5, "label": "GPTQ 4bit"},
    # Intel AutoRound 的 W4A16，vLLM 服务向。⚠️ 落盘体积反而大于 GGUF 的
    # UD-Q4_K_XL（2026-09-23 我读 HF API 字节数：17.414 vs 16.35 GiB）
    "INT4-AutoRound": {"bpw": 5.34, "label": "INT4 AutoRound（Intel 算法，vLLM 单卡 3090 方案在用）"},
    "MXFP4": {"bpw": 4.25, "label": "OCP MX FP4（Blackwell 原生）"},
    "NVFP4": {"bpw": 4.25, "label": "NVIDIA NVFP4（W4A4，服务器量化）"},
    "Q5_K_M": {"bpw": 5.5, "label": "5bit K 量化（中）"},
    "Q6_K": {"bpw": 6.6, "label": "6bit K 量化", "quality": "接近无损"},
    "Q8_0": {"bpw": 8.5, "label": "8bit", "quality": "几乎无损"},
    "FP8": {"bpw": 8.0, "label": "FP8（vLLM/SGLang 官方权重）"},
    "BF16": {"bpw": 16.0, "label": "BF16 全精度"},
    # --- Apple Silicon / MLX 专用（文件大小来自 mlx-community 各仓库，单位 GiB）---
    "MLX-4bit": {"bpw": 4.38, "label": "MLX 4bit affine",
                 "quality": "Mac 上的默认选择"},
    "MLX-mxfp4": {"bpw": 4.15, "label": "MLX MXFP4（OCP 微缩放）",
                  "quality": "比 4bit affine 再小 5%"},
    "MLX-nvfp4": {"bpw": 4.38, "label": "MLX NVFP4"},
    "MLX-oQ4": {"bpw": 4.54, "label": "MLX oQ4（optiq 混合精度）"},
    "MLX-oQ6": {"bpw": 6.36, "label": "MLX oQ6", "quality": "接近无损"},
    "MLX-8bit": {"bpw": 8.05, "label": "MLX 8bit"},
    "MLX-bf16": {"bpw": 14.93, "label": "MLX BF16 全精度（文本塔）"},
    "MLX-MTP-4bit": {"bpw": 0.065, "label": "MLX MTP 草稿头（独立加载）"},
}

# 实测量化文件大小（GiB）。
#
# ⚠️ 2026-09-18 全量重核：直接从 `unsloth/Qwen3.8-27B-GGUF` 的 HF API
#    （`/api/models/...?blobs=true` 拿字节数）重读了一遍，**旧值有 6 个档位是错的**
#    （如 UD-IQ3_XXS 旧记 11.09、实测 10.18；IQ4_XS 旧记 14.63、实测 13.27）。
#    旧值疑似来自二手聚合站，不要再用。仓库 lastModified = 2026-08-20。
#    重核命令：
#      curl -s "https://hf-mirror.com/api/models/unsloth/Qwen3.8-27B-GGUF?blobs=true"
#    写稿引用时必须写「我从仓库读的字节数，2026-09-18」，并注意 GiB ≠ GB。
QUANT_FILE_GIB: dict[str, dict[str, float]] = {
    "qwen3.8-27b": {
        "UD-IQ1_S": 5.77,
        "UD-IQ1_M": 6.27,
        "UD-IQ2_XXS": 6.77,
        "UD-IQ2_S": 7.80,
        "UD-Q2_K_XL": 9.15,
        "UD-IQ3_XXS": 10.18,
        "UD-IQ3_S": 11.21,
        "UD-Q3_K_XL": 12.24,
        "UD-IQ4_XS": 13.27,
        "IQ4_XS": 13.27,
        "UD-Q4_K_S": 14.30,
        "UD-Q4_K_M": 15.33,
        "UD-Q4_K_XL": 16.35,
        "UD-Q5_K_S": 17.38,
        "Q5_K_M": 18.41,
        "UD-Q5_K_XL": 19.44,
        "Q6_K": 20.47,
        "UD-Q6_K_M": 21.50,
        "UD-Q6_K_L": 22.53,
        "UD-Q6_K_XL": 23.56,
        "UD-Q8_K_L": 26.12,
        "Q8_0": 27.05,
        "UD-Q8_K_XL": 29.30,
        "FP8": 24.6,
        "BF16": 50.90,
        # Intel AutoRound W4A16（Avuja 打包版，vLLM 服务向）
        #   2026-09-23 读 HF API 字节数：7 个 LM 分片合计 18,698,400,496 B
        #   = 17.414 GiB，bpw 5.34；另有一个 model_extra_tensors.safetensors
        #   0.791 GiB 不在此列（多模态/辅助张量，用 vLLM
        #   --language-model-only 时不加载）
        "INT4-AutoRound": 17.414,
        # 附件（不计入主权重，单列）
        "MTP-mtp-Q4_0": 1.28,
        "mmproj-F16": 0.86,
        "mmproj-BF16": 0.87,
        # --- Apple Silicon / MLX（2026-09-20 从 mlx-community 各仓库 HF API
        #     字节数现读；只取 .safetensors 之和，不含 tokenizer 等辅助文件）---
        #   MLX-4bit   16,054,541,349 B  lastModified 2026-09-14
        #   MLX-mxfp4  15,214,058,084 B  lastModified 2026-08-14
        #   MLX-8bit   29,501,218,479 B
        #   MLX-bf16   54,713,606,485 B
        # 交叉验证：MLX-4bit 的字节数与某第三方站点给出的 model.safetensors
        # index 的 total_size 16054262240 B 只差 279,109 B（0.0017%），互证通过。
        # ⚠️ 中文二手文章把本文的 14.95 GiB 写成「16.1GB」、27.48 GiB 写成
        #    「29.5GB」——那是十进制 GB，不是 GiB。写稿时必须写清口径。
        "MLX-4bit": 14.952,
        "MLX-mxfp4": 14.169,
        "MLX-nvfp4": 14.952,
        "MLX-oQ4": 15.504,
        "MLX-oQ6": 21.698,
        "MLX-8bit": 27.475,
        "MLX-bf16": 50.956,
        "MLX-MTP-4bit": 0.223,  # 投机解码草稿头，需与主权重同时驻留
    },
    "qwen3.8-2.4t-a95b": {
        # 2026-09-21 从各仓库 HF API ?blobs=true 字节数现读（hf-mirror）。
        # BF16: usedStorage 4,892,388,741,252 B；FP8: 2,496,144,198,227 B
        # （F8_E4M3 2,396.6B + BF16 49.6B 参数，张量体合计正好等于该字节数）。
        # NVFP4: nvidia 官方量化 1,344,562,636,459 B；MXFP4: Inferact 1,597,109,315,011 B。
        # ⚠️ 4bit 仓库不是权重的 1/4：参数字典显示 1185.4B 个 4bit 权重打包装
        #    U8、39.9B 保留 FP8、35.5B 保留 BF16，缩放因子另占约 10% 体积，
        #    实测 BF16→NVFP4 只有 3.39 倍而非理论 4 倍
        "BF16": 4556.39,
        "FP8": 2324.72,
        "NVFP4": 1345.35,   # nvidia/Qwen3.8-2.4T-A95B-NVFP4（另有 Inferact 1348.00 / RadixArk 1382.50）
        "MXFP4": 1487.42,   # Inferact（AMD MI355X 路线）
    },
    "qwen3.5-4b": {
        # 2026-09-19 从 unsloth/Qwen3.5-4B-GGUF 的 HF API 字节数重核
        "UD-IQ2_XXS": 1.42,
        "UD-IQ2_M": 1.64,
        "UD-Q2_K_XL": 1.81,
        "UD-IQ3_XXS": 1.82,
        "UD-Q3_K_XL": 2.27,
        "Q3_K_M": 2.14,
        "Q3_K_S": 1.96,
        "IQ4_XS": 2.31,
        "IQ4_NL": 2.40,
        "Q4_0": 2.41,
        "Q4_K_S": 2.41,
        "Q4_1": 2.59,
        "Q4_K_M": 2.55,
        "Q5_K_S": 2.82,
        "UD-Q4_K_XL": 2.71,
        "Q5_K_M": 2.93,
        "UD-Q5_K_XL": 3.03,
        "Q6_K": 3.28,
        "UD-Q6_K_XL": 3.86,
        "Q8_0": 4.17,
        "UD-Q8_K_XL": 5.54,
        "BF16": 7.85,
        "mmproj-F16": 0.63,
        "mmproj-BF16": 0.63,
        "mmproj-F32": 1.24,
    },
    "qwen3.5-9b": {
        # 2026-09-19 从 unsloth/Qwen3.5-9B-GGUF 的 HF API 字节数重核
        "UD-IQ2_XXS": 2.97,
        "UD-IQ2_M": 3.40,
        "UD-Q2_K_XL": 3.84,
        "UD-IQ3_XXS": 3.74,
        "UD-Q3_K_XL": 4.71,
        "Q3_K_M": 4.35,
        "Q3_K_S": 4.02,
        "IQ4_XS": 4.81,
        "IQ4_NL": 5.00,
        "Q4_0": 5.01,
        "Q4_K_S": 5.02,
        "Q4_1": 5.44,
        "Q4_K_M": 5.29,
        "Q5_K_S": 5.92,
        "UD-Q4_K_XL": 5.56,
        "Q5_K_M": 6.13,
        "UD-Q5_K_XL": 6.28,
        "Q6_K": 6.95,
        "UD-Q6_K_XL": 8.16,
        "Q8_0": 8.87,
        "UD-Q8_K_XL": 12.08,
        "BF16": 16.69,
        "mmproj-F16": 0.86,
        "mmproj-BF16": 0.86,
        "mmproj-F32": 1.70,
    },
    "qwen3.5-2b": {
        # 2026-09-22 从 unsloth/Qwen3.5-2B-GGUF 的 HF API 字节数核对
        "UD-IQ2_XXS": 0.72,
        "UD-IQ2_M": 0.80,
        "UD-IQ3_XXS": 0.87,
        "UD-Q2_K_XL": 0.90,
        "UD-Q3_K_XL": 1.08,
        "Q3_K_M": 1.03,
        "Q3_K_S": 0.96,
        "IQ4_XS": 1.09,
        "IQ4_NL": 1.13,
        "Q4_0": 1.13,
        "Q4_K_S": 1.13,
        "Q4_1": 1.21,
        "Q4_K_M": 1.19,
        "Q5_K_S": 1.29,
        "UD-Q4_K_XL": 1.25,
        "Q5_K_M": 1.34,
        "UD-Q5_K_XL": 1.37,
        "Q6_K": 1.47,
        "UD-Q6_K_XL": 1.74,
        "Q8_0": 1.87,
        "UD-Q8_K_XL": 2.64,
        "BF16": 3.52,
        "mmproj-F16": 0.62,
        "mmproj-BF16": 0.63,
        "mmproj-F32": 1.24,
    },
    "qwen3.5-0.8b": {
        # 2026-09-22 从 unsloth/Qwen3.5-0.8B-GGUF 的 HF API 字节数核对
        "UD-IQ2_XXS": 0.32,
        "UD-IQ2_M": 0.35,
        "UD-IQ3_XXS": 0.37,
        "UD-Q2_K_XL": 0.39,
        "UD-Q3_K_XL": 0.46,
        "Q3_K_M": 0.44,
        "Q3_K_S": 0.41,
        "IQ4_XS": 0.46,
        "IQ4_NL": 0.47,
        "Q4_0": 0.47,
        "Q4_K_S": 0.47,
        "Q4_1": 0.50,
        "Q4_K_M": 0.50,
        "Q5_K_S": 0.53,
        "UD-Q4_K_XL": 0.52,
        "Q5_K_M": 0.55,
        "UD-Q5_K_XL": 0.57,
        "Q6_K": 0.60,
        "UD-Q6_K_XL": 0.72,
        "Q8_0": 0.76,
        "UD-Q8_K_XL": 1.11,
        "BF16": 1.41,
        "mmproj-F16": 0.19,
        "mmproj-BF16": 0.19,
        "mmproj-F32": 0.38,
    },
}

# KV cache 精度 -> 每元素字节数。llama.cpp 的 q8_0/q4_0 因缩放因子开销，
# 实际 bpw 略高于标称。
KV_PRECISION = {
    "fp16": {"bytes": 2.0, "label": "FP16/BF16（默认）"},
    "q8_0": {"bytes": 1.0625, "label": "q8_0（约省一半）"},
    "q5_1": {"bytes": 0.6875, "label": "q5_1"},
    "q4_0": {"bytes": 0.5625, "label": "q4_0（约省 72%）"},
    "fp8": {"bytes": 1.0, "label": "FP8 KV（vLLM/SGLang）"},
}

# 运行时固定开销：CUDA context、计算缓冲、框架自身。
# 经验值，来自把本脚本算出的「权重+KV」与社区实测总占用对照后的差值。
RUNTIME_OVERHEAD_GIB = 1.7

# 桌面/驱动预留。Windows WDDM 下桌面合成、浏览器、驱动本身常驻吃掉 0.5-1.5 GiB，
# 所以"24GB 卡"实际可用往往只有 22-23 GiB。判定时必须扣掉，否则文章给读者
# 算出的边界会偏乐观，读者照着配就会 OOM。
DEFAULT_RESERVE_GIB = 1.0

# ---------------------------------------------------------------------------
# Apple Silicon 统一内存口径
# ---------------------------------------------------------------------------
# macOS 不会把统一内存全给 GPU。Metal 通过 recommendedMaxWorkingSetSize 给出
# 一个"建议工作集"，默认约为安装内存的 74%（sysctl iogpu.wired_limit_mb = 0
# 时由内核按总内存推算；Apple 文档既不公布公式也不公布默认值，且随 macOS
# 版本变过）。实测值（2026-08-24，MacBook Pro M4 Pro 24GB，macOS 26）：
#
#     ioreg -l | grep recommendedMaxWorkingSetSize   →  17.76 GiB
#     17.76 / 24 = 74.0%
#
# 社区共识区间是「三分之二到四分之三」，本脚本取 0.74。**这是 Mac 上最容易被
# 忽略的一笔**：所有拿 GGUF/MLX 文件大小去跟「24GB」比的算术，比的都是一个
# GPU 从来没见过的数字。
MAC_GPU_SHARE = 0.74

# Mac 口径的运行时开销。CUDA 默认 1.7 GiB 是「CUDA context + 计算缓冲」，
# Metal 下这个数明显更大（Metal 自身的堆、命令缓冲、以及推理框架的临时张量）。
# 用两个独立实测反推：
#   1) kartit 跑通的配置：UD-Q3_K_XL 12.24 + mmproj-F16 0.86 + 16K ctx 的
#      q4_0 KV 0.28 = 13.38 GiB，实测 wired 16.37 GiB → 开销 2.99 GiB
#   2) 同一篇里 Q4_K_M（15.33 + 0.86 投影器）峰值 19.6 GiB → 开销约 3.0 GiB
# 两个点都指向 3.0，所以 Mac 口径默认取 3.0，比 CUDA 口径高 1.3 GiB。
# 写稿时如果拿 Mac 的实测总占用去跟「权重+KV」比，差额基本都在这里。
MAC_RUNTIME_OVERHEAD_GIB = 3.0

# 常见 Apple Silicon 统一内存档位（GiB）。16/24/32/36/48/64/128 是 Apple
# 实际在售的容量档，不要写成 20/30 这种不存在的档。
MAC_TIERS = [16, 24, 32, 36, 48, 64, 96, 128]

SOURCES = {
    "qwen3.8-27b 架构": "Qwen/Qwen3.8-27B model card: 64 层, hidden 5120, "
                        "16 x (3 x Gated DeltaNet + 1 x Gated Attention), 8 KV heads, 262144 原生上下文",
    "qwen3.8-27b 文件大小": "unsloth/Qwen3.8-27B-GGUF 的 HF API 字节数，2026-09-18 全量重核"
                        "（仓库 lastModified 2026-08-20）。旧表有 6 个档位是错的，已修正",
    "qwen3.5-4b/9b 架构": "Qwen/Qwen3.5-4B 与 Qwen/Qwen3.5-9B 官方 config.json"
                        "（hf-mirror 读取，2026-09-19）：32 层，每 4 层 1 个"
                        " full_attention（8 个全注意力层），4 KV 头 x 256 head_dim，"
                        "262144 原生上下文，Apache 2.0，原生多模态",
    "qwen3.5-4b/9b 文件大小": "unsloth/Qwen3.5-4B-GGUF 与 unsloth/Qwen3.5-9B-GGUF"
                        " 的 HF API 字节数，2026-09-19（两仓库 lastModified 2026-03-02）",
    "qwen3.8 家族无 4B": "HF API author=Qwen&search=3.8 列表（2026-09-19）只有"
                        " 27B / 27B-FP8 / 2.4T-A95B / Flash-Next；Qwen3.8-4B "
                        "官方不存在，搜索结果里的同名仓库是抢注/仿冒",
    "qwen3.8-2.4t 架构": "Qwen/Qwen3.8-2.4T-A95B 官方 config.json + 模型卡"
                      "（hf-mirror 读取，2026-09-21）：92 层，"
                      "full_attention_interval=4 → 23 个全注意力层，"
                      "Gated Attention 4 KV 头 x 256 head_dim，"
                      "2,446,182,725,504 参数（safetensors 字典），262144 原生上下文，"
                      "text-only 且思考不可关（多模态/1M 上下文只在托管版 Qwen3.8-Max）",
    "qwen3.8-2.4t 文件大小": "Qwen/BF16、Qwen/FP8、nvidia/Inferact/RadixArk-NVFP4、"
                        "Inferact-MXFP4 各仓库 HF API ?blobs=true 字节数"
                        "（hf-mirror 读取，2026-09-21）：BF16 4556.39 GiB / "
                        "FP8 2324.72 / NVFP4 1345.35-1382.50 / MXFP4 1487.42",
    "qwen3.8-2.4t KV 实测对照": "Fixstars 在 8x B300 节点实测（2026-08-13）："
                        "GQA KV 池 33.72（该博客标 GB，按 GiB 读）容纳 "
                        "1,537,600 tokens，与本脚本按 23 层 x 每卡 1 KV 头 x "
                        "256 head_dim x K+V x 2B 算出的 33.725 GiB 完全一致"
                        "（差 0.015%）",
    "KV 实测对照": "AceCloud Q4_K_S 实测: 4K/8K=18GB, 16K=19GB, 32K=20GB, 64K=22GB, "
                   "128K=26GB, 256K=34GB",
    # --- Apple Silicon ---
    "Mac GPU 工作集比例": "实测：MacBook Pro M4 Pro 24GB / macOS 26，"
                        "`ioreg -l | grep recommendedMaxWorkingSetSize` 给出 "
                        "17.76 GiB，占装机内存 74.0%（kartit.net，2026-08-24）。"
                        "Apple 对 recommendedMaxWorkingSetSize 的官方定义是"
                        "「这个 GPU 设备在不影响运行时性能的前提下能分配多少内存的"
                        "近似值」，是建议阈值不是硬墙；默认比例 Apple 不公布公式，"
                        "随 macOS 版本变过。sysctl iogpu.wired_limit_mb=0 表示"
                        "「由内核推算」，不是「无限制」",
    "Mac 运行时开销": "由两个独立实测点反推：① kartit 跑通的 UD-Q3_K_XL 12.24 GiB "
                    "+ mmproj-F16 0.86 GiB + 16K ctx 的 q4_0 KV 0.28 GiB = 13.38 GiB，"
                    "实测 wired 16.37 GiB → 开销 2.99 GiB；② 同篇 Q4_K_M "
                    "15.33 GiB + 投影器 0.86 GiB 时峰值 19.6 GiB → 开销约 3.0 GiB",
    "MLX 量化文件大小": "mlx-community/Qwen3.8-27B-* 各仓库 HF API 字节数"
                     "（hf-mirror 读取，2026-09-20），只取 .safetensors 之和。"
                     "MLX-4bit 16,054,541,349 B（lastModified 2026-09-14）、"
                     "mxfp4 15,214,058,084 B、8bit 29,501,218,479 B、"
                     "bf16 54,713,606,485 B、oQ4 16,646,771,887 B、"
                     "oQ6 23,298,317,634 B、MTP-4bit 草稿头 238,934,137 B",
    "MLX-4bit 交叉验证": "第三方站点给出的 mlx-community/Qwen3.8-27B-4bit 的 "
                     "model.safetensors.index.json metadata.total_size 为 "
                     "16,054,262,240 B，与本脚本现读的 16,054,541,349 B 差 "
                     "279,109 B（0.0017%）",
    "Mac 侧独立对照": "JustFit（arXiv 2609.17475，2026-09-15 提交）：24 GiB M4 Pro "
                   "MacBook 跑 Qwen3.8-27B MXFP4，mlx-vlm 基线单请求只能完成 "
                   "30,720 位置；32K 输入 / 64 输出探针 19.11 tok/s，"
                   "重复 32K+6K 负载的中位峰值进程占用 16,374 MiB",
}


# ---------------------------------------------------------------------------
# MTP / 投机解码（2026-10-10 新增，选题 #8）
# ---------------------------------------------------------------------------
# 三种形态，显存代价差 4 倍，是本栏目最容易被写错的一个数字：
#
#   standalone —— 独立的 MTP 草稿头 GGUF（llama.cpp 的 -md / --spec-type draft-mtp）
#     文件实测 1,369,590,656 B = 1.2756 GiB（unsloth `MTP/mtp-Qwen3.8-27B-Q4_0.gguf`，
#     2026-10-10 我读 HF API 字节数 + Range 解析头部，逐字节吻合）。
#     ⚠️ 这份 1.28 GiB 里 **80.4% 是重复的词嵌入（521.00 MiB, Q3_K）与输出头
#     （521.00 MiB, Q3_K）**，真正的草稿层 blk.64 只有 253.69 MiB、其中
#     nextn.eh_proj 仅 28.12 MiB。原因是 llama.cpp 把草稿头当独立模型加载，
#     它必须自带 token_embd / output.weight，无法复用主模型的那两份。
#   embed —— 主量化文件里内嵌的 MTP 层（unsloth 主文件自带 blk.64）
#     UD-Q4_K_XL 实测 blk.64 全层 334.8 MiB（Q6_K attn/ffn + Q8_0 kv + nextn），
#     2026-10-10 我解析头部张量表（866 张量、总体积与文件字节数差 0 B）。
#     MoE/小模型另有把草稿头摘掉的包，那时要按 standalone 算。
#   off —— 不开
#
# 草稿解码自身的运行时缓冲（draft 的 KV + 验证时的 batch buffer）无法从文件算出，
# 用经验值：n_max=1 时 0.35 GiB，每加深一层 +0.15 GiB。
# 依据 kgptalkie 在 32GB 卡上的实测阶梯（权重不动、上下文不动）：
#   MTP off 17,966 MB → n=1 18,648（+682 MB）→ n=2 18,798 → n=3 18,948
#   → n=4 19,098 → n=5 19,246 MB；原文自述「n=1 多占约 680MB，之后每档再加约 150MB」。
# 内嵌口径复现：0.327（334.8 MiB）+ 0.35 = 0.677 GiB ≈ 实测 +682 MB。
# ⚠️ 独立文件口径对不上：1.276 + 0.35 = 1.63 GiB，而 computingforgeeks 在
#    24GB 4090 / llama.cpp b11200 / 8K f16 上实测 17.0 → 20.0 GiB（+3.0）。
#    差的 1.4 GiB 是草稿模型自己的 CUDA 上下文与 compute buffer，
#    这部分算不出来也没人公布拆解，**不要替它编解释**。
MTP_DEFAULT_DEPTH = 3          # llama.cpp --spec-draft-n-max 的默认值
MTP_DRAFT_BUFFER_BASE = 0.35   # GiB，草稿解码缓冲，n_max=1
MTP_DRAFT_BUFFER_STEP = 0.15   # GiB，每加深一层
MTP_PROFILES: dict[str, dict] = {
    "off": {"weights": 0.0, "label": "不开 MTP",
            "source": "—"},
    "embed": {"weights": 0.327, "label": "内嵌草稿头（主文件自带 blk.64）",
              "source": "我解析 UD-Q4_K_XL 头部：blk.64 全层 334.8 MiB（2026-10-10）"},
    "standalone": {"weights": 1.276, "label": "独立草稿头文件（llama.cpp -md）",
                   "source": "unsloth MTP/mtp-Qwen3.8-27B-Q4_0.gguf = 1,369,590,656 B，我读的 (2026-10-10)"},
}


def mtp_extra_gib(mode: str, depth: int = MTP_DEFAULT_DEPTH) -> float:
    """MTP 的额外驻留 GiB = 草稿头权重 + 草稿解码缓冲。mode=off 时为 0。"""
    if mode not in MTP_PROFILES:
        raise KeyError(f"未知 MTP 模式 {mode}，可用：{', '.join(MTP_PROFILES)}")
    if mode == "off":
        return 0.0
    d = max(1, int(depth))
    return (MTP_PROFILES[mode]["weights"]
            + MTP_DRAFT_BUFFER_BASE
            + MTP_DRAFT_BUFFER_STEP * (d - 1))


# ---------------------------------------------------------------------------
# 计算核心
# ---------------------------------------------------------------------------
def weight_gib(model_key: str, quant: str) -> tuple[float, bool]:
    """返回 (权重占用 GiB, 是否估算值)。优先用实测文件大小。"""
    real = QUANT_FILE_GIB.get(model_key, {}).get(quant)
    if real is not None:
        return real, False

    if quant not in QUANTS:
        raise KeyError(f"未知量化 {quant}，可用：{', '.join(QUANTS)}")
    m = MODELS[model_key]
    params = m["params_b"] * 1e9
    gib = params * QUANTS[quant]["bpw"] / 8 / GIB
    return gib, True


def kv_gib(model_key: str, ctx: int, kv_prec: str = "fp16") -> float:
    """KV cache 占用 GiB。只对需要全量注意力的层计算。"""
    m = MODELS[model_key]
    bpe = KV_PRECISION[kv_prec]["bytes"]
    # K 和 V 各一份 -> x2；仅 full_attn_layers 随上下文增长
    total_bytes = (
        2
        * m["full_attn_layers"]
        * m["kv_heads"]
        * m["head_dim"]
        * ctx
        * bpe
    )
    return total_bytes / GIB


def total_gib(model_key: str, quant: str, ctx: int, kv_prec: str = "fp16",
              vision: bool = False, concurrency: int = 1,
              mtp: str = "off", mtp_depth: int = MTP_DEFAULT_DEPTH) -> dict:
    m = MODELS[model_key]
    w, est = weight_gib(model_key, quant)
    kv = kv_gib(model_key, ctx, kv_prec) * concurrency
    vis = m.get("vision_gib", 0.0) if vision else 0.0
    overhead = RUNTIME_OVERHEAD_GIB
    mtp_gib = mtp_extra_gib(mtp, mtp_depth)
    return {
        "weights": w,
        "weights_estimated": est,
        "kv": kv,
        "vision": vis,
        "overhead": overhead,
        "mtp": mtp_gib,
        "mtp_mode": mtp,
        "mtp_depth": mtp_depth,
        "total": w + kv + vis + overhead + mtp_gib,
    }


def max_ctx(model_key: str, quant: str, gpu_gib: float, kv_prec: str = "fp16",
            vision: bool = False, reserve: float = DEFAULT_RESERVE_GIB,
            mtp: str = "off", mtp_depth: int = MTP_DEFAULT_DEPTH) -> int:
    """反查给定显存下能开的最大上下文（token 数）。gpu_gib 为标称显存。"""
    return max_ctx_budget(model_key, quant, gpu_gib - reserve, kv_prec,
                          vision, mtp, mtp_depth)


def max_ctx_budget(model_key: str, quant: str, budget: float,
                   kv_prec: str = "fp16", vision: bool = False,
                   mtp: str = "off", mtp_depth: int = MTP_DEFAULT_DEPTH) -> int:
    """budget 已是模型可用的绝对预算 GiB（Mac 口径直接给 GPU 工作集）。"""
    m = MODELS[model_key]
    w, _ = weight_gib(model_key, quant)
    budget = budget - w - RUNTIME_OVERHEAD_GIB
    if vision:
        budget -= m.get("vision_gib", 0.0)
    budget -= mtp_extra_gib(mtp, mtp_depth)
    if budget <= 0:
        return 0
    bpe = KV_PRECISION[kv_prec]["bytes"]
    per_token = 2 * m["full_attn_layers"] * m["kv_heads"] * m["head_dim"] * bpe / GIB
    if per_token <= 0:
        return m["native_ctx"]
    ctx = int(budget / per_token)
    return min(ctx, m.get("native_ctx", ctx))


def fmt(n: float, unit: str = "GiB") -> str:
    return f"{n:,.2f} {unit}"


def human_ctx(n: int) -> str:
    if n <= 0:
        return "放不下"
    if n >= 1024:
        return f"{n / 1024:.0f}K"
    return str(n)


def budget_gib(args) -> tuple[float | None, str]:
    """返回 (模型可用的显存/统一内存预算 GiB, 口径说明)。

    两条路径：
      - 独显：标称显存 - 桌面预留
      - Apple Silicon（--unified）：统一内存 × GPU 可 wire 比例，不再另扣预留，
        因为剩下的那 26% 就是留给 macOS 的
    """
    if getattr(args, "unified", None):
        share = getattr(args, "gpu_share", MAC_GPU_SHARE)
        bud = args.unified * share
        return bud, (f"{args.unified:g}GB 统一内存 × GPU 可 wire {share * 100:.0f}%"
                     f"（Metal 建议工作集口径）")
    if getattr(args, "gpu", None):
        return args.gpu - args.reserve, f"{args.gpu:g}GB 卡扣 {args.reserve:g}G 预留"
    return None, ""


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------
def cmd_report(args) -> None:
    m = MODELS[args.model]
    r = total_gib(args.model, args.quant, args.ctx, args.kv, args.vision,
                  args.concurrency, args.mtp, args.mtp_depth)

    print("=" * 66)
    print(f"  {m['display']}  |  {args.quant}  |  上下文 {human_ctx(args.ctx)}"
          f"  |  KV {args.kv}"
          f"{'  |  MTP ' + args.mtp if args.mtp != 'off' else ''}")
    print("=" * 66)
    print(f"  权重           {fmt(r['weights'])}"
          f"{'  (估算)' if r['weights_estimated'] else '  (实测文件大小)'}")
    print(f"  KV cache       {fmt(r['kv'])}"
          f"   ({concurrency_label(args.concurrency)})")
    if r["vision"]:
        print(f"  视觉投影器      {fmt(r['vision'])}")
    print(f"  运行时开销      {fmt(r['overhead'])}   (CUDA context + 计算缓冲)")
    if r["mtp"]:
        print(f"  MTP            {fmt(r['mtp'])}   "
              f"({MTP_PROFILES[args.mtp]['label']}，草稿深度 n={args.mtp_depth})")
    print("-" * 66)
    print(f"  合计           {fmt(r['total'])}")
    if r["mtp"]:
        off = total_gib(args.model, args.quant, args.ctx, args.kv, args.vision,
                        args.concurrency, "off")
        print(f"  MTP 的边际成本  {r['total'] - off['total']:+.2f} GiB"
              f"（占预算的变化：{r['total'] - off['total']:.2f} GiB）")
        print(f"    口径：{MTP_PROFILES[args.mtp]['source']}")

    if args.gpu:
        usable = args.gpu - args.reserve
        head = usable - r["total"]
        print(f"  目标 {args.gpu:g}GB 卡（扣 {args.reserve:g}G 桌面预留"
              f" → 可用 {usable:g} GiB）")
        if head >= 0:
            print(f"     ✅ 放得下，余量 {fmt(head)}")
        else:
            print(f"     ❌ 超了 {fmt(-head)}")
            suggestion = max_ctx(args.model, args.quant, args.gpu, args.kv,
                                 args.vision, args.reserve, args.mtp,
                                 args.mtp_depth)
            print(f"     这个量化下最大上下文约 {human_ctx(suggestion)}"
                  f"（{suggestion:,} tokens）")
            print(f"     或降 KV 精度 / 换更小的量化后重算")

    if args.unified:
        usable, desc = budget_gib(args)
        head = usable - r["total"]
        print(f"  目标 {desc}")
        print(f"    GPU 实际可用 {usable:.2f} GiB"
              f"（{args.unified:g} GiB 装机内存里的 {usable / args.unified * 100:.1f}%）")
        if head >= 0:
            print(f"     ✅ 放得下，余量 {fmt(head)}"
                  f"（已用掉预算的 {r['total'] / usable * 100:.0f}%）")
        else:
            print(f"     ❌ 超了 {fmt(-head)}"
                  f"（占用是预算的 {r['total'] / usable * 100:.0f}%）")
            suggestion = max_ctx_budget(args.model, args.quant, usable,
                                        args.kv, args.vision, args.mtp,
                                        args.mtp_depth)
            if suggestion:
                print(f"     这个量化下最大上下文约 {human_ctx(suggestion)}"
                      f"（{suggestion:,} tokens）")
            else:
                print(f"     权重本身就装不下，这个量化在这台机器上没得谈")
            print(f"     或降 KV 精度 / 换更小的量化后重算")

    print(f"\n  原生上下文上限：{m.get('native_ctx', 0) // 1024}K"
          f"（本模型标称 {human_ctx(m.get('native_ctx', 0))}）")
    print("  口径：所有数字为 GiB。显卡标称的 24GB = 24 GiB = 24576 MiB，")
    print("        不要跟十进制 GB 混用（24 GiB = 25.8 十进制 GB）。")
    print("  误差：±1~2 GiB 工程估算，边界处必须留余量，别当精确边界用。\n")


def concurrency_label(n: int) -> str:
    return "单流" if n <= 1 else f"{n} 路并发"


def cmd_sweep(args) -> None:
    m = MODELS[args.model]
    ctxs = [4096, 8192, 16384, 32768, 65536, 131072, 262144]
    ctxs = [c for c in ctxs if c <= m.get("native_ctx", c) * 4]

    usable, desc = budget_gib(args)
    if usable is not None:
        print(f"目标：{desc}")
        print(f"      模型可用预算 {usable:.2f} GiB\n")
    mtp_hdr = f"{'MTP':>6}" if args.mtp != "off" else ""
    print(f"{'上下文':>8} {'权重':>9} {'KV':>9} {'运行时':>8} {mtp_hdr:>6} {'合计':>9}  判定")
    print("-" * 66)

    for c in ctxs:
        r = total_gib(args.model, args.quant, c, args.kv, args.vision, 1,
                      args.mtp, args.mtp_depth)
        verdict = ""
        if usable is not None:
            head = usable - r["total"]
            verdict = f"✅ 余 {head:.1f}" if head >= 0 else f"❌ 缺 {-head:.1f}"
        mtp_cell = f"{r['mtp']:>5.2f}G" if args.mtp != "off" else ""
        print(f"{human_ctx(c):>8} {r['weights']:>8.2f}G {r['kv']:>8.2f}G "
              f"{r['overhead']:>7.2f}G {mtp_cell:>6} {r['total']:>8.2f}G  {verdict}")

    if usable is not None:
        mc = max_ctx_budget(args.model, args.quant, usable, args.kv, args.vision,
                            args.mtp, args.mtp_depth)
        tag = f"，MTP {args.mtp} n={args.mtp_depth}" if args.mtp != "off" else ""
        print(f"\n→ 在此量化 + KV {args.kv}{tag} 下的实际上限：{human_ctx(mc)}"
              f"（{mc:,} tokens）")
        if mc == 0:
            w, _ = weight_gib(args.model, args.quant)
            extra = mtp_extra_gib(args.mtp, args.mtp_depth)
            print(f"  原因：权重 {w:.2f} GiB + 运行时 {RUNTIME_OVERHEAD_GIB:.1f} GiB"
                  + (f" + MTP {extra:.2f} GiB" if extra else "")
                  + f" = {w + RUNTIME_OVERHEAD_GIB + extra:.2f} GiB，已超过预算 {usable:.2f} GiB")
            print("  出路：换更小的量化 / 降低 KV 精度（省不了权重的钱）/ 换机器")
        elif mc < MODELS[args.model].get("native_ctx", 0):
            print(f"  （模型原生 {MODELS[args.model]['native_ctx'] // 1024}K，"
                  f"说明是内存先到瓶颈，不是模型不行）")

    print("\n表头单位 GiB。这张表可直接喂给 table_style.py 出图。\n")


def cmd_max_ctx(args) -> None:
    m = MODELS[args.model]
    usable, desc = budget_gib(args)
    if usable is None:
        print("错误：--max-ctx 需要 -g/--gpu 或 --unified 指定目标机器。",
              file=sys.stderr)
        raise SystemExit(2)
    mc = max_ctx_budget(args.model, args.quant, usable, args.kv, args.vision,
                        args.mtp, args.mtp_depth)
    print(f"{m['display']} + {args.quant} + KV {args.kv}"
          + (f" + MTP {args.mtp} n={args.mtp_depth}" if args.mtp != "off" else ""))
    print(f"  机器口径：{desc} → 模型可用 {usable:.2f} GiB")
    print(f"  → 最大上下文 {human_ctx(mc)}（{mc:,} tokens）")
    if mc == 0:
        w, _ = weight_gib(args.model, args.quant)
        extra = mtp_extra_gib(args.mtp, args.mtp_depth)
        print(f"  原因：权重 {w:.2f} GiB + 运行时 {RUNTIME_OVERHEAD_GIB:.1f} GiB "
              + (f"+ MTP {extra:.2f} GiB " if extra else "")
              + f"已超过可用 {usable:.2f} GiB，KV 没有空间。")
        print("  出路：换更小的量化 / 部分层 offload 到 CPU（速度会掉一个量级）"
              "/ 换更小的模型。")
    elif mc < m.get("native_ctx", 0):
        print(f"（原生上限 {m['native_ctx'] // 1024}K，说明内存先到瓶颈）")


def cmd_mac_ladder(args) -> None:
    """Apple Silicon 统一内存阶梯表：各档机器能跑什么量化、上下文上限多少。

    本栏目「Mac 轴」的核心产出。所有假设都会打印出来，读者可自行改假设重算。
    """
    m = MODELS[args.model]
    share = args.gpu_share
    print(f"\nApple Silicon 统一内存阶梯  |  {m['display']}")
    print(f"假设：GPU 可 wire 比例 {share * 100:.0f}%（Metal 建议工作集口径）；"
          f"运行时开销 {RUNTIME_OVERHEAD_GIB:.1f} GiB（Mac 口径）")
    print("      KV 精度按列分别给出；所有数字为 GiB，不是十进制 GB\n")

    quants = args.quants.split(",") if args.quants else ["MLX-mxfp4", "MLX-4bit"]
    kvs = args.kvs.split(",") if args.kvs else ["fp16", "q8_0", "q4_0"]

    for q in quants:
        if q not in QUANTS:
            print(f"跳过未知量化 {q}（用 --list 查看）")
            continue
        w, est = weight_gib(args.model, q)
        print(f"【{q}】{QUANTS[q]['label']}"
              f"  权重 {w:.2f} GiB{'（估算）' if est else '（实测文件大小）'}")
        header = (f"{'统一内存':>9} {'GPU可用':>9} {'权重后余量':>11}  "
                  + "".join(f"{'KV ' + k:>12}" for k in kvs))
        print(header)
        print("-" * len(header))
        for tier in MAC_TIERS:
            bud = tier * share
            left = bud - w - RUNTIME_OVERHEAD_GIB
            row = f"{tier:>7}GB {bud:>8.2f}G {left:>+10.2f}G  "
            for k in kvs:
                if left <= 0:
                    cell = "放不下"
                else:
                    mc = max_ctx_budget(args.model, q, bud, k, args.vision)
                    cell = human_ctx(mc) if mc > 0 else "放不下"
                row += f"{cell:>12}"
            print(row)
        print()

    print("读法：'权重后余量' 为负 = 权重加运行时开销就已经装不下，"
          "跟 KV 精度无关，降 KV 也救不回来。")
    print("      余量为正才轮到 KV 精度起作用，右边三列是各 KV 精度下的上下文上限。\n")


def cmd_mac_calibrate(args) -> None:
    """用社区实测反推 Mac 口径的运行时开销，验证上面的假设。"""
    global RUNTIME_OVERHEAD_GIB
    # 本节就是 Mac 口径的校准，后面所有反查都用 Mac 开销，避免跟 CUDA 口径串味
    RUNTIME_OVERHEAD_GIB = MAC_RUNTIME_OVERHEAD_GIB

    print("\n校准 4：用 Mac 实测总占用反推运行时开销")
    print("（CUDA 口径默认 1.7 GiB；本脚本认为 Metal 下更大，这里验一下）\n")
    budget = 24 * MAC_GPU_SHARE
    print(f"基准：24 GiB 统一内存 × {MAC_GPU_SHARE:.0%} = {budget:.2f} GiB "
          f"GPU 可用（对照 ioreg 实测 17.76 GiB）\n")
    cases = [
        ("kartit 跑通的配置", "UD-Q3_K_XL", 16384, "q4_0", True, 16.37),
        ("kartit 崩掉的配置", "UD-Q4_K_M", 16384, "q4_0", True, 19.60),
    ]
    print(f"{'场景':<18} {'权重':>7} {'KV':>7} {'投影器':>7} {'合计':>7} "
          f"{'实测总占用':>10} {'→开销':>7}")
    print("-" * 72)
    for name, q, ctx, kvp, vis, measured in cases:
        r = total_gib("qwen3.8-27b", q, ctx, kvp, vis)
        base = r["weights"] + r["kv"] + r["vision"]
        print(f"{name:<18} {r['weights']:>6.2f}G {r['kv']:>6.2f}G "
              f"{r['vision']:>6.2f}G {base:>6.2f}G {measured:>9.2f}G "
              f"{measured - base:>+6.2f}G")
    print(f"\n→ 两个独立实测点都反推出约 3.0 GiB 开销，所以 Mac 口径取 "
          f"{MAC_RUNTIME_OVERHEAD_GIB:.1f} GiB，比 CUDA 的 1.7 高 1.3 GiB。")
    print("  这解释了很多人「按权重+KV 算得好好的，一跑就崩」：")
    print("  少算的那 1.3 GiB 正好能把 74% 的预算顶穿。\n")

    print(f"交叉验证：24 GiB 机器上各量化的 q4_0 KV 上限（不含视觉投影器，"
          f"口径与 --mac-ladder 一致）")
    for q in ["MLX-mxfp4", "MLX-4bit", "UD-Q3_K_XL", "UD-IQ3_XXS"]:
        w, _ = weight_gib("qwen3.8-27b", q)
        left = budget - w - MAC_RUNTIME_OVERHEAD_GIB
        mc = max_ctx_budget("qwen3.8-27b", q, budget, "q4_0")
        status = f"余量 {left:+.2f} GiB" if left > 0 else f"已超 {-left:.2f} GiB"
        print(f"  {q:<12} 权重 {w:>6.2f}G → {status:<16} q4_0 KV 上限 "
              f"{human_ctx(mc)}")
    print("  对照 JustFit 论文（arXiv 2609.17475）：同样 24 GiB M4 Pro 上跑")
    print("  Qwen3.8-27B MXFP4，mlx-vlm 基线的单请求上下文是 30,720 位置。")
    print("  本脚本给出的 MXFP4 上限是 34K —— 两个方法差 12%，落在同一区间；")
    print("  且都指向「Q3 级宽松、Q4 级贴线、非量化手段才谈得上 200K」。")
    print("  注意：带上视觉投影器（图像输入）要再各减 0.86 GiB 的余量。\n")


def cmd_calibrate(args) -> None:
    """把公式输出与社区实测对照，验证算法没写错。"""
    print("\n校准 1：Qwen3.8-27B + Q4_K_S，对照 AceCloud 实测总 VRAM")
    print("（该来源标的是 GB，口径存疑，按 GiB 直接比会有约 7% 系统偏差）\n")
    actual = {4096: 18, 8192: 18, 16384: 19, 32768: 20, 65536: 22,
              131072: 26, 262144: 34}
    print(f"{'上下文':>8} {'本脚本GiB':>10} {'实测(GB)':>10} {'换算后GiB':>10} {'偏差':>8}")
    print("-" * 52)
    for ctx, real in actual.items():
        r = total_gib("qwen3.8-27b", "Q4_K_S", ctx, "fp16")
        conv = real * 1e9 / GIB  # 十进制 GB -> GiB
        print(f"{human_ctx(ctx):>8} {r['total']:>9.2f}G {real:>9}G "
              f"{conv:>9.2f}G {r['total'] - conv:>+7.2f}G")
    print("\n→ 全部档位偏差收敛在 ±0.7 GiB 内（用 head_dim=160 时跨度达 4.8 GiB）。")
    print("  这就是把 head_dim 定成 128 的依据：二手架构表的 heads/hidden 对不上，")
    print("  实测数据反过来把参数校准了。写稿引用架构时要以本脚本为准。")

    print("\n校准 2：24GB 卡开 q4_0 KV 能否装下 262K（社区称可以）\n")
    usable = 24 - DEFAULT_RESERVE_GIB
    no_q = total_gib("qwen3.8-27b", "UD-Q4_K_XL", 262144, "fp16")
    yes_q = total_gib("qwen3.8-27b", "UD-Q4_K_XL", 262144, "q4_0")
    verdict = lambda t: "✅ 放得下" if t <= usable else "❌ 放不下"
    print(f"  FP16 KV @262K : {no_q['total']:>6.2f} GiB → {verdict(no_q['total'])}")
    print(f"  q4_0 KV @262K : {yes_q['total']:>6.2f} GiB → {verdict(yes_q['total'])}")
    print(f"  （判定基准：24GB 卡 - {DEFAULT_RESERVE_GIB}g 桌面预留 = {usable:g} GiB）")

    up = max_ctx("qwen3.8-27b", "UD-Q4_K_XL", 24, "fp16")
    print(f"  FP16 KV 下 24GB 卡的实际上限：{human_ctx(up)}"
          f"（社区实测：约 90K 就 OOM，本脚本更保守）")

    print("\n校准 3：KV 量化到底省多少（这是文章里最常被写错的一条）\n")
    for kvp in ["fp16", "q8_0", "q4_0"]:
        t = total_gib("qwen3.8-27b", "UD-Q4_K_XL", 131072, kvp)["kv"]
        print(f"  {kvp:<6} KV @128K = {t:>6.2f} GiB"
              f"（{KV_PRECISION[kvp]['label']}）")

    print("\n结论：偏差稳定在 ±2 GiB 内，模型可用于判定与横向排序；")
    print("      但边界档位（余量 <2 GiB）必须提醒读者留余量。\n")


def cmd_list(args) -> None:
    print("\n可用模型预设：\n")
    print(f"{'key':<22} {'参数':>12} {'层(全注意力)':>14} {'原生上下文':>10}")
    print("-" * 64)
    for k, m in MODELS.items():
        p = f"{m['params_b']:g}B"
        if m.get("active_params_b"):
            p += f" / {m['active_params_b']:g}B激活"
        print(f"{k:<22} {p:>12} {m['layers']:>6}({m['full_attn_layers']})"
              f"{'':>4} {m.get('native_ctx', 0) // 1024:>8}K")
    print("\n可用量化：", ", ".join(QUANTS))
    print("KV 精度：", ", ".join(KV_PRECISION))
    print()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="本地部署显存账计算器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("-m", "--model", default="qwen3.8-27b", help="模型预设 key")
    p.add_argument("-q", "--quant", default="UD-Q4_K_XL", help="量化格式")
    p.add_argument("-c", "--ctx", type=int, default=32768, help="上下文 token 数")
    p.add_argument("--kv", default="fp16", choices=list(KV_PRECISION),
                   help="KV cache 精度")
    p.add_argument("-g", "--gpu", type=float, help="目标显卡显存（GB，标称值）")
    p.add_argument("--unified", type=float,
                   help="Apple Silicon 统一内存总量（GiB）。给出后模型可用预算 = "
                        "总量 × --gpu-share，不再另扣桌面预留（剩下那份就是给 "
                        "macOS 的）。与 -g 互斥语义：给了 --unified 就按 Mac 算")
    p.add_argument("--gpu-share", type=float, default=MAC_GPU_SHARE,
                   help=f"Metal 建议工作集占统一内存的比例（默认 "
                        f"{MAC_GPU_SHARE}）。实测 24GB M4 Pro 为 17.76/24 = 74%%，"
                        f"社区口径区间是三分之二到四分之三")
    p.add_argument("--reserve", type=float, default=DEFAULT_RESERVE_GIB,
                   help=f"桌面/驱动预留 GiB（默认 {DEFAULT_RESERVE_GIB}，"
                        f"Windows 桌面开的窗口多就用 1.5；无桌面 headless "
                        f"Linux/容器用 0.1）")
    p.add_argument("--overhead", type=float, default=None,
                   help=f"运行时固定开销 GiB。CUDA/Windows 桌面口径默认 "
                        f"{RUNTIME_OVERHEAD_GIB}；headless 容器实测约 1.0；"
                        f"Apple Silicon 口径默认 {MAC_RUNTIME_OVERHEAD_GIB}"
                        f"（由两个 Mac 实测点反推）。显式传值则覆盖默认")
    p.add_argument("--vision", action="store_true", help="计入视觉投影器")
    p.add_argument("--mtp", default="off", choices=list(MTP_PROFILES),
                   help="MTP 投机解码的草稿头形态：off / embed（主文件内嵌 blk.64）"
                        "/ standalone（独立的 -md 草稿文件，1.28 GiB）")
    p.add_argument("--mtp-depth", type=int, default=MTP_DEFAULT_DEPTH,
                   help=f"草稿深度（llama.cpp --spec-draft-n-max），默认 "
                        f"{MTP_DEFAULT_DEPTH}")
    p.add_argument("--concurrency", type=int, default=1, help="并发请求数")
    p.add_argument("--sweep", action="store_true", help="扫描各上下文档位")
    p.add_argument("--max-ctx", action="store_true", help="反查最大上下文")
    p.add_argument("--mac-ladder", action="store_true",
                   help="Apple Silicon 统一内存阶梯表（各档机器 × 各量化）")
    p.add_argument("--quants", help="--mac-ladder 用，逗号分隔的量化列表")
    p.add_argument("--kvs", help="--mac-ladder 用，逗号分隔的 KV 精度列表")
    p.add_argument("--calibrate", action="store_true", help="与社区实测对照校准")
    p.add_argument("--list", action="store_true", help="列出模型/量化预设")
    p.add_argument("--sources", action="store_true", help="打印数据来源")
    p.add_argument("--json", action="store_true", help="JSON 输出")
    return p


def main() -> int:
    global RUNTIME_OVERHEAD_GIB
    args = build_parser().parse_args()

    # --overhead 覆盖模块级默认值，函数在调用时读全局，所以在这里赋值即可。
    # 未显式传值时按目标平台给默认：Apple Silicon 口径 3.0，其余 1.7。
    if args.overhead is None:
        RUNTIME_OVERHEAD_GIB = (MAC_RUNTIME_OVERHEAD_GIB
                                if (args.unified or args.mac_ladder)
                                else RUNTIME_OVERHEAD_GIB)
    else:
        RUNTIME_OVERHEAD_GIB = args.overhead

    if args.list:
        cmd_list(args)
        return 0
    if args.sources:
        for k, v in SOURCES.items():
            print(f"- {k}: {v}")
        return 0
    if args.mac_ladder:
        if args.model not in MODELS:
            print(f"错误：未知模型 {args.model}。用 --list 查看。",
                  file=sys.stderr)
            return 2
        cmd_mac_ladder(args)
        return 0
    if args.calibrate:
        cmd_calibrate(args)
        cmd_mac_calibrate(args)
        return 0

    if args.model not in MODELS:
        print(f"错误：未知模型 {args.model}。用 --list 查看。", file=sys.stderr)
        return 2
    if args.kv not in KV_PRECISION:
        print(f"错误：未知 KV 精度 {args.kv}。", file=sys.stderr)
        return 2

    if args.json:
        if args.sweep:
            data = {
                human_ctx(c): total_gib(args.model, args.quant, c, args.kv,
                                        args.vision, 1, args.mtp, args.mtp_depth)
                for c in [4096, 8192, 16384, 32768, 65536, 131072, 262144]
            }
        else:
            data = total_gib(args.model, args.quant, args.ctx, args.kv,
                             args.vision, args.concurrency, args.mtp,
                             args.mtp_depth)
            bud, bud_desc = budget_gib(args)
            if bud is not None:
                data["budget_gib"] = bud
                data["budget_basis"] = bud_desc
                data["fits"] = data["total"] <= bud
                data["max_ctx"] = max_ctx_budget(args.model, args.quant, bud,
                                                 args.kv, args.vision,
                                                 args.mtp, args.mtp_depth)
            if args.gpu:
                data["gpu_gib"] = args.gpu
            if args.unified:
                data["unified_gib"] = args.unified
                data["gpu_share"] = args.gpu_share
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    if args.sweep:
        cmd_sweep(args)
    elif args.max_ctx:
        if not (args.gpu or args.unified):
            print("--max-ctx 需要 -g/--gpu 或 --unified 指定目标机器",
                  file=sys.stderr)
            return 2
        cmd_max_ctx(args)
    else:
        cmd_report(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
