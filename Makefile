.PHONY: install test check fmt lock simulate hooks

install:
	pip install -e ".[dev]"

test:
	pytest -q

fmt:
	ruff format src tests scripts
	ruff check --fix src tests scripts

check:
	python scripts/check_no_secrets.py --tracked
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

# Installs a git hook that refuses a commit containing secrets or data files. Run once per clone.
hooks:
	printf '#!/bin/sh\nexec python3 scripts/check_no_secrets.py --staged\n' > .git/hooks/pre-commit
	chmod +x .git/hooks/pre-commit
	@echo "pre-commit hook installed"
