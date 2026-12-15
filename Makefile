.PHONY: install lint format typecheck test cov demo gate record-baseline clean

install:        ## create the virtual env with dev tools
	uv sync --all-groups
	uv run pre-commit install

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

format:
	uv run ruff check --fix src tests
	uv run ruff format src tests

typecheck:
	uv run mypy

test:
	uv run pytest

cov:
	uv run pytest --cov --cov-report=term-missing

SUITES := realistic adversarial shifted

demo:           ## the published hold-out benchmark: generate, run B0, evaluate every suite
	@for suite in $(SUITES); do \
	  uv run ph-address synth --n 5000 --seed 7 --holdout --suite $$suite --out data/synthetic/$$suite && \
	  uv run ph-address baseline data/synthetic/$$suite/cases.parquet --out data/predictions/b0_$$suite.parquet && \
	  uv run ph-address evaluate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet || exit 1; \
	done

gate:           ## fail if B0 got worse than the recorded baseline on any suite
	@for suite in $(SUITES); do \
	  uv run ph-address gate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet --baseline benchmarks/b0.json || exit 1; \
	done

record-baseline: ## record the current B0 results as the baseline (after an intended change)
	@for suite in $(SUITES); do \
	  uv run ph-address gate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet --baseline benchmarks/b0.json --record || exit 1; \
	done

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
