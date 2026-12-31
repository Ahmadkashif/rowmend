"""Read a delimited text file without losing a byte, and cut lines into cells strictly."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

SEPARATORS = ",;\t|"
OTHER = ",;\t| "        # one row may use a separator that the rest of the file does not


@dataclass(frozen=True)
class Style:
    sep: str = ","
    quote: str = '"'
    slash: bool = False     # a quote inside a cell is written \" and not ""


@dataclass(frozen=True)
class Cell:
    raw: str                # exactly as in the file
    value: str
    quoted: bool


@lru_cache(maxsize=64)
def _pattern(style: Style) -> tuple[re.Pattern, re.Pattern]:
    q, s = re.escape(style.quote), re.escape(style.sep)
    inside = rf"(?:[^{q}\\]|\\.)*" if style.slash else rf"(?:[^{q}]|{q}{q})*+"
    return re.compile(rf"{q}({inside}){q}(?={s}|\Z)", re.S), re.compile(rf"(?!{q})[^{s}]*", re.S)


def cells(line: str, style: Style) -> list[Cell] | None:
    """The cells of one record, or None when a quote is out of place."""
    if style.quote not in line:
        return [Cell(c, c, False) for c in line.split(style.sep)]
    quoted, plain = _pattern(style)
    out, i, n = [], 0, len(line)
    while True:
        m = quoted.match(line, i)
        if m:
            q = style.quote
            v = re.sub(r"\\(.)", r"\1", m[1], flags=re.S) if style.slash else m[1].replace(q + q, q)
            out.append(Cell(m[0], v, True))
        else:
            m = plain.match(line, i)
            if not m:
                return None
            out.append(Cell(m[0], m[0], False))
        i = m.end()
        if i >= n:
            return out
        i += 1                      # the separator
        if i == n:
            return out + [Cell("", "", False)]


def write(value: str, style: Style) -> str:
    """One cell as text, always in quotes."""
    q = style.quote
    return q + (value.replace("\\", "\\\\").replace(q, "\\" + q) if style.slash else value.replace(q, q + q)) + q


def decode(data: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig" if data[:3] == b"\xef\xbb\xbf" else "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            pass
    raise AssertionError("latin-1 reads anything")


def split_lines(text: str) -> tuple[list[str], list[str]]:
    """Lines and the line ends that follow them."""
    end = r"\r\n|\n" if "\n" in text else r"\r"
    parts = re.split(f"({end})", text)
    lines, ends = parts[0::2], parts[1::2] + [""]
    if len(lines) > 1 and lines[-1] == "":
        lines.pop(), ends.pop()
    return lines, ends


def guess(lines: list[str]) -> tuple[Style, int, float]:
    """The style under which most lines have the same number of cells. Also that number, and the share of lines."""
    some = [x for x in lines[:400] if x.strip()]
    best = (Style(), 1, 0.0)
    top = -1.0
    for sep in SEPARATORS + " ":
        for quote in "\"'":
            for slash in (False, True):
                if quote == "'" and not any(re.search(rf"(?:^|{re.escape(sep)})'", x) for x in some):
                    continue
                if slash and not any("\\" + quote in x for x in some):
                    continue
                st = Style(sep, quote, slash)
                got = Counter(len(c) for c in (cells(x, st) for x in some) if c)
                if not got:
                    continue
                n, k = max(got.items(), key=lambda t: (t[1] * (t[0] > 1), t[0]))
                share = k / max(len(some), 1)
                score = share * (1 - 1 / n) - (0.15 if sep == " " else 0) - (0.01 if quote == "'" else 0) - (0.01 if slash else 0)
                if n > 1 and score > top + 1e-9:
                    top, best = score, (st, n, share)
    return best
