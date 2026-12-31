"""What does a cell of this column usually look like? Learned only from the rows that already fit."""
from __future__ import annotations

import math
from collections import Counter, defaultdict

SIZE = {"0": 10, "a": 26, "A": 26, "w": 60}


def kind(c: str) -> str:
    if c.isdigit():
        return "0"
    if c.isalpha():
        return ("a" if c.islower() else "A") if c.isascii() else "w"
    return c


class _Kinds(dict):
    def __missing__(self, code: int) -> str:
        self[code] = k = kind(chr(code))
        return k


_KINDS = _Kinds()


def shape(v: str) -> str:
    return v.translate(_KINDS)


class Steps:
    """How often one kind of character follows another, with the start and the end of the cell."""

    def __init__(self):
        self.n = defaultdict(Counter)
        self.total = Counter()

    def add(self, s: str) -> None:
        a = "^"
        for b in s + "$":
            self.n[a][b] += 1
            self.total[a] += 1
            a = b


class Column:
    def __init__(self, everywhere: Steps):
        self.values, self.shapes, self.steps, self.every = Counter(), Counter(), Steps(), everywhere
        self.rows = self.quoted = self.filled = 0

    def add(self, value: str, quoted: bool) -> None:
        self.rows += 1
        self.values[value] += 1
        s = shape(value)
        if len(value) <= 60:
            self.shapes[s] += 1
        self.steps.add(s)
        self.every.add(s)
        if value:
            self.filled += 1
            self.quoted += quoted

    def look(self, value: str) -> float:
        """How ordinary the outline of this text is here, per step from character to character. Which letters it has does not count."""
        s = shape(value)
        walk = self.walk(s) / (len(s) + 1)
        if self.shapes[s] >= 2:
            walk = max(walk, math.log(self.shapes[s] / (self.rows + 1.0)) / (len(s) + 1))
        return walk

    def walk(self, s: str) -> float:
        walk, a = 0.0, "^"
        for b in s + "$":
            back = (self.every.n[a][b] + 0.02) / (self.every.total[a] + 2.0) if a in self.every.n else 0.01
            here = self.steps.n[a][b] if a in self.steps.n else 0
            walk += math.log((here + 2.0 * back) / (self.steps.total[a] + 2.0))
            a = b
        return walk

    def score(self, value: str, quoted: bool) -> float:
        """Log of the chance to see this text in this column."""
        n = self.rows + 1.0
        s = shape(value)
        letters = -sum(math.log(SIZE[c]) for c in s if c in SIZE)
        walk = self.walk(s)
        ways = [math.log(0.2) + walk + letters]
        if self.values[value]:
            ways.append(math.log(0.4 * self.values[value] / n))
        if len(value) <= 60 and self.shapes[s]:
            ways.append(math.log(0.4 * self.shapes[s] / n) + letters)
        top = max(ways)
        out = top + math.log(sum(math.exp(w - top) for w in ways))
        if value:
            p = (self.quoted + 0.5) / (self.filled + 1.0)
            out += math.log(p if quoted else 1 - p)
        return out


def learn(rows: list, count: int, limit: int = 4000) -> list[Column]:
    every = Steps()
    cols = [Column(every) for _ in range(count)]
    step = max(1, len(rows) // limit)
    for r in rows[::step]:
        for c, col in zip(r, cols):
            col.add(c.value, c.quoted)
    return cols


def learn_names(header_rows: list) -> Column:
    """The first line has names, not data. One loose picture for all its cells."""
    col = Column(Steps())
    for r in header_rows:
        for c in r:
            col.add(c.value, c.quoted)
    return col
