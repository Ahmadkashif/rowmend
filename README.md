# rowmend

One stray comma or quote can push every value in a row into the wrong column, and most programs load the file anyway or stop without saying what to do. rowmend finds the row that does not fit, puts it back with the smallest repair, and leaves it alone when it is not sure.

![A row before and after mending](demo/screenshot.png)

## Quick start

```sh
uv run rowmend demo                          # six broken benchmark files, under a second
uv run rowmend check orders.csv              # says what is wrong, changes nothing
uv run rowmend fix orders.csv -o fixed.csv   # writes a repaired copy
uv run pytest
```

```
  line 13: 8 cells where 9 are expected
    missing separator
    - ... 20/02/2018,02:45,1,BH-7531$48.08,Women's  Fly Rod 8 Wt.
    + ... 20/02/2018,02:45,1,BH-7531,$48.08,Women's  Fly Rod 8 Wt.
```

`--json` prints everything. The exit code is 0 when every row fits, 1 when something was found, and 2 when the file has no regular table. The input file is never overwritten.

## How it works

1. **Find the shape.** It guesses the separator and the quotes, and counts the cells that most lines have.
2. **Learn the columns** from the rows that fit: which values and outlines are common, which kind of character follows which, and if the cells have quotes round them.
3. **Try every single edit** on a line that does not fit: put a separator in or take one out, treat a quote as text, put quotes round a text, read the row with another separator, or join it to the next line.
4. **Decide.** The best repair must be about 150 times as likely as the next one, and its cells must look normal for their columns. If not, the row is reported and stays as it is.

It uses counts and fixed rules. No model is trained and no language model is used.

## Measured results

Pollock is a public benchmark: one table of 84 rows, damaged in 2,290 ways, each with a clean copy. Before opening any file I kept 1,764 of the damaged-row files aside. Two whole kinds of damage are only in that part.

| Pollock files kept aside | Files | rowmend right | left alone | wrong | First edit that fits, right | Pad and trim, right |
|---|---|---|---|---|---|---|
| A separator is missing (kind kept aside) | 672 | **650** | 22 | 0 | 1 | 83 |
| Another separator in one row (kind kept aside) | 84 | 35 | 49 | 0 | 35 | 0 |
| A stray quote | 504 | **503** | 1 | 0 | 380 | 0 |
| An extra separator | 504 | 495 | 9 | 0 | **504** | **504** |
| All | 1,764 | **1,683** | 81 | 0 | 920 | 587 |

One table is not enough, so I also damaged 29 other real tables with a script, one row at a time:

| Other tables, our damage | Files | rowmend right | left alone | wrong | First edit that fits, right | Pad and trim, right |
|---|---|---|---|---|---|---|
| An extra separator | 112 | **111** | 1 | 0 | 100 | 100 |
| A separator is missing | 100 | **89** | 10 | 1 | 5 | 0 |
| A stray quote | 112 | **111** | 1 | 0 | 108 | 0 |
| Another separator in one row | 107 | **106** | 0 | 1 | 97 | 0 |
| A line break splits the row | 68 | **54** | 5 | 9 | 0 | 0 |
| A text with commas has no quotes | 35 | **35** | 0 | 0 | 7 | 0 |
| Any of these, in the line of names | 119 | 61 | 58 | 0 | **81** | 27 |
| All | 653 | **567** | 75 | 11 | 398 | 127 |

"Right" means the whole table equals the clean copy. "First edit that fits" tries the same edits and takes the first that gives the right number of cells. "Pad and trim" drops the first empty cell of a long row and fills up a short one. Python's `csv` module as it is gets 0 right in both sets.

On 30 real tables that nobody damaged, 303,762 rows, it changed nothing.

**Scored twice.** The first scoring showed a fault: in one undamaged table, where texts run over several lines, 1,042 rows were wrongly changed. I fixed the rule and scored everything again. The figures for damaged files were the same both times. The zero for undamaged tables is therefore not a fresh test for that one table. Both scorings are in `study/`.

## Limits

- It mends one damage per row, and needs at least five good rows and a regular table.
- A row split by a line break is the riskiest case: in 9 of 68 files the repair was wrong. Look at the list of repairs before you use the new file.
- In the line of names there is little to compare with, so it often changes nothing. Taking out the empty cell, as the simple methods do, is right more often there.
- When a row uses spaces as separators and its texts have spaces without quotes, it is left alone.
- A stray quote is kept as part of the text, as in the benchmark. You may want to delete it.
- A wrong value in the right column is not found.
- The second set has real tables, but the damage is ours.

## Reproduce

```sh
sh scripts/fetch.sh
uv run python scripts/study.py test pollock     # about 2 minutes
uv run python scripts/study.py test tables      # about 2 minutes
```

Sources and licences: [DATA_LICENSES.md](DATA_LICENSES.md). The code is MIT.
