#!/usr/bin/env python3
"""cjk-token-saver 基准：多份中文语料 x 5 tokenizer 实测省幅。

口径与 CJK-CTX 五模型验证报告一致：
- HF: add_special_tokens=False
- tiktoken: disallowed_special=()
不含 BOS/EOS。码表成本不计（自带固定码表，一次加载）。

用法（仓库根目录）：
    pip install tiktoken tokenizers
    python bench_token_saver.py

语料：把你自己的中文语料 .txt 放到 ./corpus/（不随仓库分发），或用
--corpus 指定任意目录；另有 2 段内联现代白话作对照。
tokenizer：cl100k/o200k 用 tiktoken；Qwen/GLM/DeepSeek 需把各自的
tokenizer.json 放到 ./tokenizers/（约 35MB，不随仓库分发）。缺失自动跳过。

页面 docs/benchmark.html 是维护者用完整古籍语料（128 万字符）跑出的结果，
本脚本用于你在自己的语料上复现同样的方法。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from codec import ReversibleCodec, load_default_table  # noqa: E402

import tiktoken
from tokenizers import Tokenizer

TOKDIR = ROOT / "tokenizers"

# 内联现代语料（不依赖外部文件），重复到约 3000-4000 字以减少短文本噪声
MODERN_TEXTS = {
    "现代白话样段": (
        "人工智能技术的发展正在改变人们的工作方式。我们需要理解这些变化带来的机遇与挑战，"
        "并且在实际工作中合理运用新的工具。通过持续学习和实践，每个人都能找到适合自己的方法。"
        "重要的是保持开放的心态，勇于尝试新事物，同时也要保持批判性思维。"
        "面对快速变化的环境，唯有不断学习才能跟上时代的步伐。"
    ) * 20,
    "现代技术说明": (
        "本工具用于将高频短语映射为单个符号，从而减少文本的 token 数量。"
        "使用时需要指定输入文件和输出文件，程序会自动加载默认码表并执行压缩。"
        "如果需要还原原文，可以调用解压命令。整个过程是可逆的，不会丢失任何信息。"
        "码字选用在常见分词器中占一个 token 的符号，以保证真实节省。"
    ) * 20,
}

HF_MODELS = {"qwen": "Qwen2.5", "glm": "GLM-4", "deepseek": "DeepSeek-V3"}
TOK_LABEL = {"cl100k_base": "GPT-4o / cl100k", "o200k_base": "GPT-4o / o200k", **HF_MODELS}


def build_tokenizers() -> dict:
    toks = {name: tiktoken.get_encoding(name) for name in ["cl100k_base", "o200k_base"]}
    for name in HF_MODELS:
        p = TOKDIR / f"{name}.json"
        if p.exists():
            toks[name] = Tokenizer.from_file(str(p))
        else:
            print(f"[skip] {name}: 缺少 {p.relative_to(ROOT)}（下载后纳入基准）")
    return toks


def count_tokens(text: str, toks: dict) -> dict[str, int]:
    out = {}
    for name, enc in toks.items():
        if name.startswith(("cl100k", "o200k")):
            out[name] = len(enc.encode(text, disallowed_special=()))
        else:
            out[name] = len(enc.encode(text, add_special_tokens=False).ids)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="cjk-token-saver 五模型基准")
    ap.add_argument("--corpus", default=str(ROOT / "corpus"), help="语料目录（.txt），默认 ./corpus")
    args = ap.parse_args()
    corpus_dir = Path(args.corpus)

    table = load_default_table()
    codec = ReversibleCodec(symbols=table.code_symbols(), protected=table.protected, escape=table.escape)
    codec._phrases = table.phrases

    corpus_files = sorted(corpus_dir.glob("*.txt")) if corpus_dir.exists() else []
    def _read_keep_nl(path: Path) -> str:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()

    docs = [(p.stem, _read_keep_nl(p)) for p in corpus_files]
    docs += list(MODERN_TEXTS.items())
    toks = build_tokenizers()
    if not corpus_files:
        print(f"[note] {corpus_dir} 无 .txt，只用内联现代语料；放自己的语料进去可测真实省幅")

    results = []
    print(f"语料数 {len(docs)} · tokenizer 数 {len(toks)}")
    for name, raw in docs:
        code, out_table = codec.encode(raw)
        back = codec.decode(code, out_table)
        assert back == raw, f"无损失败: {name}"
        raw_t = count_tokens(raw, toks)
        code_t = count_tokens(code, toks)
        savings = {k: round(1 - code_t[k] / max(raw_t[k], 1), 4) for k in raw_t}
        results.append({
            "name": name, "chars": len(raw), "coded_chars": len(code),
            "char_ratio": round(1 - len(code) / max(len(raw), 1), 4),
            "lossless": back == raw, "raw_tokens": raw_t, "coded_tokens": code_t,
            "token_savings": savings,
        })
        avg = sum(savings.values()) / len(savings)
        print(f"  {name:<16} {len(raw):>7}字 字符省 {results[-1]['char_ratio']*100:>6.2f}% token省均 {avg*100:>6.2f}%")

    summary = {}
    for k, label in TOK_LABEL.items():
        if k not in toks:
            continue
        vals = [r["token_savings"][k] for r in results]
        sv = sorted(vals)
        summary[k] = {
            "mean": round(sum(vals) / len(vals), 4), "median": round(sv[len(sv) // 2], 4),
            "min": round(sv[0], 4), "max": round(sv[-1], 4), "label": label,
        }

    out = {
        "schema": "cjk-token-saver-bench/1",
        "method": "HF add_special_tokens=False / tiktoken disallowed_special=(); no BOS/EOS",
        "table_version": table.version, "phrases": len(table.phrases),
        "results": results, "summary": summary,
    }
    p = ROOT / "bench_token_saver.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nSUMMARY")
    for k, v in summary.items():
        print(f"  {v['label']:<18} mean {v['mean']*100:+.2f}%  median {v['median']*100:+.2f}%")
    print("saved", p)


if __name__ == "__main__":
    main()
