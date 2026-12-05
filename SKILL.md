---
name: cjk-token-saver
description: 中文可逆 token 压缩（caveman 中文版）。把高频中文短语无损替换为 1-token 符号，喂给 LLM 前压缩上下文，原文可逐字还原。当用户要压缩中文prompt/上下文/古籍语料、降低 token 成本、或做可逆中文编码时使用。
agent_created: true
---

# CJK Token Saver

中文版 caveman：**少用 token 办更多事，原文还能一字不差地拿回来。**

用自带 305 条高频短语码表，把「正义曰」「财官五行」这类高频词替换成单个 1-token 符号。适合喂给 LLM 前压缩长中文上下文——prompt 变短，回答照旧，需要时用 `decompress` 无损还原。

## 何时用

- 中文 prompt / 上下文太长，想省 token 成本
- 长中文语料（古籍、文档、对话）预处理
- 需要「压缩后还能逐字还原」的可逆场景
- 不要用于：需要模型理解短语语义的推理任务（压缩后语义符号对模型是噪声，见下）

## 核心工作流

### 1. 估算收益（不改动文件）
```bash
python scripts/saver.py stats --input 原文.txt
```
输出 `char_ratio`（字符级省幅）。**注意：这是字符比，不是 token 比**；真实 token 收益要用目标模型的 tokenizer 复核。

### 2. 压缩
```bash
python scripts/saver.py compress --input 原文.txt --output 压缩.txt --report report.json
```
`report.json` 是机器可读产物（schema `cjk-token-saver/1`），含字数、省幅、码表版本。

### 3. 无损还原
```bash
python scripts/saver.py decompress --input 压缩.txt --output 还原.txt
```

### 4. 自证无损
```bash
python scripts/saver.py roundtrip --input 原文.txt
```
`lossless: true` 才算通过。

## 关键约束（不可违反）

1. **字节级无损**：读写统一 `newline=""`，Windows CRLF 不能被文本模式改写。自检已覆盖。
2. **保护字不替换**：乾坤艮兑震巽坎离（含「乾」，繁转简时会误并为「干」）永不参与短语替换。
3. **码字冲突转义**：原文里出现码字或转义符 `¤` 时自动转义，解码还原——自检已覆盖。
4. **只承诺字符省幅**：token 省幅必须由调用方用实际 tokenizer 验证；不要对下游任务准确率做未经测量的承诺。
5. **推理任务慎用**：压缩后的符号对 LLM 是语义噪声。本工具定位是「传得省、还原准」，不是「压缩后直接推理」。

## 与 caveman / rtk 的区别

caveman 用 prompt + 本地 proxy 让 agent「少说话」；rtk 在 CLI 命令层压缩输出。本工具做的是**中文短语级可逆编码**：针对中文高频多字词，且保证可还原。三者可叠加使用。

## 自检

```bash
python tests/self_check.py
```
13 项，全绿才算可用。

## 详细文档

- `references/how-it-works.md`：码表结构、转义机制、收益口径
- `references/integration.md`：如何接入 LLM 调用链、tokenizer 复核方法
