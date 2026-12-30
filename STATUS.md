# Status: done

- **Tests:** `uv run pytest` gives `38 passed`, run from a clean copy without the downloaded pages.
- **Demo:** `uv run selectormend demo`, offline, about a second after install.
- **Checked:** 2026-12-30.

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | One of four answers | `tests/test_mend.py` covers all four |
| 2 | A repair is only for `cosmetic`, unique, same job | `test_every_repair_on_a_real_page_is_unique_and_does_the_same_job`; the study also asserts uniqueness on every repair |
| 3 | No repair when removed, disabled, hidden or repointed | Lookalike, blocked, repointed and planted-defect tests. Known exceptions are below |
| 4 | Warns about a silent pass | `test_removed_feature_gets_no_repair_even_with_a_lookalike` |
| 5 | Evidence with every answer | Command output and demo |
| 6 | Bad checks are errors | `test_bad_target_is_an_error`, `test_bad_selector_is_an_error` |
| 7 | Wrong repairs counted on unseen sites | `study/results.json`: 84 right and 2 wrong, against 97 and 41 for similarity at cutoff 0.5 |

## Known gaps

- On pages with several search boxes it can move to the wrong one. Criterion 3 failed in 10 of 228 planted faults, 6 of them for this reason.
- 11 of 114 working features were wrongly called broken.
- Labels come from one reviewer, an AI coding agent, with no second check.
- Script-drawn pages and style-sheet hiding are not seen.
