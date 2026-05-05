UV := $(HOME)/.local/bin/uv

.PHONY: install test lint format clean

install:
	$(UV) sync --group dev

test:
	$(UV) run pytest tests/unit -v

test-all:
	$(UV) run pytest -v

lint:
	$(UV) run ruff check mockfeed tests
	$(UV) run pyright mockfeed

format:
	$(UV) run ruff format mockfeed tests
	$(UV) run ruff check --fix mockfeed tests

clean:
	rm -rf .venv .ruff_cache .pytest_cache __pycache__ mockfeed/__pycache__ tests/__pycache__
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
