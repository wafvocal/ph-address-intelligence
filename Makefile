.PHONY: install lint format typecheck test cov benchmark gate record-baseline release sweep demo clean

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
DEV_SEED := 1
HOLDOUT_SEED := 7
RELEASE_N := 50000  # sized for the guess-rate target: see the power table in docs/EVALUATION.md

# Development benchmark: CI runs it on every push. It never touches the hold-out seed.
benchmark:      ## generate the development suites, run B0, evaluate
	@for suite in $(SUITES); do \
	  uv run ph-address synth --n 5000 --seed $(DEV_SEED) --suite $$suite --out data/dev/$$suite && \
	  uv run ph-address baseline data/dev/$$suite/cases.parquet --out data/dev/predictions/b0_$$suite.parquet && \
	  uv run ph-address evaluate data/dev/$$suite/cases.parquet data/dev/predictions/b0_$$suite.parquet || exit 1; \
	done

gate:           ## fail if B0 got worse than benchmarks/b0_dev.json on any development suite
	@for suite in $(SUITES); do \
	  uv run ph-address gate data/dev/$$suite/cases.parquet data/dev/predictions/b0_$$suite.parquet --baseline benchmarks/b0_dev.json || exit 1; \
	done

record-baseline: ## re-record benchmarks/b0_dev.json after an intended change (RECORD_FLAGS=--force if it's worse)
	@for suite in $(SUITES); do \
	  uv run ph-address gate data/dev/$$suite/cases.parquet data/dev/predictions/b0_$$suite.parquet --baseline benchmarks/b0_dev.json --record $(RECORD_FLAGS) || exit 1; \
	done

# Noise sweep: how B0 degrades as every noise rate is halved and doubled (development seed 2).
sweep:          ## B0 on the realistic suite with noise at 0.5x, 1x and 2x
	@for scale in 0.5 1 2; do \
	  uv run ph-address synth --n 5000 --seed 2 --noise-scale $$scale --out data/sweep/x$$scale && \
	  uv run ph-address baseline data/sweep/x$$scale/cases.parquet --out data/sweep/predictions/b0_x$$scale.parquet && \
	  echo "== noise x$$scale" && \
	  uv run ph-address evaluate data/sweep/x$$scale/cases.parquet data/sweep/predictions/b0_x$$scale.parquet || exit 1; \
	done

# Release benchmark: the published numbers, on the hold-out seed. Run once per release.
release:        ## hold-out suites, B0 and evaluation; records benchmarks/b0_holdout.json
	@rm -f benchmarks/b0_holdout.next.json
	@for suite in $(SUITES); do \
	  uv run ph-address synth --n $(RELEASE_N) --seed $(HOLDOUT_SEED) --holdout --suite $$suite --out data/synthetic/$$suite && \
	  uv run ph-address baseline data/synthetic/$$suite/cases.parquet --out data/predictions/b0_$$suite.parquet && \
	  uv run ph-address evaluate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet && \
	  uv run ph-address gate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet --baseline benchmarks/b0_holdout.next.json --record || exit 1; \
	done
	@# all three suites are recorded before the published baseline is replaced, in one step
	@mv benchmarks/b0_holdout.next.json benchmarks/b0_holdout.json

demo: benchmark ## alias for the development benchmark

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
