"""Turn text into words the neural voice can pronounce: numbers, money, dates, times, symbols, abbreviations.

The Kokoro lexicon in sherpa-onnx 2.x has no number support, so "42" would be skipped. Everything here is
plain Python, no extra libraries (num2words is LGPL, so it is not used).
"""
from __future__ import annotations

import re
import unicodedata

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
SCALES = [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (10**3, "thousand")]

ORDINAL_SPECIAL = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
                   "nine": "ninth", "twelve": "twelfth"}

ABBREV = {
    "mr": "mister", "mrs": "missus", "ms": "miss", "dr": "doctor", "prof": "professor", "st": "saint",
    "jr": "junior", "sr": "senior", "vs": "versus", "etc": "et cetera", "e.g": "for example",
    "i.e": "that is", "approx": "approximately", "dept": "department", "no.": "number", "fig": "figure",
    "inc": "incorporated", "ltd": "limited", "govt": "government",
}

SYMBOLS = {"&": " and ", "%": " percent ", "@": " at ", "+": " plus ", "=": " equals ", "°": " degrees ",
           "€": " euros ", "£": " pounds ", "¥": " yen ", "¢": " cents ", "/": " ", "\\": " ", "_": " ",
           "~": " ", "|": " ", "*": " ", "#": " number ", "§": " section ", "½": " one half ",
           "¼": " one quarter ", "¾": " three quarters "}

CURRENCY = {"$": ("dollar", "cent"), "€": ("euro", "cent"), "£": ("pound", "penny"), "¥": ("yen", "")}


def number_words(n: int) -> str:
    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return TENS[t] + ("-" + ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return ONES[h] + " hundred" + (" and " + number_words(r) if r else "")
    for scale, name in SCALES:
        if n >= scale:
            q, r = divmod(n, scale)
            return number_words(q) + " " + name + ((" " if r >= 100 else " and ") + number_words(r) if r else "")
    return " ".join(ONES[int(d)] for d in str(n))


def ordinal_words(n: int) -> str:
    words = number_words(n)
    head, sep, last = words.rpartition(" ")
    pre, dash, tail = last.rpartition("-")
    if tail in ORDINAL_SPECIAL:
        tail = ORDINAL_SPECIAL[tail]
    elif tail.endswith("y"):
        tail = tail[:-1] + "ieth"
    else:
        tail += "th"
    return head + sep + pre + dash + tail


def digits_words(s: str) -> str:
    return " ".join(ONES[int(d)] for d in s if d.isdigit())


def year_words(n: int) -> str:
    if 1100 <= n <= 1999 or (2000 <= n <= 2009) or n % 100 == 0 and 1000 <= n <= 9999:
        hi, lo = divmod(n, 100)
        if lo == 0:
            return number_words(hi) + " hundred"
        return number_words(hi) + " " + ("oh " + ONES[lo] if lo < 10 else number_words(lo))
    if 2010 <= n <= 2099:
        return "twenty " + number_words(n % 100)
    return number_words(n)


def decimal_words(s: str) -> str:
    s = s.replace(",", "")
    whole, _, frac = s.partition(".")
    out = number_words(int(whole or "0"))
    if frac:
        out += " point " + digits_words(frac)
    return out


def _currency(m: re.Match) -> str:
    sym, num = m.group(1), m.group(2).replace(",", "")
    unit, cent = CURRENCY[sym]
    whole, _, frac = num.partition(".")
    w = int(whole or "0")
    parts = []
    if w or not frac:
        parts.append(f"{number_words(w)} {unit}{'s' if w != 1 else ''}")
    if frac and cent:
        c = int((frac + "0")[:2])
        if c:
            plural = {"penny": "pence"}.get(cent, cent + "s")
            parts.append(f"{number_words(c)} {cent if c == 1 else plural}")
    return " and ".join(parts)


def _time(m: re.Match) -> str:
    h, mi = int(m.group(1)), int(m.group(2))
    if mi == 0:
        s = number_words(h) + (" o'clock" if not m.group(3) else "")
    elif mi < 10:
        s = f"{number_words(h)} oh {number_words(mi)}"
    else:
        s = f"{number_words(h)} {number_words(mi)}"
    if m.group(3):
        s += " " + " ".join(m.group(3).replace(".", "").upper())
    return s


def _int_with_commas(m: re.Match) -> str:
    return number_words(int(m.group(0).replace(",", "")))


def split_camel(word: str) -> str:
    """TekSpeak -> Tek Speak, so made-up compound names are read as their parts."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", word)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = t.replace("\u2019", "'").replace("\u2018", "'")
    t = re.sub(r"https?://\S+|www\.\S+", lambda m: " " + re.sub(r"[/.:=?&_-]+", " ", re.sub(r"^(?:https?://|www\.)", "", m.group(0))) + " ", t)
    t = re.sub(r"([$€£¥])\s?(\d[\d,]*(?:\.\d+)?)", _currency, t)
    t = re.sub(r"\b(\d{1,2}):(\d{2})\s*([ap]\.?m\.?)?", _time, t, flags=re.I)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: ordinal_words(int(m.group(1))), t, flags=re.I)
    t = re.sub(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b", lambda m: decimal_words(m.group(0)), t)
    t = re.sub(r"\b\d+\.\d+\b", lambda m: decimal_words(m.group(0)), t)
    t = re.sub(r"\b(1\d{3}|20\d{2})\b(?!\s*(?:dollars|percent))", lambda m: year_words(int(m.group(0))), t)
    t = re.sub(r"\d+", lambda m: number_words(int(m.group(0))) if len(m.group(0)) < 16 else digits_words(m.group(0)), t)
    t = re.sub(r"\b(" + "|".join(re.escape(k) for k in ABBREV if not k.endswith(".")) + r")\.(?=\s)",
               lambda m: ABBREV[m.group(1).lower()], t, flags=re.I)
    t = re.sub(r"\b(e\.g|i\.e)\.", lambda m: ABBREV[m.group(1).lower()], t, flags=re.I)
    t = re.sub(r"\bTek(?=[A-Z]|\b)", "tech", t)          # TekTribe names: "TekSpeak" -> "teck Speak"
    t = re.sub(r"\b[A-Za-z]*[a-z][A-Z][A-Za-z]*\b", lambda m: split_camel(m.group(0)), t)
    for sym, rep in SYMBOLS.items():
        t = t.replace(sym, rep)
    # letters with accents that are not in the lexicon: drop the accent (Napištu -> Napistu)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    t = re.sub(r"[ \t]+", " ", t)
    return t.strip()
