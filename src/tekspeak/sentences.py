"""Split reader text into sentences, keeping each sentence's place in the text so it can be highlighted."""
from __future__ import annotations

import re
from dataclasses import dataclass

MAX_SENTENCE = 400   # very long sentences are cut at a comma or space so each piece synthesises quickly

ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "mt", "vs", "etc", "e.g", "i.e", "eg", "ie", "no", "fig",
    "al", "inc", "ltd", "co", "corp", "dept", "est", "approx", "apt", "ave", "blvd", "rd", "sgt", "capt", "gen",
    "col", "lt", "rev", "hon", "gov", "sen", "rep", "a.m", "p.m", "am", "pm", "u.s", "u.k", "ph.d", "b.a", "m.a",
}

_END = re.compile(r"[.!?\u2026]+[\"\u201d\u2019'\)\]]*")


@dataclass(frozen=True)
class Sentence:
    text: str
    start: int   # character offset in the reader text
    end: int


def _is_abbrev(text: str, dot_pos: int) -> bool:
    """True if the '.' at dot_pos ends an abbreviation or an initial (not a sentence)."""
    j = dot_pos
    while j > 0 and (text[j - 1].isalnum() or text[j - 1] == "."):
        j -= 1
    word = text[j:dot_pos].lower()
    if not word:
        return False
    if word in ABBREVIATIONS:
        return True
    if len(word) == 1 and word.isalpha():      # initials: "J. R. R. Tolkien"
        return True
    return False


def _split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    pieces = []
    while end - start > MAX_SENTENCE:
        window = text[start:start + MAX_SENTENCE]
        cut = max(window.rfind(", "), window.rfind("; "), window.rfind(": "))
        if cut < MAX_SENTENCE // 3:
            cut = window.rfind(" ")
        if cut < MAX_SENTENCE // 3:
            cut = MAX_SENTENCE - 1
        pieces.append((start, start + cut + 1))
        start = start + cut + 1
        while start < end and text[start].isspace():
            start += 1
    if start < end:
        pieces.append((start, end))
    return pieces


def split_sentences(text: str) -> list[Sentence]:
    """Sentences in reading order. Line breaks always end a sentence; '.', '!' and '?' end one when followed
    by a space (or the end) and not part of an abbreviation, an initial or a decimal number."""
    out: list[Sentence] = []

    def add(a: int, b: int) -> None:
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a >= b or not any(c.isalnum() for c in text[a:b]):
            return
        for s, e in _split_long(text, a, b):
            while e > s and text[e - 1].isspace():
                e -= 1
            if e > s:
                out.append(Sentence(text[s:e], s, e))

    n = len(text)
    seg_start = 0
    i = 0
    while i < n:
        c = text[i]
        if c == "\n":
            add(seg_start, i)
            seg_start = i + 1
            i += 1
            continue
        m = _END.match(text, i)
        if m and c in ".!?\u2026":
            j = m.end()
            after_ok = j >= n or text[j].isspace() or text[j] in "\"\u201c("
            if after_ok:
                if c == "." and m.group(0).startswith(".") and _is_abbrev(text, i):
                    i = j
                    continue
                # decimal like "3.5" never matches after_ok with a digit right after; fine
                k = j
                while k < n and text[k] in " \t":
                    k += 1
                # a lowercase continuation after '.' usually means it was not a sentence end ("etc. and")
                add(seg_start, j)
                seg_start = j
                i = j
                continue
            i = j
            continue
        i += 1
    add(seg_start, n)
    return out


def sentence_at(sentences: list[Sentence], pos: int) -> int:
    """Index of the sentence containing (or nearest after) character position pos; -1 if none."""
    if not sentences:
        return -1
    for idx, s in enumerate(sentences):
        if pos < s.end:
            return idx
    return len(sentences) - 1
