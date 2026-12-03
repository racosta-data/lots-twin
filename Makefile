.PHONY: install test check fmt lock simulate

install:
	pip install -e ".[dev]"

test:
	pytest -q

fmt:
	ruff format src tests scripts
	ruff check --fix src tests scripts

check:
	ruff format --check src tests scripts
	ruff check src tests scripts
	mypy
	bandit -q -r src scripts -c pyproject.toml
	vulture src scripts vulture_whitelist.py --min-confidence 60
	xenon --max-absolute B --max-modules B --max-average A src
	pytest -q --cov --cov-fail-under=95
	coverage report --include='src/lots_twin/domain/*' --fail-under=100

lock:
	pip freeze --exclude-editable > requirements.lock

simulate:
	python -m lots_twin.pipeline.cli simulate
