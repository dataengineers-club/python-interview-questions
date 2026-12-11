# Changelog

## Unreleased (2026-12-10)

- README: added the paperback link on Amazon (B0HVMVYS53).
- README: added the Kindle link on Amazon (B0HVN73D97). The paperback link follows once that edition is live.
- Added `cheatsheets/` with the five cheat sheets from Appendix A as Letter and A4 PDFs (`python-cheat-sheets-letter.pdf`, `python-cheat-sheets-a4.pdf`), as Appendix A says, plus `cheatsheets/README.md` with a link to the DataEngineers.club cheat sheet page. README and `.gitignore` updated to match.

## Unreleased (review fix pass, 2026-12-05)

- Q29: the printed test file puts the repo root on the import path (runs alone from any folder), compares the report as bytes so `\r\n` is caught, and tests `"user@"` (13 tests).
- Q19: null keys never match (as in SQL); the duplicate finder counts null keys.
- Q21: a null `user_id` raises a clear `ValueError`.
- Q25: `Retry-After` is capped by `max_retry_after` (default 60 s); non-finite values fall back to backoff.
- Q26: the checkpoint is flushed and fsynced before `os.replace`.
- Q27: optional `lookback` lag for the high-water mark.
- Q28: `one_of` treats an unhashable value as a violation; `is_int` accepts ASCII digits only.
- Q11: a renamed key that collides raises; `items` must be a list. The demo prints rows with `pprint(width=64, sort_dicts=False)` so no output line is wider than the printed page.
- docs/TESTED.md: one extra run on CPython 3.15.2 (582 passed).
- Q09: a non-string timestamp raises `ValueError`.
- Q16: `written` is measured and the counts must reconcile.
- Q17: ties are broken by file position in the merge key, not by `heapq.merge` internals.
- Q31: a short customers row no longer crashes `clean_customers`.
- Q32: expected block drops the run timing.
- README: real test counts, `data/` path.

## v1.0-first-edition

First release, matching the first edition of the book. 32 problems, tested on CPython 3.14 and 3.12 (see `docs/TESTED.md`).
