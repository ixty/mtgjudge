# Implementation plan

Work through these in order. Each step is self-contained and testable before moving on.

---

## ~~1. Fix smolagents API mismatch in `agents/` — BLOCKING~~ ✓ DONE

**Files:** `agents/research_agent.py`, `agents/ruling_agent.py`

Both files pass `system_prompt=` to `ToolCallingAgent`. That kwarg does not exist in
smolagents 1.24. The correct kwarg is `instructions=`.
`max_steps=` is valid (it reaches `MultiStepAgent` via `**kwargs`).

```python
# wrong
ToolCallingAgent(..., system_prompt=_load_system_prompt(), max_steps=N)

# correct
ToolCallingAgent(..., instructions=_load_system_prompt(), max_steps=N)
```

Add a smoke-test: instantiate both agents with a mock `LiteLLMModel` (monkeypatch
`LiteLLMModel.__init__`) and assert no exception is raised. This gives us a fast,
Ollama-free check that the agent wiring is correct.

---

## ~~2. DFC and adventure card handling in `card_lookup.py`~~ ✓ DONE

**File:** `tools/card_lookup.py`

`_format_card` has a TODO for double-faced cards (DFCs) and adventure cards.
Scryfall returns a `card_faces` list instead of top-level `oracle_text` / `mana_cost`
for these layouts. Without handling this, DFC lookups return nearly empty output.

Layouts to handle:
- `card_faces` present (DFCs: transform, modal_dfc, flip, reversible_card): format
  each face separately, labelled "Front — Name" / "Back — Name".
- Adventure cards (`layout: adventure`): also use `card_faces`; label as
  "Creature — Name" / "Adventure — Name".

Add tests in a new `tests/test_card_lookup.py` using a fixture that replays canned
Scryfall JSON for a known DFC (e.g. Delver of Secrets) and a known adventure card
(e.g. Bonecrusher Giant).

---

## 3. Scryfall tool tests

**New file:** `tests/test_card_lookup.py`, `tests/test_card_rulings.py`

Mock `requests.get` with `monkeypatch` or `pytest-mock`. Test:
- `lookup_card`: happy path (normal card, DFC, adventure), 404, network error.
- `get_card_rulings`: happy path, no WotC rulings, 404, network error.
- Rate-limit delay: assert `time.sleep` is called between the two Scryfall requests
  in `get_card_rulings` (card lookup + rulings fetch).

No real network calls — tests must pass offline.

---

## 4. Conversation history in `pipeline.py`

**File:** `pipeline.py`

Currently `_build_research_prompt` and `_build_ruling_prompt` ignore `history`.

smolagents manages its own internal memory across turns via `reset=False` on
`agent.run()`. Strategy:
- First turn: `agent.run(prompt, reset=True)` (default).
- Subsequent turns: `agent.run(prompt, reset=False)` to keep prior tool calls and
  context in the agent's memory window.

`_build_research_prompt` should still prepend a brief prior-context summary for the
research agent (so it knows what cards/rules have already been discussed), assembled
from `history`. Keep it short — one line per prior exchange.

Update `run_pipeline` signature and tests accordingly.

---

## 5. Stale primer warning at startup

**File:** `cli.py`

If `prompts/rules_primer.txt` is older than `data/MagicCompRules.txt`, print a
warning before the REPL starts (not a hard error — the primer may still be valid):

```
Warning: rules_primer.txt predates MagicCompRules.txt. Run:
  python scripts/extract_primer.py
```

Also warn if `rules_primer.txt` contains the placeholder comment from the scaffold
(i.e. has not been generated yet at all).

---

## 6. `pyproject.toml` — add pytest config

**File:** `pyproject.toml`

Add so `pytest` works from any directory without manual `sys.path` fiddling in each
test file (the `conftest.py` trick works but is non-standard):

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

With `pythonpath = ["."]` the `conftest.py` `sys.path.insert` boilerplate can be
removed from individual test files.

---

## 7. `--verbose` wiring and output polish in `pipeline.py`

**File:** `pipeline.py`, `cli.py`

Currently verbose mode prints the raw context block string. Improve:
- Print each research agent tool call as it happens (smolagents step callbacks via
  `step_callbacks=` on the agent).
- Print a separator and token-count estimate before the ruling agent runs.
- Suppress smolagents' own internal logging unless `--verbose` is set (set
  `verbosity_level=LogLevel.WARNING` on agents when not verbose).

---

## Notes

- Steps 1–3 can be done in any order relative to each other, but step 1 must be done
  before any live agent testing.
- Steps 4 and 7 require step 1 to be done first.
- Step 5 and 6 are independent of everything else and can be done any time.
- No Ollama required for any of the above — all testable with mocks.
