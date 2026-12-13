.PHONY: install lint format typecheck test cov demo clean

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

demo:           ## synthetic data -> baseline -> evaluation, end to end
	uv run ph-address synth --n 2000 --seed 7 --out data/synthetic/realistic
	uv run ph-address synth --n 1000 --seed 7 --suite adversarial --out data/synthetic/adversarial
	uv run ph-address baseline data/synthetic/realistic/cases.parquet --out data/predictions/b0_realistic.parquet
	uv run ph-address evaluate data/synthetic/realistic/cases.parquet data/predictions/b0_realistic.parquet

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
