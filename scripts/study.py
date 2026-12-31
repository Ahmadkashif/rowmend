"""Score rowmend and three simple methods. `design` may run at any time. `test` is run once, after the rules are frozen."""
import csv
import hashlib
import io
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from rowmend.mend import mend
from rowmend.table import Style, cells, decode, guess, split_lines

P = Path("data/pollock/polluted_files")
csv.field_size_limit(10**9)


def reader(text, st=None):
    return [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=st.sep if st else ",") if r]


def plain(data):
    """Python's csv module."""
    t, _ = decode(data)
    return reader(t, guess(split_lines(t)[0])[0])


def pad(data):
    """The csv module, then drop the first empty cell of a long row and add empty cells to a short one."""
    rows = plain(data)
    n = Counter(map(len, rows)).most_common(1)[0][0]
    for r in rows:
        while len(r) > n and "" in r:
            r.remove("")
        r += [""] * (n - len(r))
    return rows


def first_edit(data):
    """The same single edits as rowmend, but it takes the first one that gives the right number of cells."""
    from rowmend.mend import candidates
    t, _ = decode(data)
    lines, _ = split_lines(t)
    st, n, _ = guess(lines)
    out = []
    for x in lines:
        if not x:
            continue
        r = cells(x, st)
        if not r or len(r) != n:
            r = next((c.row for c in candidates(x, n, st)), r or [])
        out.append([c.value for c in r] or [x])
    return out


METHODS = {"rowmend": lambda d: mend(d).rows, "csv module": plain, "pad and trim": pad, "first edit that fits": first_edit}


def verdict(got, want, damaged):
    """right: the whole table is as it should be. wrong: some row was made into something else than the damaged input or the truth."""
    return "right" if got == want else "not right"


def pollock(part):
    sets = defaultdict(list)
    for f in sorted((P / "csv").glob("row_*.csv")):
        kind, row = re.match(r"(row_[a-z_]+?)_?(?:row)?(\d+)", f.stem).groups()
        kind, row = kind.rstrip("_"), int(row)
        if kind in ("row_more_sep", "row_extra_quote"):
            where = "design" if 1 <= row <= 28 else "test, other rows"
        else:
            where = "test, other kinds"
        if where.startswith(part):
            sets[where, kind].append((f, row))
    out = {}
    if part == "design":
        for f in sorted((P / "csv").glob("*.csv")):
            if f.name.startswith(("file_", "source")):
                r = mend(f.read_bytes())
                want = [x for x in csv.reader(open(P / "clean" / f.name, newline="")) if x]
                print(f"{f.name:40} columns {r.columns} repaired {sum(bool(x.after) for x in r.findings)} reported {len(r.findings)} same as clean {r.rows == want} {r.note}")
    for (where, kind), files in sorted(sets.items()):
        c = {m: Counter() for m in METHODS}
        for f, row in files:
            data = f.read_bytes()
            want = list(csv.reader(open(P / "clean" / f.name, newline="")))
            for m, run in METHODS.items():
                if m == "rowmend":
                    r = mend(data)
                    got = r.rows
                    state = "right" if got == want else "left alone" if not any(x.after for x in r.findings) and r.findings else "wrong"
                    if state != "right" and part == "design":
                        c[m]["row0" if row == 0 else "row"] += 1
                        if "-v" in sys.argv: print(f.name, state, [(x.line, x.kind, x.why, x.sure, (x.after or "")[:150]) for x in r.findings][:3])
                else:
                    state = "right" if run(data) == want else "wrong"
                c[m][state] += 1
        out[f"{where}: {kind}"] = {"files": len(files), **{m: dict(v) for m, v in c.items()}}
    return out


# --- other tables, with damage that we make -------------------------------------------------

def tables(part):
    names = Path("data/fte_pick.txt").read_text().splitlines()
    for name in names[:30] if part == "design" else names[30:]:
        text, _ = decode((Path("data/fte") / name).read_bytes())
        rows = list(csv.reader(io.StringIO(text, newline="")))
        yield name, text, rows


