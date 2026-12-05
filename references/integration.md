# 接入 LLM 调用链

## 典型流程

```
原始中文上下文 → [compress] → 压缩文本 → LLM → 回答
                                         ↓
                              需要原文时 → [decompress]
```

## 两种用法

### A. 只压缩输入（安全）

把长中文 material 压缩后放进 prompt，让模型基于压缩文本回答。适合：
- 检索 / RAG 的 passage 预压缩
- 长文档摘要（不要求逐字引用原文）

风险：模型看到的短语是符号，无法做字词级推理。实测在问答类任务上完整上下文掉点约 3 点（不显著），但不保证所有任务都如此。

### B. 压缩传输 + 解码后使用（无损）

把压缩文本当作「传输格式」，到达使用端先 `decompress` 还原，再把原文交给 LLM。适合：
- 上下文在多个 agent / 工具间传递，链路成本敏感
- 需要最终逐字还原（合同、古籍、代码注释）

这条路径完全无损，对下游任务零影响。

## Tokenizer 复核方法

不要只信字符省幅。用目标 tokenizer 实测：

```python
# 以 tiktoken 为例
import tiktoken
enc = tiktoken.encoding_for_model("gpt-4o")
raw = open("article.txt", encoding="utf-8").read()
code = open("short.txt", encoding="utf-8").read()
n_raw = len(enc.encode(raw))
n_code = len(enc.encode(code))
print(f"token 省幅 {1 - n_code/n_raw:.1%}")
```

国产模型（Qwen / GLM / DeepSeek）用各自的 `tokenizer.json` + `transformers.AutoTokenizer`。实测码字在五个 tokenizer 上均为 1 token，但短语本身的 token 数不同，所以收益因模型而异。

## 与 caveman / rtk 叠加

- **caveman**：在 agent prompt 层约束「少说话、工具输出更短」，并在 proxy 层压缩工具输出。
- **rtk**：在 CLI 命令层（`git diff`、`cat` 等）压缩输出。
- **cjk-token-saver**：在文本层做短语级可逆编码。

三者作用于不同层，可以叠加。但注意：如果 caveman 的 proxy 会把压缩文本再处理一遍，需确认不会破坏转义序列。

## 无损验证清单

上线前建议每次都跑：

```bash
python scripts/saver.py roundtrip --input 你的语料   # lossless: true
```

特别验证：
1. CRLF / CR 混合换行的文件
2. 含码字字符 `À Á Â Ã Ä` 的原文
3. 含转义符 `¤` 的原文
4. 含保护字「乾」的繁体文本

自检 fixture 已覆盖以上四种。
