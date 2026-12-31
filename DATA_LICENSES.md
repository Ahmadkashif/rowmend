# Data

## Pollock benchmark

- https://github.com/HPI-Information-Systems/Pollock, Hasso Plattner Institute.
- Licence: "MIT License", from the `LICENSE` file of that repo, read 2026-12-31.
- Fetched 2026-12-31 with `git clone`, folder `polluted_files`: 2,290 files with their clean copies.
- In this repo: 6 damaged files with their 6 clean copies, in `src/rowmend/bundled/pollock/`, next to Pollock's licence. The folder `survey_sample` was not used, because it has files from many owners with their own terms.

## FiveThirtyEight data

- https://github.com/fivethirtyeight/data
- Licence, from its README, read 2026-12-31: "Unless otherwise noted, our data sets are available under the Creative Commons Attribution 4.0 International License".
- Fetched 2026-12-31 with `git clone`: one table from each of 60 folders. The folders were picked by a hash of their names, 30 for design and 30 for the test.
- In this repo: none of the tables, only counts. For the test, our script damaged one row at a time.

## Made up

The tables in `tests/test_rowmend.py`.
