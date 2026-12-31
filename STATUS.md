# Status: done

- **Tests, from a clean copy:** `33 passed in 1.73s`
- **Demo:** `uv run rowmend demo` (under 1 second, offline, same page from a clean copy)
- Run on 2026-12-31.

| Criterion | Evidence |
|---|---|
| 1. Good files unchanged | `test_good_file_stays_the_same_byte_for_byte`, `test_texts_over_several_lines_are_not_damage`; 303,762 undamaged rows from 30 real tables, none changed |
| 2. Six kinds of damage | `test_damage_is_repaired_and_other_lines_stay`, `test_quote_that_swallows_the_next_rows`, `test_row_broken_over_two_lines` |
| 3. Not sure means no change | `test_two_numbers_stuck_together_are_left_alone` and three more |
| 4. Other lines, encoding, input file | `test_old_encoding_is_kept`, `test_command_line` |
| 5. Measured on kept-aside files | Pollock: 1,683 of 1,764 right, 81 left alone, 0 wrong; best simple method 920. Other tables, our damage: 567 of 653 right, 75 left alone, 11 wrong; best simple method 398 |
| 6. Demo | six files, five equal the clean copy, one left alone on purpose |

## Known gaps

- Scored twice. The first scoring showed wrong changes in one undamaged table. The rule was fixed and everything was scored again (`study/first-test-*.json`). Figures for damaged files did not change.
- Rows split by a line break: wrong in 9 of 68 files.
- The simple methods are better at taking an extra separator out of the line of names.
- One damage per row.
