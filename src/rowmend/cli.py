from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .mend import Result, mend
from .table import Style

NAMED = {"comma": ",", "semicolon": ";", "tab": "\t", "bar": "|", "space": " "}


def short(text: str, size: int = 110) -> str:
    t = text.replace("\r", "").replace("\n", "\\n")
    return t if len(t) <= size else t[:size] + " ..."


def around(before: str, after: str, size: int = 60) -> tuple[str, str]:
    """The part of both texts where they differ."""
    i = next((k for k, (a, b) in enumerate(zip(before, after)) if a != b), min(len(before), len(after)))
    a = max(0, i - size // 2)
    return tuple(("... " if a else "") + short(t[a:a + size * 2], size * 2) + (" ..." if len(t) > a + size * 2 else "") for t in (before, after))


def show(name: str, r: Result, out=sys.stdout) -> None:
    done = sum(f.after is not None for f in r.findings)
    print(f"{name}: {len(r.rows)} rows, {r.columns} columns", file=out)
    if r.note:
        print("  " + r.note, file=out)
        return
    for f in r.findings:
        place = f"line {f.line}" if f.lines == 1 else f"lines {f.line} to {f.line + f.lines - 1}"
        print(f"\n  {place}: {f.problem}", file=out)
        if f.after is None:
            print(f"    left alone: {f.why}\n    {short(f.before)}", file=out)
        else:
            b, a = around(f.before, f.after)
            print(f"    {f.kind}\n    - {b}\n    + {a}", file=out)
    print(f"\n  {done} repaired, {len(r.findings) - done} left alone" if r.findings else "  every row fits", file=out)


def main() -> None:
    ap = argparse.ArgumentParser(prog="rowmend", description="Finds the broken row in a CSV file and repairs it, or leaves it alone when it is not sure.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("check", "say what is wrong, change nothing"), ("fix", "write a repaired copy")):
        p = sub.add_parser(name, help=text)
        p.add_argument("file")
        p.add_argument("--separator", help="comma, semicolon, tab, bar, space, or the character itself. Guessed when left out")
        p.add_argument("--no-header", action="store_true", help="the first line is data, not names")
        p.add_argument("--json", action="store_true")
        if name == "fix":
            p.add_argument("-o", "--out", required=True, help="the new file. It may not be the input file")
    d = sub.add_parser("demo", help="repair the bundled files and write the page")
    d.add_argument("--out", default="demo/index.html")
    a = ap.parse_args()
    if a.cmd == "demo":
        from .demo import write
        write(Path(a.out))
        return
    src = Path(a.file)
    if a.cmd == "fix" and Path(a.out).resolve() == src.resolve():
        sys.exit("rowmend: the new file must have another name, so that the original stays as it is.")
    try:
        data = src.read_bytes()
    except OSError as e:
        sys.exit(f"rowmend: cannot read {src}: {e.strerror}")
    sep = NAMED.get(a.separator, a.separator)
    if sep and len(sep) != 1:
        sys.exit("rowmend: the separator must be one character.")
    r = mend(data, Style(sep) if sep else None, header=not a.no_header)
    if a.cmd == "fix":
        Path(a.out).write_bytes(r.text.encode(r.encoding))
    if a.json:
        print(json.dumps({"file": a.file, "columns": r.columns, "note": r.note, "findings": [asdict(f) for f in r.findings]}, indent=1, ensure_ascii=False))
    else:
        show(a.file, r)
        if a.cmd == "fix":
            print("  written to " + a.out)
    sys.exit(2 if r.note else 1 if r.findings else 0)


if __name__ == "__main__":
    main()
