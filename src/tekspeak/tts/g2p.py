"""Pronunciation for the offline neural voice, without espeak-ng (GPL-3.0).

sherpa-onnx 2.x looks English words up in Kokoro's lexicon files and silently skips words it does not know.
So TekSpeak does the lookup itself: normalise the text, find each word in the lexicon, fall back to word
endings (-s, -ed, -ing, ...), split compounds, and as a last resort spell the word out letter by letter.
The result is handed to sherpa-onnx as ready-made phoneme tokens.
"""
from __future__ import annotations

import re
from pathlib import Path

from .normalize import normalize

PUNCT = set(';:,.!?…"“”()')

LETTER_NAMES = {
    "a": "ˈA", "b": "bˈi", "c": "sˈi", "d": "dˈi", "e": "ˈi", "f": "ˈɛf", "g": "ʤˈi", "h": "ˈAʧ",
    "i": "ˈI", "j": "ʤˈA", "k": "kˈA", "l": "ˈɛl", "m": "ˈɛm", "n": "ˈɛn", "o": "ˈO", "p": "pˈi",
    "q": "kjˈu", "r": "ˈɑɹ", "s": "ˈɛs", "t": "tˈi", "u": "jˈu", "v": "vˈi", "w": "dˈʌbəljˌu",
    "x": "ˈɛks", "y": "wˈI", "z": "zˈi",
}

# (suffix, letters dropped, letters added to make the stem, phonemes appended, kind)
SUFFIXES = [
    ("iness", 5, "y", "inəs", "plain"),
    ("ies", 3, "y", "z", "plural"),
    ("ied", 3, "y", "d", "past"),
    ("ily", 3, "y", "li", "plain"),
    ("es", 2, "", "z", "plural"),
    ("s", 1, "", "z", "plural"),
    ("ed", 2, "", "d", "past"),
    ("ed", 1, "", "d", "past"),
    ("ing", 3, "", "ɪŋ", "plain"),
    ("ing", 3, "e", "ɪŋ", "plain"),
    ("ly", 2, "", "li", "plain"),
    ("er", 2, "", "əɹ", "plain"),
    ("er", 1, "", "əɹ", "plain"),
    ("est", 3, "", "əst", "plain"),
    ("ness", 4, "", "nəs", "plain"),
    ("ment", 4, "", "mənt", "plain"),
]

_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*|[,;:.!?…\"“”()—–-]")


class Lexicon:
    def __init__(self, paths: list[Path]):
        self.words: dict[str, str] = {}
        for p in paths:
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.rstrip("\n").split(" ")
                    if len(parts) >= 2:
                        self.words.setdefault(parts[0].lower(), "".join(parts[1:]))

    @staticmethod
    def _plural(stem: str) -> str:
        if stem.endswith(("s", "z", "ʃ", "ʒ", "ʧ", "ʤ")):
            return stem + "ᵻz"
        if stem.endswith(("p", "t", "k", "f", "θ")):
            return stem + "s"
        return stem + "z"

    @staticmethod
    def _past(stem: str) -> str:
        if stem.endswith(("t", "d")):
            return stem + "ᵻd"
        if stem.endswith(("p", "k", "f", "θ", "ʃ", "s", "ʧ")):
            return stem + "t"
        return stem + "d"

    def pronounce(self, word: str, depth: int = 0) -> str | None:
        w = word.lower()
        hit = self.words.get(w)
        if hit:
            return hit
        if "'" in w and depth < 2:
            base, _, tail = w.rpartition("'")
            stem = self.pronounce(base.replace("'", ""), depth + 1)
            if stem:
                if tail == "s":
                    return self._plural(stem) if not base.endswith("s") else stem
                extra = {"t": "t", "ll": "l", "d": "d", "ve": "v", "re": "ɹ", "m": "m"}.get(tail)
                return stem + extra if extra else stem
        if depth > 2 or len(w) < 3:
            return None
        for suf, drop, add, phon, kind in SUFFIXES:
            if w.endswith(suf) and len(w) - drop >= 2:
                stem = w[: len(w) - drop] + add
                base = self.words.get(stem)
                if base is None and len(stem) > 3 and stem[-1] == stem[-2]:   # stopp -> stop
                    base = self.words.get(stem[:-1])
                if base:
                    if kind == "plural":
                        return self._plural(base)
                    if kind == "past":
                        return self._past(base)
                    return base + phon
        for i in range(len(w) - 3, 2, -1):                                  # textbook -> text + book
            a, b = self.words.get(w[:i]), self.words.get(w[i:])
            if a and b:
                return a + b
        return None

    @staticmethod
    def spell(word: str) -> str:
        return " ".join(LETTER_NAMES[c] for c in word.lower() if c in LETTER_NAMES)


def text_to_tokens(text: str, lex: Lexicon, valid: set[str] | None = None) -> tuple[list[str], list[str]]:
    """Return (phoneme tokens, words that had to be spelled out)."""
    out: list[str] = []
    spelled: list[str] = []

    def space() -> None:
        if out and out[-1] != " ":
            out.append(" ")

    for m in _TOKEN.finditer(normalize(text)):
        tok = m.group(0)
        if tok[0].isalpha():
            ph = lex.pronounce(tok)
            if ph is None:
                ph = lex.spell(tok)
                spelled.append(tok)
            space()
            out.extend(ch for ch in ph if valid is None or ch in valid)
        elif tok in ("-", "–", "—"):
            continue
        else:
            while out and out[-1] == " ":
                out.pop()
            p = "," if tok in "—–" else tok
            if p in ("“", "”"):
                continue
            out.append(p)
    while out and out[-1] == " ":
        out.pop()
    return out, spelled


def load_tokens(path: Path) -> set[str]:
    toks: set[str] = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        sym, _, _idx = line.rpartition(" ")
        if sym:
            toks.add(sym)
    return toks
