# Python Interview Questions for Data Engineers

<p align="center">
  <img src="docs/cover.jpg" alt="Cover of Python Interview Questions for Data Engineers" width="320">
</p>

Companion repository for the book by [Vincent Charles](#about-the-author) (DataEngineers.club). It holds the practice data, the 32 tested solutions, a deterministic mock API, and the tests that check them. The book text is not in this repository.

## Get the book

- Kindle: [Python Interview Questions for Data Engineers](https://www.amazon.com/dp/B0HVN73D97) on Amazon
- Paperback: coming soon on Amazon.
<!-- Maintainer: when the paperback is live, replace "coming soon on Amazon." with the paperback link https://www.amazon.com/dp/B0HVMVYS53 -->
- Also from DataEngineers.club: [SQL Interview Questions for Data Engineers](https://www.amazon.com/dp/B0HTKHJ41H) on Amazon

## Python cheat sheets

The five cheat sheets from Appendix A of the book are in [`cheatsheets/`](cheatsheets/), as wide PDFs in [Letter](cheatsheets/python-cheat-sheets-letter.pdf) and [A4](cheatsheets/python-cheat-sheets-a4.pdf). They are licensed under CC BY-NC-ND 4.0 (see `LICENSE-cheatsheets`).

They are also available on DataEngineers.club along with cheat sheets for other topics: [dataengineers.club/cheat-sheets/python](https://dataengineers.club/cheat-sheets/python).

## What is in this repository

| Folder or file | What is inside |
| --- | --- |
| `data/` | Small fictional input files used by the problems: orders, customers, JSONL events, an access log and a messy CSV. No real people or companies |
| `mock_api/` | A deterministic fake API: cursor pages, a scripted 429 with `Retry-After`, 500s, timeouts, repeated pages, and a fake clock. In-process, so the tests need no network |
| `chapters/` | One `.py` file per problem (the solution printed in the book), a `NOTES.md` where a chapter states its rules, the broken-before variants, the test files from the testing and code-reading problems, and the Q31 take-home mini project |
| `tests/` | pytest checks: the expected outputs the book prints (`tests/expected/`), the edge cases named in the book |
| `cheatsheets/` | The five cheat sheets from Appendix A as Letter and A4 PDFs, with a short README |
| `docs/EDITIONS.md` | Which version of the code matches your copy of the book |
| `docs/TESTED.md` | The exact interpreter builds and package versions of every recorded test run |
| `CHANGELOG.md` | Releases and errata |

## Quick start

You need git and uv.

```bash
git clone https://github.com/dataengineers-club/python-interview-questions
cd python-interview-questions
make setup
make test
```

`make setup` creates two virtual environments from `requirements.lock`: `.venv` on Python 3.14 and `.venv312` on Python 3.12. All commands:

```bash
make setup    # create .venv (3.14) and .venv312 (3.12) and install the exact pins
make test     # run all tests on 3.14
make test312  # run all tests on 3.12
```

`make test` uses `.venv/bin/python` when it exists and falls back to `python3` on PATH. Without make, activate the environment and run `python -m pytest`.

No uv? Any Python 3.12 or newer works:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.lock
python -m pytest
```

On Windows, activate with `.venv\Scripts\activate` (Command Prompt) or `.venv\Scripts\Activate.ps1` (PowerShell).


## Run any solution yourself

From the repository root, with the environment active:

```bash
python chapters/03-core-python/q03_top_k.py
```

Most solution files end with a short demo that prints the output shown in the book. Files that need practice data read the committed samples in `data/` or build the data themselves, and nothing talks to the network. The take-home (`chapters/10-take-home/q31/`) has its own README with its run command.

## The chapters directory

One `.py` file per problem, the solution printed in the book, grouped by chapter:

```text
chapters/
  00-smoke/
    q00_word_counts.py
  03-core-python/
    q01_shared_state.py
    q01_shared_state_wrong.py
    q02_composite_keys.py
    q03_top_k.py
    q04_group_by.py
    q05_join.py
  04-cleaning-dedup-time/
    NOTES.md
    q06_latest_per_key.py
    q07_normalize_values.py
    q08_sessionize.py
    q09_daily_counts.py
  05-nested-json-csv/
    q10_flatten.py
    q11_explode.py
    q12_quarantine_bad_rows.py
    q13_jsonl_to_csv.py
  06-generators-memory/
    q14_top_users_log.py
    q15_batched.py
    q16_pipeline.py
    q17_merge_sorted.py
  07-pandas/
    q18_named_agg.py
    q19_safe_join.py
    q20_latest_pandas.py
    q21_windows.py
    q22_dtypes.py
    q23_chunked.py
  08-apis/
    q24_paginate.py
    q25_retry_backoff.py
    q26_checkpoint.py
    q27_incremental.py
  09-validation-testing/
    q28_validate.py
    q29_under_test.py
    q30_window_sum.py
    q30_window_sum_buggy.py
    test_q29_examples.py
    test_q30_given.py
  10-take-home/
    q31/
      README.md
      pipeline.py
      test_pipeline.py
    q32_etl_after.py
    q32_etl_before.py
    test_q32_after.py
```

`q01_shared_state_wrong.py`, `q30_window_sum_buggy.py` and `q32_etl_before.py` are the broken versions the book shows before the fix. `q31/` is the take-home as a runnable mini project with its own tests.

## Tested and pinned versions

The book's copyright page prints the same versions. The runs below are recorded in `docs/TESTED.md` (2026-12-05), and the pins come from `requirements.lock` (resolved 2026-11-30 with uv).

| Environment | Result |
| --- | --- |
| CPython 3.14.10 (Linux) | pytest: 582 passed |
| CPython 3.12.15 (Linux) | pytest: 581 passed, 1 skipped (`batched(strict=True)` needs 3.13) |

```text
iniconfig==2.3.1
numpy==2.5.5
packaging==26.4
pandas==3.1.2
pluggy==1.7.0
pyarrow==26.0.1
pygments==2.21.0
pytest==9.2.0
python-dateutil==4.0.0
tzdata==2026.6
```

Direct dependencies: pandas 3.1.2 and pyarrow 26.0.1, plus pytest 9.2.0 for the tests. Everything else in the book is the Python standard library.

## How the tests work

- `make test` runs the whole suite on Python 3.14; `make test312` runs it on Python 3.12.
- Every solution is checked against `tests/expected/`, the outputs the book prints.
- Every edge case named in the book has a test, and the hard problems have oracle re-implementations: a second, independent way to compute the answer.
- The API problems run against `mock_api/`: scripted failures (a 429 with `Retry-After`, 500s, timeouts, repeated pages) and a fake clock, so the suite is deterministic and needs no network.
- GitHub Actions runs the suite on Python 3.12 and 3.14 for every push and pull request (`.github/workflows/test.yml`).

## Found a mistake?

Please open an issue with the exercise ID (Q01 to Q32), the version printed on your copyright page (see `docs/EDITIONS.md`) and what you expected. Confirmed fixes are released as `v1.x` and listed in `CHANGELOG.md`.

## About the author

Vincent Charles is a data leader with experience at Binance and Morpho. He led European data and analytics initiatives at Binance and built the data function from the ground up at Morpho. He is the founder of Unchain Data and DataEngineers.club.

## License

Code and data generator: MIT (see `LICENSE`). The typographic cheat sheets are CC BY-NC-ND 4.0 (see `LICENSE-cheatsheets`): share them with credit, but do not sell them or share modified versions.
