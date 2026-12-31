"""Find the lines that do not fit, try every single small edit, and keep one only when it is clearly the best."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .columns import Column, learn, learn_names
from .table import OTHER, Cell, Style, cells, decode, guess, split_lines, write

# How unusual each kind of damage is taken to be, as a log chance.
COST = {"extra separator": 3.0, "missing separator": 3.0, "stray quote": 3.0, "separator inside a cell": 4.0, "other separator": 4.0, "line break inside a cell": 6.0}
MARGIN = 5.0            # the best repair must be about 150 times as likely as the next one
NAMES_MARGIN = 10.0     # the line of names has only itself to compare with
MISFIT = 20.0           # and no changed cell may look this strange for its column
LONGEST = 20000         # longer lines are reported, not repaired
NAMES = {",": "comma", ";": "semicolon", "\t": "tab", "|": "bar", " ": "space"}


@dataclass
class Repair:
    kind: str
    row: list[Cell]
    touched: list[int]      # columns that the edit changed
    score: float = 0.0
    lines: int = 1
    extra: float = 0.0


@dataclass
class Finding:
    line: int               # first line in the file, counted from 1
    lines: int
    problem: str
    before: str
    after: str | None       # None when it is left alone
    kind: str | None
    why: str
    columns: list[int] = field(default_factory=list)
    sure: float = 0.0


@dataclass
class Result:
    text: str
    findings: list[Finding]
    rows: list[list[str]]
    style: Style
    columns: int
    encoding: str
    note: str = ""


def odd(row: list[Cell], st: Style) -> bool:
    """A quote in the middle of a cell that has no quotes round it. Often harmless, sometimes the only trace of damage."""
    return any(not c.quoted and st.quote in c.raw for c in row)


def candidates(line: str, n: int, st: Style):
    """Every row of n cells that one edit can make from this line."""
    q, sep = st.quote, st.sep
    base = cells(line, st)
    if base and len(base) > n:
        extra = len(base) - n
        if extra == 1:
            for j, c in enumerate(base):
                if not c.raw:
                    yield Repair("extra separator", base[:j] + base[j + 1:], [j] if j < n else [n - 1])
        for j in range(n):                                              # one text with separators in it, but no quotes round it
            part = base[j:j + extra + 1]
            if not any(c.quoted for c in part) and sum(bool(c.raw.strip()) for c in part) > 1:
                v = sep.join(c.raw for c in part)
                yield Repair("separator inside a cell", base[:j] + [Cell(write(v, st), v, False)] + base[j + extra + 1:], [j])
    if base and len(base) == n - 1:
        for j, c in enumerate(base):
            if c.quoted:
                continue
            for p in range(len(c.raw) + 1):
                a, b = c.raw[:p], c.raw[p:]
                if q in b[:1]:
                    continue
                yield Repair("missing separator", base[:j] + [Cell(a, a, False), Cell(b, b, False)] + base[j + 1:], [j, j + 1])
    marks = [m.start() for m in re.finditer(re.escape(q), line)]
    if len(marks) <= 200:
        for p in sorted({x for m in marks for x in (m, m + 1)}):        # a separator is missing next to a quote
            if 0 < p <= len(line):
                r = cells(line[:p] + sep + line[p:], st)
                if r and len(r) == n:
                    at = line[:p]
                    j = next((i for i in range(n) if len(sep.join(c.raw for c in r[:i + 1])) >= len(at)), 0)
                    yield Repair("missing separator", r, [j, min(j + 1, n - 1)])
        for p in marks:                                                 # this quote is only a character, or does not belong
            r = cells(line[:p] + "\0" + line[p + 1:], st)
            if r and len(r) == n:
                j = next(i for i, c in enumerate(r) if "\0" in c.raw)
                v = r[j].value.replace("\0", q)
                yield Repair("stray quote", r[:j] + [Cell(write(v, st), v, r[j].quoted)] + r[j + 1:], [j])
    if not base or len(base) < n or odd(base, st):
        for other in OTHER:
            if other != sep and other in line:
                r = cells(line, Style(other, q, st.slash))
                if r and len(r) == n:
                    fixed = [Cell(write(c.value, st) if sep in c.value and not c.quoted else c.raw, c.value, c.quoted) for c in r]
                    yield Repair("other separator", fixed, list(range(n)))


def score(r: Repair, cols: list[Column], cache: dict) -> float:
    total = -COST.get(r.kind, 0.0) - r.extra
    for j, c in enumerate(r.row):
        v = c.value if r.kind != "line break inside a cell" else re.sub(r"[\r\n]+", " ", c.value)
        k = (j, v, c.quoted)
        if k not in cache:
            cache[k] = cols[j].score(v, c.quoted)
        total += cache[k]
    return total


def usual(rows: list, cols: list[Column]) -> list[float]:
    """How strange the strangest fiftieth of the good cells of each column look."""
    out = []
    pick = rows[:: max(1, len(rows) // 200)]
    for j, col in enumerate(cols):
        s = sorted(col.look(r[j].value) for r in pick)
        out.append(s[len(s) // 50])
    return out


def join(a: list[Cell], b: list[Cell], end: str, st: Style) -> Repair | None:
    """Two lines as one row, with the line break inside the cell where they meet."""
    if a[-1].quoted or b[0].quoted or not a[-1].raw or not b[0].raw:
        return None
    v = a[-1].raw + end + b[0].raw
    return Repair("line break inside a cell", a[:-1] + [Cell(write(v, st), v, False)] + b[1:], [len(a) - 1], lines=2)


def choose(options: list[Repair], cols: list[Column], low: list[float], margin: float = MARGIN) -> tuple[Repair | None, float, str]:
    cache: dict = {}
    best: dict[tuple, Repair] = {}
    for r in options:
        r.score = score(r, cols, cache)
        k = tuple(c.value for c in r.row)
        if k not in best or best[k].score < r.score:
            best[k] = r
    if not best:
        return None, 0.0, "no single small edit makes it fit"
    order = sorted(best.values(), key=lambda r: -r.score)
    top = order[0]
    lead = top.score - order[1].score if len(order) > 1 else 99.0
    if lead < margin:
        return None, lead, f"{sum(top.score - r.score < margin for r in order)} repairs are about equally likely"
    for j in top.touched:
        v = top.row[j].value
        if top.kind == "stray quote":
            v = v.replace('"', "").replace("'", "")
        v = re.sub(r"[\r\n]+", " ", v)
        if (low[j] - cols[j].look(v)) * (len(v) + 1) > MISFIT:
            return None, lead, f"the best repair would put an unusual text in column {j + 1}"
    return top, lead, ""


def mend(data: bytes, style: Style | None = None, header: bool = True) -> Result:
    text, enc = decode(data)
    lines, ends = split_lines(text)
    st, n, share = guess(lines)
    if style:
        st = style
        from collections import Counter
        n, k = Counter(len(c) for c in (cells(x, st) for x in lines[:400]) if c).most_common(1)[0]
        share = k / max(1, min(400, len(lines)))
    # First pass: which lines are fine?
    records, i = [], 0                      # (first line, how many lines, cells or None)
    while i < len(lines):
        r = cells(lines[i], st) if lines[i] else []
        if r is None or len(r) < n and lines[i].count(st.quote) % 2:            # perhaps a cell with a line break in it
            joined = lines[i]
            for k in range(1, min(50, len(lines) - i)):
                joined += ends[i + k - 1] + lines[i + k]
                if st.quote not in lines[i + k]:
                    continue
                whole = cells(joined, st)
                if whole and len(whole) == n:
                    r = whole
                    break
            else:
                k = 0
            if r and len(r) == n:
                records.append((i, k + 1, r))
                i += k + 1
                continue
        records.append((i, 1, r))
        i += 1
    good = [r for (a, k, r) in records if r and len(r) == n]
    plain = [[c.value for c in r] if r else [lines[a]] for a, k, r in records if r != []]
    if n < 2 or share < 0.6 or len(good) < 5:
        return Result(text, [], plain, st, n, enc, "The lines do not have a regular number of cells, so nothing was checked.")
    first = next((a for a, k, r in records if r != []), 0)
    body = [r for a, k, r in records if r and len(r) == n and a != first] or good
    strange = sum(odd(r, st) for r in body) <= 0.02 * len(body)     # such quotes are rare here, so look twice at each
    if strange:
        body = [r for r in body if not odd(r, st)]                  # they must not vouch for themselves
    cols = learn(body, n)
    low = usual(body, cols)
    breaks = any("\n" in v for c in cols for v in c.values)

    joined = {}                                     # record that starts a pair -> the row the pair makes
    for i in range(1, len(records) - 1):
        r = records[i][2]
        if not r or len(r) != 1 or r[0].quoted or n < 3 or i - 1 in joined or len(records[i - 1][2] or "") == 1 or len(records[i + 1][2] or "") == 1 or header and records[i - 1][0] == first:
            continue
        ways = []
        for first_, a_, b_ in ((i - 1, records[i - 1], records[i]), (i, records[i], records[i + 1])):
            mate = a_ if first_ == i - 1 else b_
            if mate[1] == 1 and mate[2] and len(mate[2]) == n and not (header and mate[0] == first) and (both := join(a_[2], b_[2], ends[a_[0]], st)):
                gain = score(both, cols, {}) - score(Repair("", mate[2], []), cols, {})
                ways.append((gain, first_, both))
        ways.sort(key=lambda w: -w[0])
        if ways and (len(ways) == 1 or ways[0][0] - ways[1][0] >= MARGIN):
            top, lead, why = choose([ways[0][2]], cols, low)
            if top:
                joined[ways[0][1]] = (top, ways[0][0] - ways[1][0] if len(ways) > 1 else 99.0)

    out, findings, rows, i = [], [], [], 0
    while i < len(records):
        if i in joined:
            top, lead = joined[i]
            a, b = records[i][0], records[i + 1][0]
            fixed = st.sep.join(c.raw for c in top.row)
            findings.append(Finding(a + 1, 2, "a piece of text is alone on a line", lines[a] + ends[a] + lines[b], fixed, top.kind, "", top.touched, round(lead, 1)))
            out.append(fixed + ends[b])
            rows.append([c.value for c in top.row])
            i += 2
            continue
        a, k, r = records[i]
        raw = "".join(x + e for x, e in zip(lines[a:a + k], ends[a:a + k]))
        end = ends[a + k - 1]
        body_text = raw[: len(raw) - len(end)]
        fits = bool(r) and len(r) == n
        # A correct text may run over several lines. Doubt that only when it has swallowed a line that is a whole row by itself.
        swallowed = k > 1 and any(len(cells(x, st) or "") == n for x in lines[a + 1:a + k])
        twice = fits and k == 1 and strange and not (header and a == first) and odd(r, st)
        if r == [] or fits and not twice and not swallowed:
            out.append(raw)
            if r:
                rows.append([c.value for c in r])
            i += 1
            continue
        if header and a == first:
            names = learn_names([r] if r else [[Cell(x, x.strip(st.quote), False) for x in lines[a].split(st.sep)]])
            use, floor = [names] * n, [-1e9] * n
        else:
            use, floor = cols, low
        line, pair = lines[a], False
        options = list(candidates(line, n, st)) if len(line) <= LONGEST else []
        if fits:                                    # several lines that read as one row: is that the better reading?
            whole = Repair("", r, [], lines=k)
            top, lead, why = choose(options, use, floor)
            if not top and k == 1 and max((o.score for o in options), default=-1e9) > score(whole, use, {}) + 2 * MARGIN:
                findings.append(Finding(a + 1, 1, "a quote is in the middle of a cell", line, None, None, why, [], round(lead, 1)))
            if not top or score(whole, use, {}) - 4 * (k - 1) * (not breaks) + MARGIN >= top.score:
                out.append(raw)
                rows.append([c.value for c in r])
                i += 1
                continue
            for x in range(a + 1, a + k):           # give the other lines back
                records.insert(i + x - a, (x, 1, cells(lines[x], st) if lines[x] else []))
            end, body_text = ends[a], line
        elif i + 1 < len(records) and r and len(r) < n and len(records[i + 1][2] or "") < n and records[i + 1][1] == 1 and records[i + 1][2] and len(records[i + 1][2]) + len(r) == n + 1 and (both := join(r, records[i + 1][2], ends[a], st)):
            for o in options:
                o.extra = 12.0                      # mending this line alone would leave the next one broken
            pair = True
            options.append(both)
        margin = NAMES_MARGIN if use is not cols else MARGIN
        top, lead, why = choose(options, use, floor, margin)
        if top and use is not cols and (len({o.kind for o in options}) > 1 or top.kind in ("missing separator", "separator inside a cell")):
            top, why = None, "a line of names can be mended in more than one way"
        have = "a quote is out of place" if r is None or fits else f"{len(r)} cells where {n} are expected"
        if top:
            fixed = st.sep.join(c.raw for c in top.row)
            if top.lines == 2:
                body_text, end = line + ends[a] + lines[a + 1], ends[a + 1]
            findings.append(Finding(a + 1, top.lines, have, body_text, fixed, top.kind, "", top.touched, round(lead, 1)))
            out.append(fixed + end)
            rows.append([c.value for c in top.row])
            i += top.lines
        else:
            findings.append(Finding(a + 1, 1, have, line, None, None, why, [], round(lead, 1)))
            out.append(line + ends[a])
            rows.append([c.value for c in r] if r else [line])
            i += 1
            if pair:                                # the two lines belong together, so leave both alone
                findings[-1].lines = 2
                out.append(lines[a + 1] + ends[a + 1])
                rows.append([c.value for c in records[i][2]])
                i += 1
    return Result("".join(out), findings, rows, st, n, enc)
