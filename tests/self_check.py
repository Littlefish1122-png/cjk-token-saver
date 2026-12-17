#!/usr/bin/env python3
"""cjk-token-saver 自检：无需 pytest，标准库即可。"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

# Windows 控制台默认 charmap 编码，print 中文会 UnicodeEncodeError。
# 3.7+ 支持 reconfigure，强制 UTF-8 输出，跨平台一致。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
SAVER = ROOT / "scripts" / "saver.py"
FIXTURE = ROOT / "tests" / "fixtures" / "sample.txt"
PY = sys.executable

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name} :: {detail}")


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(SAVER), *args], capture_output=True, text=True, encoding="utf-8")


def read_keep_newlines(p: Path) -> str:
    """等价于 read_text(newline="")，但兼容 3.13 之前的 Python。"""
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def write_keep_newlines(p: Path, text: str) -> None:
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main() -> None:
    raw = read_keep_newlines(FIXTURE)

    # 1. 码表存在且结构正确
    table = json.loads((ROOT / "data" / "default_table.json").read_text(encoding="utf-8"))
    check("码表载入", len(table["phrases"]) > 200 and len(table["symbols"]) == len(table["phrases"]),
          f"phrases={len(table['phrases'])} symbols={len(table['symbols'])}")

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        compressed = td / "c.txt"
        restored = td / "r.txt"
        report = td / "report.json"

        # 2. compress 产出
        r = run("compress", "--input", str(FIXTURE), "--output", str(compressed), "--report", str(report))
        check("compress 退出码", r.returncode == 0, r.stderr[:200])
        code = read_keep_newlines(compressed)
        check("压缩确实变短", len(code) < len(raw), f"{len(raw)} -> {len(code)}")

        # 3. report 机器可读
        rep = json.loads(report.read_text(encoding="utf-8"))
        check("report schema", rep.get("schema") == "cjk-token-saver/1")
        check("report 含统计", "stats" in rep and "char_ratio" in rep["stats"])

        # 4. decompress 无损
        r = run("decompress", "--input", str(compressed), "--output", str(restored))
        check("decompress 退出码", r.returncode == 0, r.stderr[:200])
        check("字节级无损", read_keep_newlines(restored) == raw)

        # 5. roundtrip 自证
        r = run("roundtrip", "--input", str(FIXTURE))
        check("roundtrip 退出码", r.returncode == 0, r.stdout[:200])
        rt = json.loads(r.stdout)
        check("roundtrip lossless", rt.get("lossless") is True, str(rt))

        # 6. 码字冲突转义：原文含 À/¤ 也能还原
        conflict = td / "conflict.txt"
        write_keep_newlines(conflict, "码字 À 和转义符 ¤ 都要能还原；Ã Ö ß 也是。")
        r = run("roundtrip", "--input", str(conflict))
        check("码字/转义冲突无损", r.returncode == 0 and json.loads(r.stdout).get("lossless") is True, r.stdout[:200])

        # 7. stats 独立可用
        r = run("stats", "--input", str(FIXTURE))
        check("stats 退出码", r.returncode == 0, r.stderr[:200])
        check("stats 有 char_ratio", "char_ratio" in json.loads(r.stdout).get("stats", {}))

        # 8. 保护字不被替换（乾坤等在压缩文本里应原样出现）
        check("保护字保留", all(ch in code for ch in "乾坤艮兑震巽坎离"))

    print(f"\n=== {passed} passed, {failed} failed ===")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
