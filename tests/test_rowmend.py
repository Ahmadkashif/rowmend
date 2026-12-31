import csv
import io
import json
import random
import re
import subprocess
import sys

import pytest

from rowmend.demo import FILES, example
from rowmend.mend import mend
from rowmend.table import Style, cells, guess, split_lines

PLACES = ["Oslo", "New York", "Lima", "Port Louis", "Rome", "San Jose"]


def table(n=60, seed=1, end="\n"):
    """A made-up table: code, date, amount, place, note with commas in it."""
    r = random.Random(seed)
    rows = ["code,day,amount,place,note"]
    for _ in range(n):
        rows.append(f'{r.choice("ABC")}{r.choice("XYZ")}-{r.randrange(1000, 9999)},2024-{r.randrange(1, 13):02}-{r.randrange(1, 29):02},{r.randrange(10, 99)}.{r.randrange(10, 99)},{r.choice(PLACES)},"Paid, thanks to {r.choice(PLACES)}"')
    return rows


def run(rows, end="\n", **k):
    return mend((end.join(rows) + end).encode(), **k)


def read(text):
    return list(csv.reader(io.StringIO(text, newline="")))


# 1. A good file is never touched
@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
def test_good_file_stays_the_same_byte_for_byte(end):
    data = (end.join(table()) + end).encode()
    r = mend(data)
    assert r.findings == [] and r.text.encode() == data


def test_texts_over_several_lines_are_not_damage():
    rows = table()
    for i in range(3, 40, 4):
        rows[i] = rows[i][:-1] + '\n\nSee you soon, and\n"" quoted "" words"'
    r = run(rows)
    assert r.findings == [] and r.text == "\n".join(rows) + "\n" and r.rows == read(r.text)


def test_quotes_in_the_middle_of_plain_text_are_not_damage():
    rows = ["size,price,item"] + [f'{i},{i}.50,pipe {i}" wide' for i in range(10, 50)]
    assert run(rows).findings == []


def test_notes_above_and_below_the_table_are_not_joined_to_it():
    r = run(["Report of May", ""] + table() + ["", "Source: made up"])
    assert not any(f.after for f in r.findings)


# 2. Each kind of damage
DAMAGE = {
    "missing separator": lambda c: ",".join(c[:2]) + ",".join(c[2:]),
    "extra separator": lambda c: ",".join(c[:2] + [""] + c[2:]),
    "other separator": lambda c: ";".join(c),
    "separator inside a cell": lambda c: ",".join(c[:4] + [c[4].strip('"')]),
    "line break inside a cell": None,
}


@pytest.mark.parametrize("kind", [k for k in DAMAGE if DAMAGE[k]])
def test_damage_is_repaired_and_other_lines_stay(kind):
    for at in (1, 17, 60):
        rows = table(seed=at)
        c = [x.raw for x in cells(rows[at], Style())]
        bad = rows[:at] + [DAMAGE[kind](c)] + rows[at + 1:]
        r = run(bad)
        assert [(f.line, f.kind) for f in r.findings] == [(at + 1, kind)]
        assert r.rows == read("\n".join(rows))
        assert r.text.split("\n")[:at] == rows[:at] and r.text.split("\n")[at + 1:-1] == rows[at + 1:]


def test_quote_that_swallows_the_next_rows():
    rows = ["a,b,c"] + [f"{i},x{i},y{i}" for i in range(100, 140)]
    rows[5] = rows[5] + '"'
    rows[5] = rows[5].replace(",y", ',"y')[:-1]
    rows[9] = rows[9].replace(",y", ',"y')
    r = run(rows)
    assert len(r.rows) == 41 and r.rows[5][2] == '"y104' and r.rows[9][2] == '"y108'


@pytest.mark.parametrize("piece", ["first", "middle"])
def test_row_broken_over_two_lines(piece):
    rows = table()
    i = next(i for i, x in enumerate(rows) if "New York," in x)
    if piece == "middle":
        rows[i] = rows[i].replace("New York,", "New\nYork,")
        want = "New\nYork"
        assert run(rows).rows[i][3] == want
    else:
        rows = ["place,amount,day"] + [f"{PLACES[k % 6]},{k}.5,2024-01-{k:02}" for k in range(1, 29)]
        i = max(i for i, x in enumerate(rows) if x.startswith("New York"))
        rows[i] = rows[i].replace("New York", "New\nYork")
        r = run(rows)
        assert r.rows[i][0] == "New\nYork" and len(r.rows) == 29


