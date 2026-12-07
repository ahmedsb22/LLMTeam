.DEFAULT_GOAL := help
PY ?= .venv/Scripts/python.exe
ifeq ($(OS),Windows_NT)
PY := .venv/Scripts/python.exe
else
PY := .venv/bin/python
endif

.PHONY: help install install-browser test lint typecheck check format run demo serve eval docker-build docker-up clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## Create the venv and install the project with dev extras
	uv venv
	uv pip install -e ".[dev]"

install-browser: ## Install Playwright and Chromium inside the repository
	uv pip install -e ".[browser]"
	PLAYWRIGHT_BROWSERS_PATH=$$(pwd)/.playwright-browsers $(PY) -m playwright install chromium

test: ## Run the test suite
	$(PY) -m pytest

lint: ## Run Ruff
	$(PY) -m ruff check src tests

typecheck: ## Run mypy
	$(PY) -m mypy

format: ## Auto-fix lint issues
	$(PY) -m ruff check --fix src tests

docs-check: ## Verify documentation links and Mermaid blocks
	$(PY) scripts/check_docs.py
	$(PY) scripts/check_mermaid.py

check: lint typecheck docs-check test ## Lint, typecheck, docs and test

run: ## Run one research report: make run TOPIC="..."
	$(PY) -m llmteam run "$(TOPIC)" --output report.md

demo: ## Offline smoke test (no provider calls)
	$(PY) -m llmteam run "Agent observability patterns" --dry-run

serve: ## Start the HTTP API
	$(PY) -m llmteam serve --port 8000

eval: ## Score the saved reports
	$(PY) -m llmteam eval

docker-build: ## Build the container image
	docker build -t llmteam:1.0.0 .

docker-up: ## Run the API with Docker Compose
	docker compose up --build

clean: ## Remove caches and build artefacts
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
