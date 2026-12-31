# rowmend: spec

**User.** Anyone who gets CSV files from other people and finds that one row will not load, or loads into the wrong columns.

**Core idea.** The good rows show what each column looks like. Try every single small edit on a broken row, and keep one only when it is clearly the best.

## Criteria

1. A file without damage comes back byte for byte the same, texts over several lines included.
2. One damaged row is found and repaired for each of these: a missing separator, an extra one, a stray quote, another separator in one row, a text with separators but no quotes, a line break that splits a row.
3. When two repairs are about equally likely, nothing is changed and the row is reported with the reason.
4. All other lines stay as they were, with their line ends and encoding. The input file is never overwritten.
5. It is measured on Pollock files that were kept aside, two whole kinds of damage among them, and on other real tables, next to three simple methods.
6. The demo repairs six real benchmark files live and compares each with its clean copy.

## Out of scope

Several damages in one row, wrong values in the right column, whole files with two tables, and Excel files.