# 3. Not sure means no change
def test_two_numbers_stuck_together_are_left_alone():
    r = random.Random(3)
    rows = ["a,b,c"] + [f"{r.randrange(1, 9999)},{r.randrange(1, 9999)},x" for _ in range(80)]
    rows[20] = "12345,x"
    got = run(rows)
    assert [f.after for f in got.findings] == [None] and "equally likely" in got.findings[0].why
    assert got.text == "\n".join(rows) + "\n"


def test_names_stuck_together_are_left_alone():
    rows = table()
    rows[0] = "code,dayamount,place,note"
    got = run(rows)
    assert got.findings[0].line == 1 and got.findings[0].after is None


def test_two_damages_in_one_row_are_left_alone():
    rows = table()
    c = rows[8].split(",")
    rows[8] = c[0] + c[1] + c[2] + "," + ",".join(c[3:])
    got = run(rows)
    assert got.findings[0].after is None and got.text == "\n".join(rows) + "\n"


@pytest.mark.parametrize("data", [b"", b"\n\n", b"just a note\nand another, with a comma\n", b"a,b\n1,2\n", bytes(range(256))])
def test_files_without_a_regular_table_are_not_changed(data):
    r = mend(data)
    assert r.findings == [] and r.text.encode(r.encoding) == data


# 4. Styles
@pytest.mark.parametrize("sep", [";", "\t", "|"])
def test_other_separators(sep):
    rows = [x.replace(",", sep) for x in ["k,when,sum"] + [f"K{i},2024-01-{i:02},{i}.25" for i in range(1, 29)]]
    rows[7] = rows[7].replace(sep + "2024", "2024")
    r = run(rows)
    assert r.style.sep == sep and r.rows[7] == ["K7", "2024-01-07", "7.25"]


def test_old_encoding_is_kept():
    rows = table()
    rows[3] = rows[3].replace("Paid", "Payé")
    rows[9] = rows[9].replace(",2024", "2024", 1)
    r = mend("\n".join(rows).encode("cp1252"))
    assert r.encoding == "cp1252" and "Payé".encode("cp1252") in r.text.encode(r.encoding) and r.findings[0].kind == "missing separator"


# 5. The bundled Pollock files
@pytest.mark.parametrize("name,title", FILES)
def test_bundled_files_equal_the_clean_copy(name, title):
    e = example(name, title)
    assert e["right"] == (title != "Not sure, so left alone") and e["others"] == e["rows"] - 1


# 6. Command line
def cli(*a):
    return subprocess.run([sys.executable, "-m", "rowmend.cli", *map(str, a)], capture_output=True, text=True)


def test_command_line(tmp_path):
    rows = table()
    good = "\n".join(rows) + "\n"
    rows[9] = rows[9].replace(",2024", "2024", 1)
    src, out = tmp_path / "a.csv", tmp_path / "b.csv"
    src.write_text("\n".join(rows) + "\n")
    before = src.read_bytes()
    r = cli("check", src)
    assert r.returncode == 1 and "line 10" in r.stdout and "missing separator" in r.stdout
    assert cli("fix", src, "-o", out).returncode == 1 and out.read_text() == good and src.read_bytes() == before
    assert cli("check", out).returncode == 0
    assert json.loads(cli("check", src, "--json").stdout)["findings"][0]["line"] == 10
    same = cli("fix", src, "-o", src)
    assert same.returncode == 1 and "another name" in same.stderr and src.read_bytes() == before
    assert "cannot read" in cli("check", tmp_path / "no.csv").stderr


def test_page_is_self_contained(tmp_path):
    p = tmp_path / "x.html"
    assert cli("demo", "--out", p).returncode == 0
    t = p.read_text()
    assert "{{" not in t and not re.search(r'(?:src|href)="http', t)
