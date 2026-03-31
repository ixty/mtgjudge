VENV        := .venv
PYTHON      := $(VENV)/bin/python
PIP         := $(VENV)/bin/pip
PYTEST      := $(VENV)/bin/pytest

CR_FILE     := data/MagicCompRules.txt
PRIMER_OUT  := prompts/rules_primer.txt

.DEFAULT_GOAL := help

# ─── virtual environment & dependencies ──────────────────────────────────────

$(VENV)/bin/activate: requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -r requirements.txt
	touch $(VENV)/bin/activate

.PHONY: venv
venv: $(VENV)/bin/activate  ## Create .venv and install Python dependencies

.PHONY: deps
deps: venv  ## Alias for venv

# ─── Ollama models ───────────────────────────────────────────────────────────

.PHONY: models
models:  ## Pull both Ollama models (requires ollama serve to be running)
	ollama pull qwen2.5:7b
	ollama pull mistral-small3.1

# ─── primer generation ───────────────────────────────────────────────────────

$(PRIMER_OUT): $(CR_FILE) $(VENV)/bin/activate
	$(PYTHON) scripts/extract_primer.py $(PRIMER_OUT)

.PHONY: primer
primer: $(VENV)/bin/activate  ## Regenerate prompts/rules_primer.txt from the CR file
	$(PYTHON) scripts/extract_primer.py $(PRIMER_OUT)

# ─── tests ───────────────────────────────────────────────────────────────────

.PHONY: test
test: $(VENV)/bin/activate  ## Run the test suite
	$(PYTEST) tests/

.PHONY: test-v
test-v: $(VENV)/bin/activate  ## Run the test suite (verbose)
	$(PYTEST) tests/ -v

.PHONY: test-fast
test-fast: $(VENV)/bin/activate  ## Run tests, stop on first failure
	$(PYTEST) tests/ -x -q

# ─── run ─────────────────────────────────────────────────────────────────────

.PHONY: run
run: $(VENV)/bin/activate $(PRIMER_OUT)  ## Start the interactive REPL
	$(PYTHON) cli.py

# ─── build ───────────────────────────────────────────────────────────────────

.PHONY: build
build: $(VENV)/bin/activate  ## Build a Python wheel and sdist into dist/
	$(PIP) install --quiet build
	$(PYTHON) -m build

.PHONY: deb
deb:  ## Build a Debian .deb package (output in parent directory)
	@dpkg -l pybuild-plugin-pyproject > /dev/null 2>&1 || \
	  (echo "Installing missing build dep: pybuild-plugin-pyproject" && \
	   sudo apt-get install -y pybuild-plugin-pyproject)
	dpkg-buildpackage -us -uc -b

# ─── clean ───────────────────────────────────────────────────────────────────

.PHONY: clean
clean:  ## Remove build artefacts and caches (keeps .venv and data/)
	rm -rf dist/ build/ *.egg-info
	find . -type d -name __pycache__ -not -path './.venv/*' -exec rm -rf {} +
	find . -type f -name '*.pyc'     -not -path './.venv/*' -delete
	find . -type d -name '*.dist-info' -exec rm -rf {} +

.PHONY: clean-all
clean-all: clean  ## Full clean including .venv (re-run 'make venv' afterwards)
	rm -rf $(VENV)

# ─── help ────────────────────────────────────────────────────────────────────

.PHONY: help
help:  ## Show this help
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ \
	  { printf "  %-14s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
