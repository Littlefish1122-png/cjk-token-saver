#!/usr/bin/env python3
"""cjk-token-saver: 中文可逆 token 压缩（caveman 中文版）。

零依赖，仅标准库。用自带高频短语码表把中文长短语替换为 1-token 符号，
输出可完全还原的压缩文本 + 机器可读统计。适合喂给 LLM 前压缩中文上下文。

用法：
    python saver.py compress  --input 原文.txt --output 压缩.txt --report report.json
    python saver.py decompress --input 压缩.txt --output 还原.txt
    python saver.py stats     --input 原文.txt                       # 估算收益
    python saver.py roundtrip --input 原文.txt                       # 验证无损

码字来自 data/default_table.json（305 个高频短语，1-token 安全符号）。
原文里出现码字或转义符时自动转义，保证字节级无损。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Windows 控制台默认 charmap 编码，print 中文/码字会 UnicodeEncodeError。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codec import CodecTable, ReversibleCodec, default_table_path, load_default_table  # noqa: E402


def _read(path: str) -> str:
    # newline="" 保证 CRLF/CR 不被 Python 文本模式改写，字节级无损。
    # 用 open() 而非 Path.read_text(newline=)——后者是 3.13 才加入的参数。
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def cmd_compress(args: argparse.Namespace) -> None:
    table = load_default_table()
    codec = ReversibleCodec(symbols=table.code_symbols(), protected=table.protected, escape=table.escape)
    codec._phrases = table.phrases  # 复用自带码表，不从语料重新 fit
    raw = _read(args.input)
    code, out_table = codec.encode(raw)
    _write(args.output, code)
    report = {
        "schema": "cjk-token-saver/1",
        "table_version": out_table.version,
        "phrases_in_table": len(out_table.phrases),
        "stats": ReversibleCodec.stats(raw, code),
    }
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


def cmd_decompress(args: argparse.Namespace) -> None:
    table = load_default_table()
    code = _read(args.input)
    raw = ReversibleCodec.decode(code, table)
    _write(args.output, raw)
    print(json.dumps({"schema": "cjk-token-saver/1", "restored_chars": len(raw)}, ensure_ascii=False))


def cmd_stats(args: argparse.Namespace) -> None:
    raw = _read(args.input)
    table = load_default_table()
    codec = ReversibleCodec(symbols=table.code_symbols(), protected=table.protected, escape=table.escape)
    codec._phrases = table.phrases
    code, _ = codec.encode(raw)
    print(json.dumps({"schema": "cjk-token-saver/1", "stats": ReversibleCodec.stats(raw, code)}, ensure_ascii=False))


def cmd_roundtrip(args: argparse.Namespace) -> None:
    raw = _read(args.input)
    table = load_default_table()
    codec = ReversibleCodec(symbols=table.code_symbols(), protected=table.protected, escape=table.escape)
    codec._phrases = table.phrases
    code, out_table = codec.encode(raw)
    back = codec.decode(code, out_table)
    ok = back == raw
    result = {
        "schema": "cjk-token-saver/1",
        "lossless": ok,
        "raw_chars": len(raw),
        "coded_chars": len(code),
        "stats": ReversibleCodec.stats(raw, code),
    }
    print(json.dumps(result, ensure_ascii=False))
    if not ok:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="cjk-token-saver 中文可逆压缩")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("compress")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--report")
    p.set_defaults(func=cmd_compress)

    p = sub.add_parser("decompress")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.set_defaults(func=cmd_decompress)

    p = sub.add_parser("stats")
    p.add_argument("--input", required=True)
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("roundtrip")
    p.add_argument("--input", required=True)
    p.set_defaults(func=cmd_roundtrip)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