def spoil(rng, raw, st):
    """Damage one line in every way that is possible for it. Gives (kind, damaged text, right cells)."""
    q, sep = st.quote, st.sep
    c = cells(raw, st)
    n = len(c)
    vals = [x.value for x in c]
    j = rng.randrange(n)
    yield "extra separator", sep.join([x.raw for x in c[:j]] + [""] + [x.raw for x in c[j:]]), vals
    if n > 2:
        j = rng.randrange(1, n)
        yield "missing separator", sep.join(x.raw for x in c[:j]) + sep.join(x.raw for x in c[j:]), vals
    j = rng.randrange(n)
    yield "stray quote", sep.join(x.raw if i != j else q + x.raw for i, x in enumerate(c)), [v if i != j else q + v for i, v in enumerate(vals)]
    other = ";" if sep != ";" else ","
    if not any(other in v for v in vals):
        yield "other separator", other.join(x.raw for x in c), vals
    texts = [i for i, v in enumerate(vals) if sep in v and c[i].quoted and q not in v and "\n" not in v]
    if texts:
        j = rng.choice(texts)
        yield "separator inside a cell", sep.join(x.raw if i != j else x.value for i, x in enumerate(c)), vals
    texts = [i for i, v in enumerate(vals) if " " in v.strip() and not c[i].quoted]
    if texts:
        j = rng.choice(texts)
        p = rng.choice([m.start() for m in re.finditer(" ", vals[j].strip())])
        v = vals[j][:p] + "\n" + vals[j][p + 1:]
        yield "line break inside a cell", sep.join(x.raw if i != j else v for i, x in enumerate(c)), [y if i != j else v for i, y in enumerate(vals)]


def other_tables(part, per=4, most=300):
    rng = random.Random(69)
    kinds, alarms = defaultdict(lambda: {m: Counter() for m in METHODS}), []
    used = 0
    for name, text, _ in tables(part):
        lines, ends = split_lines(text)
        lines, ends = lines[:most], ["\n"] * len(lines[:most])
        whole = mend(text.encode())
        alarms.append({"table": name, "rows": len(whole.rows), "columns": whole.columns, "changed": sum(bool(f.after) for f in whole.findings), "reported": len(whole.findings), "note": whole.note})
        st, n, share = guess(lines)
        base = [cells(x, st) for x in lines]
        if share < 0.98 or n < 2 or len(lines) < 15 or any(b is None or len(b) != n for b in base):
            continue
        used += 1
        clean = [[c.value for c in b] for b in base]
        for k in range(per + 1):
            i = rng.randrange(1, len(lines)) if k < per else 0
            for kind, bad, want in spoil(rng, lines[i], st):
                data = "\n".join(lines[:i] + [bad] + lines[i + 1:] + [""]).encode()
                truth = clean[:i] + [want] + clean[i + 1:]
                if not all(any(r) for r in truth): continue
                kind += "" if i else " (line of names)"
                for m, run in METHODS.items():
                    if m == "rowmend":
                        r = mend(data)
                        state = "right" if r.rows == truth else "wrong" if any(f.after for f in r.findings) or not r.findings else "left alone"
                        if state != "right" and "-v" in sys.argv and part == "design":
                            print(name[:30], kind, "|", bad[:160], "|", [(f.kind, f.why, (f.after or "")[:160], f.sure) for f in r.findings][:2])
                    else:
                        state = "right" if run(data) == truth else "wrong"
                    kinds[kind][m][state] += 1
    return {"tables used": used, "kinds": {k: {m: dict(c) for m, c in v.items()} for k, v in kinds.items()}, "undamaged": alarms}


if __name__ == "__main__":
    part, what = sys.argv[1], sys.argv[2]
    t = time.time()
    r = pollock(part) if what == "pollock" else other_tables(part)
    Path("study").mkdir(exist_ok=True)
    Path(f"study/{part}-{what}.json").write_text(json.dumps(r, indent=1))
    if what == "pollock":
        for k, v in r.items(): print(k, v)
    else:
        print("tables used", r["tables used"])
        for k, v in r["kinds"].items(): print(k, v)
        for a in r["undamaged"]:
            if a["reported"] or a["note"]: print(a)
        print("rows", sum(a["rows"] for a in r["undamaged"]), "changed", sum(a["changed"] for a in r["undamaged"]), "reported", sum(a["reported"] for a in r["undamaged"]))
    print(round(time.time() - t, 1), "s")
