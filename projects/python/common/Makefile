##### CONFIG #####
PROJECT ?= e-infra
PACKAGE ?= src/e_infra
PORT    ?= 8000
ARGS     = $(filter-out $@,$(MAKECMDGOALS))

RESET   := \033[0m
BOLD    := \033[1m
GREEN   := \033[0;32m
CYAN    := \033[0;36m
GRAY    := \033[0;90m

SHELL := bash

CATALOG   ?= .law/catalog
LAW_TEST  ?= 0.13.1
TESTARGS  ?= -m "not slow and not integration"   ## wall-clock benchmarks and real-service tests leave the gate: make test TESTARGS="-m slow", make integration
.DEFAULT_GOAL := help
MAKEFLAGS += --no-print-directory
export PYTHONPATH := $(CURDIR)/src

##### TARGETS #####
.PHONY: help install sync lock lint type arch validate seal harden hooks catalog-seal catalog-check catalog-test test integration cov offline docs docs-build check ci release ci-vars clean law

help:
	@printf "$(BOLD)$(CYAN)$(PROJECT)$(RESET) $(GRAY)· uv · ruff · ty · tach · pytest · zensical — the python infra blueprint of every e-stack system$(RESET)\n\n"
	@awk 'BEGIN{FS=":.*##"} /^[a-z][a-zA-Z0-9_-]*:.*##/{printf "  $(GREEN)%-12s$(RESET) $(GRAY)%s$(RESET)\n",$$1,$$2}' $(MAKEFILE_LIST)

# — env —
install: ## full setup: sync deps + git hooks
	@uv sync
	@uv run prek install
	@printf "$(GREEN)✓ ready$(RESET)\n"

sync: ## sync all deps (main + dev)
	@uv sync

lock: ## refresh uv lockfile
	@uv lock

# — gates —
lint: ## ruff check + format
	@uv run ruff check --fix $(PACKAGE) tests $(wildcard scripts)
	@uv run ruff format $(PACKAGE) tests $(wildcard scripts)

type: ## ty type check
	@uv run ty check

arch: ## enforce import architecture (tach)
	@uv run tach check

validate: ## validate pyproject.toml against schema
	@uv run validate-pyproject pyproject.toml

seal: ## the project's Claude hooks and settings match their seal, .claude/SHA256SUMS (none: nothing sealed); `taxis workspace seal` reseals, from the Triad
	@test ! -f .claude/SHA256SUMS || bash -c 'cd .claude && sha256sum --quiet --strict -c SHA256SUMS && diff <( (ls settings.json 2>/dev/null; find hooks -type f 2>/dev/null) | LC_ALL=C sort) <(awk "{print \$$2}" SHA256SUMS)'

harden: ## zizmor audit of GitHub Actions workflows (templates assemble them at generation)
	@test -d .github/workflows && uv run zizmor --persona=regular .github/workflows || echo "no workflows assembled: e-taxis writes them"

law: ## the house laws no tool names (e-law, catalog eager) [P=paths]
	@uv run law check $(P)

catalog-seal: ## rewrite the base's seal, .law/catalog/eager/SHA256SUMS: the base's maintainers run it after an edit
	@cd $(CATALOG)/eager && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | xargs sha256sum > SHA256SUMS

catalog-check: ## offline: the base matches its seal, file for file; warns of a project's own rules in .law/catalog/local
	@cd $(CATALOG)/eager && sha256sum --quiet --strict -c SHA256SUMS && diff <(find . -type f ! -name SHA256SUMS | LC_ALL=C sort) <(awk '{print $$2}' SHA256SUMS)
	@ids=$$(grep -hoE '^- id: .+' $(CATALOG)/local/rules/*.yml 2>/dev/null | sed 's/^- id: //'); \
	[ -z "$$ids" ] || printf "$(BOLD)WARNING$(RESET) a project's own rule: reverse it into e-arkhetypo common's eager and findr-lib's findr, then re-land: %s\n" "$$ids"

catalog-test: ## the base proves itself, every rule against its own cases, by the e-law that reads it ($(LAW_TEST)), not common's pin
	@uvx --from 'e-law[python]==$(LAW_TEST)' law test --catalog $(CATALOG)/eager

hooks: ## run all prek hooks on every file (ruff, ty, tach, zizmor, gitleaks)
	@uv run prek run --all-files

# — tests —
test: ## run tests, benchmarks out by default [TESTARGS='-k expr']
	@uv run pytest tests $(TESTARGS) -n auto -q

affected: ## the tests of this change: each changed src file's mirror and every changed test file, in parallel — the TDD loop; the whole suite is CI's
	@base=$$(git merge-base HEAD origin/HEAD 2>/dev/null || git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main); \
	changed=$$( { git diff --name-only --relative $$base; git ls-files --others --exclude-standard; } | sort -u ); \
	files=$$(echo "$$changed" | sed -nE 's#^src/(.*)/([^/]+)\.py$$#tests/unit/\1/test_\2.py#p; s#^(tests/.*/test_[^/]+\.py)$$#\1#p' | while read f; do [ -f "$$f" ] && echo "$$f"; done | sort -u); \
	orphans=$$(echo "$$changed" | grep -E '^src/.*\.py$$' | while read s; do t=$$(echo "$$s" | sed -E 's#^src/(.*)/([^/]+)\.py$$#tests/unit/\1/test_\2.py#'); [ -f "$$s" ] && [ ! -f "$$t" ] && echo "$$s"; done); \
	[ -z "$$orphans" ] || echo "affected: no mirror test for: $$orphans"; \
	if [ -n "$$files" ]; then uv run pytest $$files -n auto -q; else echo "affected: no test mirrors this change"; fi

integration: ## the tests that need a real service (Postgres at POSTGRES_TEST_DSN, the emulators, the models); an error when one does not answer
	@uv run pytest tests -m integration -n auto -q

cov: ## run tests with coverage gate (fail under 90%), benchmarks out like the CI matrix
	@uv run pytest tests $(TESTARGS) --cov --cov-report=term-missing

offline: ## the suite minus the integration tier, in a container with no network: proves no unit test reaches a service
	@docker run --rm --network none --user "$$(id -u):$$(id -g)" -e HOME=/tmp/home \
		-v "$$HOME/.local/share/uv:$$HOME/.local/share/uv:ro" -v "$(CURDIR):$(CURDIR)" -w "$(CURDIR)" \
		ubuntu:24.04 .venv/bin/python -m pytest tests -m "not integration" -q -p no:cacheprovider

# — docs —
docs: ## serve docs site live at :8000
	@uv run zensical serve

docs-build: ## strict docs build to site/
	@uv run zensical build --strict

# — aggregate —
check: lint type arch validate law seal catalog-check test ## fast local gate: lint + type + arch + validate + law + test
ci: lint type arch validate law seal catalog-check catalog-test harden docs-build cov ## full pipeline: every gate CI runs, in one command

# — release —
release: ## cut a GitHub release via the release workflow [args: patch|minor|major]
	@gh workflow run release.yml -f bump=$(or $(ARGS),patch)
	@sleep 5
	@gh run watch --exit-status $$(gh run list --workflow release.yml --limit 1 --json databaseId --jq '.[0].databaseId')

ci-vars: ## list optional CI/CD gates (all inert by default) and their defaults
	@printf "$(BOLD)optional CI/CD gates$(RESET) $(GRAY)— enable: gh variable set NAME --body true · manifest: .github/ci.vars.example$(RESET)\n\n"
	@grep -E '^[A-Z][A-Z0-9_]*=' .github/ci.vars.example

clean: ## remove caches + build artifacts
	@find . -type d \( -name __pycache__ -o -name .pytest_cache -o -name .ruff_cache \) -exec rm -rf {} + 2>/dev/null || true
	@rm -rf dist build *.egg-info .coverage .coverage.* .ty_cache site
	@printf "$(GREEN)✓ clean$(RESET)\n"

%:
	@:

changelog: ## fold the done branches' .ergon/changelog fragments into CHANGELOG.md and open the fold PR
	@taxis changelog fold --pr --yes
