# MTG Judge Agent

CLI-based Magic: The Gathering rules assistant. Accepts natural-language questions,
cross-references the Comprehensive Rules and live Scryfall card data, and returns
cited, step-by-step rulings — entirely locally via Ollama.

---

## External dependencies

### Ollama

Ollama must be installed and running. It is **not** a Python package.

```bash
# Install (Debian/Ubuntu)
curl -fsSL https://ollama.com/install.sh | sh

# Or via apt if you have the Ollama repo configured
sudo apt install ollama
```

> The official Ollama `.deb` is available at https://ollama.com/download/linux

### System build tools (for Debian packaging only)

```bash
sudo apt install debhelper dh-python python3-all python3-setuptools python3-build
```

### Python runtime (>=3.11)

```bash
sudo apt install python3 python3-pip python3-venv
```

---

## Python setup

### Option A — virtual environment (development)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Option B — install as a Python package (editable)

```bash
pip install -e .
```

This installs the `mtgjudge` console script.

---

## Pull Ollama models

Both models run **sequentially** — never simultaneously. Peak VRAM usage is ~10 GB
(the larger ruling model). Requires an NVIDIA RTX 3060 (12 GB) or equivalent.

```bash
ollama pull qwen2.5:7b        # research agent  (~5 GB VRAM)
ollama pull mistral-small3.1  # ruling agent    (~10 GB VRAM)
```

Alternative ruling model if VRAM is tight (~8 GB):

```bash
ollama pull qwen2.5:14b
```

Start Ollama before running the agent:

```bash
ollama serve
```

---

## Comprehensive Rules

The CR file must be present at `data/MagicCompRules.txt`.
Download the latest version from https://magic.wizards.com/en/rules

```bash
# Example — replace the URL with the current set's CR link
curl -o data/MagicCompRules.txt "https://media.wizards.com/2026/downloads/MagicCompRules_20260227.txt"
```

### Extract the rules primer

The ruling agent's system prompt includes a verbatim extract of the most
complex CR sections. Generate it once (and re-run after each CR update):

```bash
python scripts/extract_primer.py
# Output: prompts/rules_primer.txt
```

---

## Run

```bash
python cli.py
```

### CLI flags

| Flag | Description |
|---|---|
| `--research-model MODEL` | Override the research agent model (default: `ollama/qwen2.5:7b`) |
| `--ruling-model MODEL` | Override the ruling agent model (default: `ollama/mistral-small3.1`) |
| `--verbose` | Print the research context block and tool call traces |

```bash
# Example: use a lighter ruling model and enable verbose output
python cli.py --ruling-model ollama/qwen2.5:14b --verbose
```

Environment variables of the same name as config keys are also accepted:

```bash
RULING_MODEL=ollama/deepseek-r1:8b python cli.py
```

---

## Build a Python package (wheel / sdist)

```bash
pip install build
python -m build
# Output: dist/mtg_judge_agent-0.1.0-py3-none-any.whl
```

Install from the wheel:

```bash
pip install dist/mtg_judge_agent-0.1.0-py3-none-any.whl
mtgjudge
```

---

## Build a Debian package

```bash
# From the project root
dpkg-buildpackage -us -uc -b
# Output: ../mtg-judge-agent_0.1.0-1_all.deb

# Install
sudo dpkg -i ../mtg-judge-agent_0.1.0-1_all.deb
sudo apt-get install -f   # resolve any missing deps
```

> `smolagents` and `litellm` are not yet packaged in Debian; they will be
> installed via pip into the system Python or a venv even when using the .deb.

---

## Project layout

```
mtgjudge/
├── cli.py                  # Entry point — REPL loop
├── pipeline.py             # research → ruling orchestration
├── config.py               # All tuneable settings
├── agents/
│   ├── research_agent.py   # Small model + all tools
│   └── ruling_agent.py     # Strong model, no tools
├── tools/
│   ├── cr_search.py        # search_comprehensive_rules (CR index)
│   ├── card_lookup.py      # lookup_card (Scryfall)
│   └── card_rulings.py     # get_card_rulings (Scryfall)
├── prompts/
│   ├── research_header.txt # Research agent instructions
│   ├── behaviour_header.txt# Ruling agent role + answering rules
│   └── rules_primer.txt    # Generated CR extract (run extract_primer.py)
├── scripts/
│   └── extract_primer.py   # Builds rules_primer.txt from CR file
├── data/
│   └── MagicCompRules.txt  # Local CR file (download separately)
├── debian/                 # Debian packaging metadata
├── pyproject.toml
└── requirements.txt
```

---

## Update workflow (each new Magic set)

1. Download the new CR file to `data/MagicCompRules.txt`.
2. Re-run `python scripts/extract_primer.py` to regenerate `prompts/rules_primer.txt`.
3. Pull updated models if needed: `ollama pull <model>`.
