# What was tested

Recorded 2026-12-05 by `make -C companion tested`. Every solution and test in this repository passed on each environment below.

## CPython 3.14.10 Linux

- pytest: 582 passed in 7.11s (PASS)
- packages: iniconfig==2.3.1, numpy==2.5.5, packaging==26.4, pandas==3.1.2, pluggy==1.7.0, pyarrow==26.0.1, pygments==2.21.0, pytest==9.2.0, python-dateutil==4.0.0, tzdata==2026.6

## CPython 3.12.15 Linux

- pytest: 581 passed, 1 skipped in 7.60s (PASS)
- packages: iniconfig==2.3.1, numpy==2.5.5, packaging==26.4, pandas==3.1.2, pluggy==1.7.0, pyarrow==26.0.1, pygments==2.21.0, pytest==9.2.0, python-dateutil==4.0.0, tzdata==2026.6

## CPython 3.15.2 Linux (one extra run, added by hand)

Run once on 2026-12-05 in a throwaway venv (`uv venv --python 3.15`, then `uv pip install -r requirements.lock pytest`), after the Q11 demo change; not part of `make tested`.

- pytest: 582 passed in 8.04s (PASS)
- packages: iniconfig==2.3.1, numpy==2.5.5, packaging==26.4, pandas==3.1.2, pluggy==1.7.0, pyarrow==26.0.1, pygments==2.21.0, pytest==9.2.0, python-dateutil==4.0.0, tzdata==2026.6
