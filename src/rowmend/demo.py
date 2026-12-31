"""Repair the bundled Pollock files live, compare them with the clean copies, and write the page."""
from __future__ import annotations

import csv
import io
import json
import time
from importlib import resources
from pathlib import Path

from .mend import mend

FILES = [
    ("row_less_sep_row12_col4", "A comma is missing"),
    ("row_more_sep_row5_col3", "One comma too many"),
    ("row_less_sep_row17_col6", "Two texts stuck together"),
    ("row_extra_quote9_col8", "A stray quote at the end"),
    ("row_field_delimiter_5_0x20", "Spaces instead of commas"),
    ("row_less_sep_row0_col3", "Not sure, so left alone"),
]


def example(name: str, title: str) -> dict:
    base = resources.files("rowmend.bundled") / "pollock"
    data = (base / f"{name}.csv").read_bytes()
    clean = list(csv.reader(io.StringIO((base / f"{name}.clean.csv").read_bytes().decode(), newline="")))
    r = mend(data)
    f = r.findings[0]
    at = f.line - 1
    asis = list(csv.reader(io.StringIO(data.decode(), newline="")))
    names = clean[0]
    return {"title": title, "line": f.line, "names": names, "asis": asis[at], "read": len(asis), "rows": len(clean), "mended": r.rows[at] if f.after else None, "before": f.before, "after": f.after,
            "kind": f.kind, "why": f.why, "right": r.rows == clean, "others": sum(a == b for i, (a, b) in enumerate(zip(r.rows, clean)) if i != at)}


def write(out: Path) -> None:
    t = time.time()
    shown = [example(*x) for x in FILES]
    took = time.time() - t
    res = json.loads((resources.files("rowmend.bundled") / "results.json").read_text())
    for e in shown:
        state = "repaired, the whole table equals the clean copy" if e["right"] else "left alone: " + e["why"]
        print(f"  line {e['line']:>3}  {e['title']:<28} {state}")
    print(f"{len(shown)} files checked now in {took:.1f} s.\n")
    names = [("rowmend", "rowmend"), ("first", "First edit that fits"), ("pad", "Pad and trim"), ("csv", "Python's csv module")]
    tables = {}
    for part, head in (("pollock", "Pollock files kept aside"), ("tables", "Other real tables that we damaged")):
        rows = res[part]
        n = sum(r["files"] for r in rows)
        print(f"{head}, recorded on {res['measured']}: {n:,} files")
        for k, label in names:
            a = [sum(r[k][i] for r in rows) for i in range(3)]
            print(f"  {label:22} right {a[0]:>5,}   left alone {a[1]:>4,}   wrong {a[2]:>5,}")
        tables[part] = {"n": n, "rows": rows, "sum": {k: [sum(r[k][i] for r in rows) for i in range(3)] for k, _ in names}}
    page = (resources.files("rowmend.bundled") / "page.html").read_text()
    data = json.dumps({"files": shown, "results": tables, "names": names}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for k, v in {"DATA": data, "ROWS": f"{res['rows']:,}", "UNDAMAGED": str(res["undamaged"]), "USED": str(res["used"]), "DATE": res["measured"]}.items():
        page = page.replace("{{" + k + "}}", v)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print("Page:", out)
