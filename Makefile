.PHONY: gate1 audit-verdicts install lint format typecheck test cov benchmark gate record-baseline release sweep demo clean

install:        ## create the virtual env with dev tools
	uv sync --all-groups
	uv run pre-commit install

lint:
	uv run ruff check src tests notebooks reports scripts
	uv run ruff format --check src tests notebooks reports scripts

format:
	uv run ruff check --fix src tests notebooks reports scripts
	uv run ruff format src tests notebooks reports scripts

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

# Report 02's data: every resolver on a large development run (GATE1_SEED, GATE1_N).
# Refuses a dirty tree, so the recorded commit is the code that produced the numbers.
GATE1_SEED ?= 2
GATE1_N ?= 50000
GATE1_OUT ?= data/gate1
gate1:          ## B0, B0' and R1 on GATE1_N cases per suite of GATE1_SEED, into GATE1_OUT
	@test -z "$$(git status --porcelain)" || { echo "commit your changes first (untracked files too): gate 1 records the commit"; exit 1; }
	@for suite in $(SUITES); do \
	  uv run ph-address synth --n $(GATE1_N) --seed $(GATE1_SEED) $(if $(filter $(HOLDOUT_SEED),$(GATE1_SEED)),--holdout,) --suite $$suite --out $(GATE1_OUT)/$$suite && \
	  uv run ph-address baseline $(GATE1_OUT)/$$suite/cases.parquet --out $(GATE1_OUT)/b0_$$suite.parquet && \
	  uv run ph-address baseline $(GATE1_OUT)/$$suite/cases.parquet --out $(GATE1_OUT)/b0p_$$suite.parquet --prime && \
	  uv run ph-address resolve $(GATE1_OUT)/$$suite/cases.parquet --out $(GATE1_OUT)/r1_$$suite.parquet || exit 1; \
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
release:        ## hold-out suites: B0, B0' and R1; records benchmarks/b0_holdout.json and r1_holdout.json
	@# R1 and B0' first, into data/holdout (read by scripts/report_aggregates.py). The baselines are recorded under data/
	@# (ignored), so every run in the release sees a clean tree, and moved in at the very end
	@rm -f data/r1_holdout.next.json data/b0_holdout.next.json
	@$(MAKE) --no-print-directory gate1 GATE1_SEED=$(HOLDOUT_SEED) GATE1_N=$(RELEASE_N) GATE1_OUT=data/holdout
	@for suite in $(SUITES); do \
	  uv run ph-address gate data/holdout/$$suite/cases.parquet data/holdout/r1_$$suite.parquet --baseline data/r1_holdout.next.json --record --force && \
	  uv run ph-address gate data/holdout/$$suite/cases.parquet data/holdout/r1_$$suite.parquet --baseline data/r1_holdout.next.json --targets || exit 1; \
	done
	@for suite in $(SUITES); do \
	  uv run ph-address synth --n $(RELEASE_N) --seed $(HOLDOUT_SEED) --holdout --suite $$suite --out data/synthetic/$$suite && \
	  uv run ph-address baseline data/synthetic/$$suite/cases.parquet --out data/predictions/b0_$$suite.parquet && \
	  uv run ph-address evaluate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet && \
	  uv run ph-address gate data/synthetic/$$suite/cases.parquet data/predictions/b0_$$suite.parquet --baseline data/b0_holdout.next.json --record || exit 1; \
	done
	@# every suite is recorded before the published baselines are replaced, in one step
	@mv data/b0_holdout.next.json benchmarks/b0_holdout.json
	@mv data/r1_holdout.next.json benchmarks/r1_holdout.json
	@# the counts behind the technical report and its appendices, from the same run
	uv run python scripts/report_aggregates.py

audit-verdicts: ## the reference audit that decides which verdicts triage calls ready
	uv run python scripts/audit_verdicts.py

demo: benchmark ## alias for the development benchmark

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
