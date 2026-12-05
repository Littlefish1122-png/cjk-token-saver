"""可逆中文压缩器：把高频多字词映射为单个符号，保留原文可完全还原。

设计要点（针对中文/古籍场景）：
1. 无损可逆：替换表随压缩结果输出，decode 可逐字还原。
2. 码字可切换：默认私用区（兼容旧表），可选 1-token 安全符号（真实省 token）。
3. 保护字：默认保护「乾」等极易被繁简工具误并的字，绝不参与替换。
4. 线性编码：trie 最长匹配，O(len(text) * max_ngram)，避免 O(词表×文本)。
5. 零依赖：仅用标准库，便于作为 MCP / CLI / 库三种形态分发。
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

# 这些字一旦被替换/归一化就会改变原意，默认排除在替换之外
DEFAULT_PROTECTED = frozenset("乾坤艮兑震巽坎离")

PUA_START = 0xE000
PUA_END = 0xF8FF
MAX_SYMBOLS = PUA_END - PUA_START + 1
DEFAULT_ALPHABET = "pua"

# 转义符：原文本身含有码字时，用「转义符 + 原字符」表示字面量，保证可逆。
# 选 1-token 且中文文本里几乎不出现的符号，冲突代价只有 +1 token/处；
# 若这些都被占用（自定义码字空间），回退到私用区字符。
DEFAULT_ESCAPE = "¤"
ESCAPE_CANDIDATES = ("¤", "¦", "‡", "¶", "§", "÷", "þ", "Þ", "Ø", "Å", "Æ", "\ue000", "\U000f0000")


def symbols_for(alphabet: str) -> list[str]:
    if alphabet == "pua":
        return [chr(PUA_START + i) for i in range(MAX_SYMBOLS)]
    raise ValueError(f"未知码字空间: {alphabet}；自定义码字请直接传 symbols=")


@dataclass
class CodecTable:
    """序列化后的替换表。version 供后续格式升级使用。

    alphabet 标识码字来源；symbols 非空时为显式码字（1-token 方案），
    为空则按 alphabet=='pua' 从 PUA_START 推导，兼容 v1 旧表。
    escape 是转义符：原文里出现的码字会被编码成 escape+字符，解码时还原。
    """
    version: int
    phrases: list[str]          # 下标 i 对应 symbols[i]
    protected: list[str]
    alphabet: str = DEFAULT_ALPHABET
    symbols: list[str] | None = None
    escape: str | None = DEFAULT_ESCAPE

    def code_symbols(self) -> list[str]:
        if self.symbols:
            return self.symbols[: len(self.phrases)]
        return symbols_for(self.alphabet)[: len(self.phrases)]

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> "CodecTable":
        d = json.loads(raw)
        return cls(
            version=d["version"],
            phrases=d["phrases"],
            protected=d["protected"],
            alphabet=d.get("alphabet", DEFAULT_ALPHABET),
            symbols=d.get("symbols"),
            escape=d.get("escape", DEFAULT_ESCAPE),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "CodecTable":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))


def default_table_path() -> Path:
    """Skill 自带码表路径（独立分发，无外部依赖）。"""
    return Path(__file__).resolve().parent.parent / "data" / "default_table.json"


def load_default_table() -> CodecTable:
    return CodecTable.load(default_table_path())


class _TrieNode:
    __slots__ = ("next", "phrase_idx")

    def __init__(self) -> None:
        self.next: dict[str, "_TrieNode"] = {}
        self.phrase_idx: int | None = None


class ReversibleCodec:
    """基于语料统计的高频短语可逆压缩。

    用法：
        codec = ReversibleCodec(ngram=(2, 6), min_count=3)
        codec.fit(corpus)                       # 从语料学习短语表
        code, table = codec.encode(text)
        assert codec.decode(code, table) == text
    """

    def __init__(
        self,
        ngram: tuple[int, int] = (2, 6),
        min_count: int = 3,
        max_phrases: int = 4000,
        protected: Iterable[str] = DEFAULT_PROTECTED,
        alphabet: str = DEFAULT_ALPHABET,
        symbols: Iterable[str] | None = None,
        escape: str | None = None,
    ) -> None:
        self.ngram = ngram
        self.min_count = min_count
        self.max_phrases = max_phrases
        self.protected = frozenset(protected)
        self.alphabet = alphabet
        self.symbols = list(symbols) if symbols is not None else None
        self.escape = escape
        self._phrases: list[str] = []
        self._root: _TrieNode | None = None

    @property
    def capacity(self) -> int:
        return len(self.symbols) if self.symbols is not None else MAX_SYMBOLS

    def _candidates(self, text: str) -> Iterable[str]:
        lo, hi = self.ngram
        n = len(text)
        for size in range(lo, hi + 1):
            for i in range(n - size + 1):
                piece = text[i:i + size]
                if any(ch in self.protected for ch in piece):
                    continue
                if any(not ("\u4e00" <= ch <= "\u9fff") for ch in piece):
                    continue
                yield piece

    def fit(self, corpus: Iterable[str]) -> "ReversibleCodec":
        counter: Counter[str] = Counter()
        for doc in corpus:
            counter.update(self._candidates(doc))

        # 收益 = (len(phrase) - 1) * count，优先保留省得最多的短语
        ranked = sorted(
            (p for p, c in counter.items() if c >= self.min_count),
            key=lambda p: ((len(p) - 1) * counter[p], len(p), counter[p]),
            reverse=True,
        )
        # 去掉被更长短语完全包含的短短语，避免嵌套替换歧义
        chosen: list[str] = []
        limit = min(self.max_phrases, self.capacity)
        for phrase in ranked[: limit * 3]:
            if any(phrase in longer for longer in chosen):
                continue
            chosen.append(phrase)
            if len(chosen) >= limit:
                break
        self._phrases = chosen
        return self

    def _build_trie(self, phrases: list[str]) -> _TrieNode:
        root = _TrieNode()
        for i, phrase in enumerate(phrases):
            node = root
            for ch in phrase:
                child = node.next.get(ch)
                if child is None:
                    child = _TrieNode()
                    node.next[ch] = child
                node = child
            node.phrase_idx = i
        return root

    def encode(self, text: str) -> tuple[str, CodecTable]:
        if not self._phrases:
            raise RuntimeError("尚未 fit，或词表为空")
        phrases = self._phrases[: self.capacity]
        syms = self.symbols if self.symbols is not None else symbols_for(self.alphabet)[: len(phrases)]
        symset = set(syms)

        # 转义符：必须与码字空间不相交，否则「字面量」和「码字」无法区分
        esc = self.escape or next((c for c in ESCAPE_CANDIDATES if c not in symset), "")
        if not esc:
            raise ValueError("找不到可用的转义符，请显式传 escape=")
        if esc in symset:
            raise ValueError(f"转义符 {esc!r} 与码字空间冲突，请换一个 escape=")

        # 码字按长度分组：单字符码字（safe1）走快路径，定长多字符（multi4）按长度匹配
        code_lens = sorted({len(s) for s in syms}, reverse=True)

        def code_len_at(s: str, i: int) -> int:
            for L in code_lens:
                if i + L <= len(s) and s[i:i + L] in symset:
                    return L
            return 0

        root = self._build_trie(phrases)
        out: list[str] = []
        n = len(text)
        i = 0
        while i < n:
            # 1) 原文自带的转义符：转义成两份，解码时还原成一份
            if text[i] == esc:
                out.append(esc + esc)
                i += 1
                continue
            # 2) 原文自带的码字：逐字符加转义，避免与短语替换混淆
            hit = code_len_at(text, i)
            if hit:
                out.extend(esc + ch for ch in text[i:i + hit])
                i += hit
                continue
            # 3) 正常短语最长匹配
            node = root
            best_end = -1
            best_idx = -1
            j = i
            while j < n and node.next:
                child = node.next.get(text[j])
                if child is None:
                    break
                node = child
                j += 1
                if node.phrase_idx is not None:
                    best_end = j
                    best_idx = node.phrase_idx
            if best_idx >= 0:
                out.append(syms[best_idx])
                i = best_end
            else:
                out.append(text[i])
                i += 1
        table = CodecTable(
            version=3,
            phrases=phrases,
            protected=sorted(self.protected),
            alphabet=self.alphabet,
            symbols=None if self.symbols is None else syms,
            escape=esc,
        )
        return "".join(out), table

    @staticmethod
    def decode(code: str, table: CodecTable) -> str:
        syms = table.code_symbols()
        reverse = {s: p for s, p in zip(syms, table.phrases)}
        esc = table.escape or ""

        # 含转义符时走通用路径：转义符 + 一字符 = 字面量
        if esc and esc in code:
            lengths = sorted({len(s) for s in syms}, reverse=True)
            out: list[str] = []
            i = 0
            n = len(code)
            while i < n:
                if code[i] == esc:
                    if i + 1 < n:
                        out.append(code[i + 1])
                    else:  # 损坏的尾部转义符，原样保留
                        out.append(esc)
                    i += 2
                    continue
                for L in lengths:
                    if i + L <= n and code[i:i + L] in reverse:
                        out.append(reverse[code[i:i + L]])
                        i += L
                        break
                else:
                    out.append(code[i])
                    i += 1
            return "".join(out)

        # 单字符码字：逐字符查表（快路径，兼容 v1/v2）
        if syms and all(len(s) == 1 for s in syms):
            return "".join(reverse.get(ch, ch) for ch in code)
        # 多字符码字：按长度分组，长码字优先（前缀无关时等价，此处额外防御）
        lengths = sorted({len(s) for s in syms}, reverse=True)
        out = []
        i = 0
        n = len(code)
        while i < n:
            matched = False
            for L in lengths:
                if i + L <= n and code[i:i + L] in reverse:
                    out.append(reverse[code[i:i + L]])
                    i += L
                    matched = True
                    break
            if not matched:
                out.append(code[i])
                i += 1
        return "".join(out)

    @staticmethod
    def stats(raw: str, code: str) -> dict:
        """字符级统计。生产评估必须使用真实 tokenizer 的 token 计数。"""
        cjk = lambda s: sum("\u4e00" <= ch <= "\u9fff" for ch in s)
        return {
            "raw_chars": len(raw),
            "coded_chars": len(code),
            "raw_cjk": cjk(raw),
            "coded_cjk": cjk(code),
            "char_ratio": round(1 - len(code) / max(len(raw), 1), 4),
        }
