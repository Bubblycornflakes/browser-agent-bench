.PHONY: setup test lint oracle report check
setup:
	uv sync && uv run playwright install chromium
test:
	uv run pytest -q
lint:
	uv run ruff check .
oracle:
	uv run python -m browserbench.runner --agent oracle
report:
	uv run python scripts/build_report.py
check: lint test
	uv run python scripts/build_report.py --check
	uv run python scripts/publish_check.py
