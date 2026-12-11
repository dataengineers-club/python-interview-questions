# Uses the local 3.14 virtual environment when it exists, otherwise python3 on PATH (CI).
PY := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
.PHONY: setup test test312 tested
setup:
	uv venv -p 3.14 .venv && VIRTUAL_ENV=.venv uv pip install -r requirements.lock
	uv venv -p 3.12 .venv312 && VIRTUAL_ENV=.venv312 uv pip install -r requirements.lock
test:
	$(PY) -m pytest
test312:
	.venv312/bin/python -m pytest
# Record exactly what was tested (docs/TESTED.md)
tested:
	python3 ../qa/record_tested.py
