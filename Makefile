# HiBurn developer tasks. Run `make` (or `make help`) to list targets.
# Every target goes through uv and the locked project environment.

UV ?= uv
TESTPYPI_URL := https://test.pypi.org/legacy/
UV_INSTALL_URL := https://docs.astral.sh/uv/getting-started/installation/

.DEFAULT_GOAL := help
.PHONY: help check-uv install test run-tests build check-dist publish-test publish check-tag clean

help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-14s %s\n", $$1, $$2}'

check-uv:
	@command -v $(UV) >/dev/null 2>&1 || { \
		echo "error: uv not found ($(UV)). Install it: $(UV_INSTALL_URL)" >&2; exit 1; }

# --- Environment & tests ---------------------------------------------------------

install: check-uv ## Create/update the project environment from uv.lock
	$(UV) sync --locked

test: install ## Run the full test suite
	$(UV) run pytest -r p

run-tests: test ## Alias for 'test'

# --- Packaging -------------------------------------------------------------------

build: check-uv clean ## Build sdist + wheel into a clean dist/
	$(UV) build --out-dir dist

check-dist: build ## Validate metadata and smoke-test the wheel in a clean env
	$(UV) run twine check --strict dist/*
	$(UV) run --isolated --no-project --with dist/*.whl hiburn --help >/dev/null
	@echo "check-dist: OK"

# --- Releasing -------------------------------------------------------------------

publish-test: ## Upload to TestPyPI (needs TEST_PYPI_TOKEN)
	@test -n "$$TEST_PYPI_TOKEN" || { \
		echo "error: set TEST_PYPI_TOKEN to a TestPyPI API token (never commit it)" >&2; exit 1; }
	$(MAKE) --no-print-directory test check-dist
	UV_PUBLISH_TOKEN="$$TEST_PYPI_TOKEN" $(UV) publish --trusted-publishing never \
		--publish-url $(TESTPYPI_URL) dist/*

publish: ## Real PyPI releases are CI-only: prints how to tag a release
	@v=$$($(UV) version --short 2>/dev/null); \
	echo "Real PyPI releases are published by CI (.github/workflows/release.yml), not from this machine." >&2; \
	echo "To release v$$v: git tag v$$v && git push origin v$$v" >&2; \
	exit 1

check-tag: check-uv ## Verify TAG (e.g. TAG=v0.1.0) matches the package version
	@v=$$($(UV) version --short); \
	if [ "$(TAG)" != "v$$v" ]; then \
		echo "error: tag '$(TAG)' does not match package version 'v$$v'" >&2; exit 1; \
	fi; \
	echo "check-tag: $(TAG) OK"

clean: ## Remove build outputs and caches
	rm -rf dist build *.egg-info .pytest_cache
	find . -name __pycache__ -type d -not -path './.venv/*' -prune -exec rm -rf {} +
