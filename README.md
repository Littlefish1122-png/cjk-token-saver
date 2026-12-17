# CJK Token Saver · 中文可逆 token 压缩

[![ci](https://github.com/Littlefish1122-png/cjk-token-saver/actions/workflows/ci.yml/badge.svg)](https://github.com/Littlefish1122-png/cjk-token-saver/actions/workflows/ci.yml) [![Benchmark](https://img.shields.io/badge/benchmark-5%20tokenizers-blue)](https://littlefish1122-png.github.io/cjk-token-saver/) [![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)

> 照着 GitHub 高星项目 `caveman`（124,970★）和 `rtk-ai/rtk`（88,839★）做的中文版。
> 2026 年 GitHub 上最能起量的形态之一：**一句话说清价值 + 单一痛点 + 机器可读产物**。这个项目按这个模子做。

**少用 token 办更多事，原文还能一字不差地拿回来。** 把高频中文短语无损替换为 1-token 符号，喂给 LLM 前压缩上下文。

## Before / After

**Before**（原文，54 字符）
```
正义曰：财官五行，故曰不可。乾坤艮兑震巽坎离，皆为保护之字。
五行大义云：木火土金水，相生相克，循环不息。
```

**After**（压缩后 44 字符，字符级省幅 18.52%）
```
À：ÁÂ，ÃÄ。乾坤艮兑震巽坎离，皆为保护之字。
Â大义云：✔土κ，て相克，循环不息。
```

（上面是 `saver.py compress` 的真实输出，Noto/等宽字体下可见 1-token 符号替换了高频短语；「乾坤艮兑震巽坎离」作为保护字原样保留。）

压缩后用 `decompress` 可**逐字还原**，自检验证字节级无损（含 CRLF、码字冲突、转义符）。

**机器可读报告** `report.json`（schema `cjk-token-saver/1`）：
```json
{
  "schema": "cjk-token-saver/1",
  "table_version": 3,
  "phrases_in_table": 305,
  "stats": {
    "raw_chars": 54, "coded_chars": 44, "raw_cjk": 43, "coded_cjk": 24, "char_ratio": 0.1852
  }
}
```

## 快速开始

零依赖，Python 3.9+ 即可。

```bash
# 估算收益
python scripts/saver.py stats --input article.txt

# 压缩 + 出报告
python scripts/saver.py compress --input article.txt --output short.txt --report report.json

# 无损还原
python scripts/saver.py decompress --input short.txt --output restored.txt

# 自证无损
python scripts/saver.py roundtrip --input article.txt   # lossless: true
```

## 为什么这么做（来自 GitHub 榜单的观察）

2026-12-05 抓取的 GitHub 数据显示，新建高星项目里扎堆出现一类形态：

| 项目 | star | 建仓 | 一句话 |
|---|---:|---|---|
| caveman | 124,970 | 2026-04 | 少用 token，工具输出更小，原文可恢复 |
| rtk | 88,839 | 2026-01 | CLI 压缩 60–90%，单个 Rust 二进制 |
| graphify | 157,218 | 2026-04 | 代码库转可查询知识图谱 |
| humanizer | 77,182 | 2026-01 | 去掉 AI 写作痕迹 |
| i-have-adhd | 64,450 | 2026-05 | 让 agent 别把答案埋起来 |

共性：**单点痛点 + 一句俏皮定位 + 机器可读产物 + 零依赖单文件/小脚本**。

中文可逆压缩赛道里，此前只有 cjk-ctx 这样的库（PyPI 包），没有「拿来即用、自带码表、独立分发」的 skill 形态。这个项目补这个位置。

## Benchmark：五模型实测

[📊 在线报告（GitHub Pages）](https://littlefish1122-png.github.io/cjk-token-saver/) · [原始数据 JSON](docs/bench_token_saver.json)

10 份中文语料（含 8 部真实古籍，共 128 万字）× 5 个 tokenizer，全部无损。**默认码表从命理/古籍语料 fit，领域匹配才有收益：**

| tokenizer | 平均 token 省幅 | 中位 |
|---|---:|---:|
| GPT-4o / cl100k | +7.32% | +6.94% |
| GPT-4o / o200k | +5.60% | +5.29% |
| Qwen2.5 | +4.01% | +3.42% |
| GLM-4 | +3.58% | +2.52% |
| DeepSeek-V3 | +3.19% | +2.50% |

命理/古籍类最高省 17.64%（cl100k），现代白话接近 0 甚至为负——**不要在不匹配的领域用默认码表**。报告如实展示这个边界。

复现（需自备语料与 tokenizer.json，均不随仓库分发）：
```bash
pip install tiktoken tokenizers
mkdir -p corpus tokenizers        # 放自己的 .txt 和 qwen/glm/deepseek 的 tokenizer.json
python bench_token_saver.py --corpus corpus
```

## 设计要点

- **保护字**：乾坤艮兑震巽坎离永不替换（「乾」繁转简会误并为「干」）
- **码字冲突转义**：原文出现码字或 `¤` 时自动转义，保证可逆
- **只承诺字符省幅**：token 收益必须用实际 tokenizer 验证，见 `references/integration.md`
- **推理任务慎用**：压缩符号对 LLM 是语义噪声，本工具定位「传得省、还原准」

## 目录

```
cjk-token-saver/
├── SKILL.md
├── scripts/
│   ├── saver.py          # CLI: compress/decompress/stats/roundtrip
│   └── codec.py          # 编解码核心（零依赖）
├── data/
│   └── default_table.json  # 305 条高频短语码表
├── references/
│   ├── how-it-works.md
│   └── integration.md
└── tests/
    ├── self_check.py     # 13 项自检
    └── fixtures/sample.txt
```

## 自检

```bash
python tests/self_check.py
# 13 passed, 0 failed
```

## License

MIT。码表短语来自公开语料统计，脚本原创。
