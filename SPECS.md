# Technical Specification: MTG Judge Agent

**Status:** Draft  
**Author:** TBD  
**Last Updated:** 2026-03-31  
**Stack:** Python · smolagents · ToolCallingAgent · Ollama · Scryfall API · Local CR file

---

## 1. Problem Statement

Magic: The Gathering rules interactions are notoriously complex. Authoritative rulings require cross-referencing the Comprehensive Rules (CR), a card's Oracle text, and understanding ordering systems like the layer system, the stack, priority, and replacement/prevention effects. Today, players and judges handle this manually — a slow, error-prone process that requires either deep rules expertise or digging through a 300-page document.

This project delivers a CLI-based rules assistant that accepts natural-language questions, reasons over the CR and live card data, and returns structured, citable rulings. It uses a two-agent pipeline: a fast research agent that gathers all relevant rules and card data, followed by a more capable ruling agent that reasons over that context and delivers a final answer.

---

## 2. Versioned Roadmap

| | Version 1 | Version 2 |
|---|---|---|
| **Knowledge strategy** | Option A (retrieval) + Option B (prompt extract) | Option C (TF-IDF) or Option D (Modelfile) — TBD |
| **CR search** | Keyword / term-frequency search | TF-IDF ranked retrieval or baked model |
| **System prompt** | Dense domain primer (key rules embedded verbatim) | Revised based on chosen v2 strategy |
| **Research model** | `mistral-small3.1` (7–8B, ~5GB VRAM) | Same or updated after benchmarking |
| **Ruling model** | `mistral-small3.1` (full Q4, ~10GB VRAM) | Same or updated after benchmarking |

---

## 3. Goals

- Accept multi-turn, natural-language rules questions over a CLI session.
- Use a dedicated research agent to exhaustively gather all relevant CR rules and card data before any ruling is attempted.
- Use a dedicated ruling agent to reason over the assembled context and deliver a cited, step-by-step ruling.
- Handle advanced interactions: layers (613), the stack and priority (116–117), replacement effects (614–615), triggered abilities (603), state-based actions (704), combat (506–511), and common keyword abilities.
- Cite the specific CR rule numbers and Oracle text that underpin each ruling.
- Maintain conversation history within a session so follow-up questions have context.

## 4. Non-Goals

- No web UI — CLI only.
- No persistent storage of past sessions between runs.
- No deck-building, card search, or tournament management features.
- No fine-tuning of the underlying model (deferred to v3+).
- No multi-user or networked deployment.

---

## 5. Architecture Overview

```
User (CLI)
    │
    ▼
cli.py
    │  ConversationHistory (in-memory)
    │
    ▼
pipeline.py  ──────────────────────────────────────────────────
    │
    ├─► [1] ResearchAgent  (ToolCallingAgent — fast model)
    │       │  system_prompt: research_header.txt
    │       │  LiteLLM → Ollama (RESEARCH_MODEL)
    │       │
    │       ├── Tool: search_comprehensive_rules(query)
    │       │       └── cr_index.py (parsed CR .txt)
    │       │
    │       ├── Tool: lookup_card(card_name)
    │       │       └── Scryfall /cards/named
    │       │
    │       └── Tool: get_card_rulings(card_name)
    │               └── Scryfall /cards/{id}/rulings
    │
    │   [Markdown context block assembled by pipeline.py]
    │
    └─► [2] RulingAgent  (ToolCallingAgent — stronger model)
            │  system_prompt: behaviour_header.txt + rules_primer.txt
            │  LiteLLM → Ollama (RULING_MODEL)
            │  (no tools — reasons only over the context block)
            │
            └── Final ruling returned to cli.py → printed to user
```

All state is local. No data leaves the machine except Scryfall API calls.

---

## 6. Hardware Constraints & Model Selection

**Dev environment:** NVIDIA RTX 3060 — 12GB VRAM.

Both models run sequentially (never simultaneously), so the constraint is: the larger of the two models must fit within 12GB. VRAM estimates below are for Q4_K_M quantisation via Ollama.

| Role | Model | Est. VRAM | Notes |
|---|---|---|---|
| Research (Agent 1) | `qwen2.5:7b` | ~5GB | Fast, strong tool-calling, fits easily |
| Ruling (Agent 2) | `mistral-small3.1` | ~10GB | Purpose-built for instruction/reasoning, fits within 12GB |

Sequential execution means peak VRAM usage = max(Agent 1, Agent 2) = ~10GB, leaving ~2GB headroom for the OS and Ollama overhead. **Do not run both agents concurrently.**

**Alternative ruling model if `mistral-small3.1` causes VRAM pressure:** `qwen2.5:14b` at Q4_K_M (~8GB). Slightly less capable but more comfortable on 12GB.

**If deeper reasoning is needed for the ruling agent:** `deepseek-r1:8b` (~5GB) produces explicit chain-of-thought traces. Smaller than mistral-small but its reasoning traces are useful for auditing complex layer rulings.

Override both models via CLI flags or environment variables (see §12).

---

## 7. Dual-Agent Pipeline (`pipeline.py`)

The pipeline orchestrates the two agents in sequence for each user turn.

```python
def run_pipeline(user_question: str, conversation_history: list) -> str:
    # Step 1: Research
    context_block = research_agent.run(
        build_research_prompt(user_question, conversation_history)
    )
    # Step 2: Ruling
    ruling = ruling_agent.run(
        build_ruling_prompt(user_question, context_block, conversation_history)
    )
    return ruling
```

### 7.1 Step 1 — Research Agent

**Model:** `RESEARCH_MODEL` (default: `ollama/qwen2.5:7b`)  
**Tools:** all three tools (`search_comprehensive_rules`, `lookup_card`, `get_card_rulings`)  
**System prompt:** `prompts/research_header.txt` (see §8.1)  
**Max steps:** 16 (research may require many chained tool calls)

The research agent receives the user's question and is instructed to gather everything that could be relevant before returning. It must not attempt to rule — its only job is comprehensive retrieval.

**Research depth requirement — recursive lookup:** The research agent must follow references. When a retrieved CR rule mentions another rule number, or when a card's Oracle text uses a keyword ability, the agent must look those up too. For example:

- User asks about trample → agent retrieves CR 702.19 (trample) → sees a reference to combat damage assignment (CR 510) → retrieves CR 510 as well.
- User asks about Teferi, Time Raveler → agent looks up the card → sees "cast spells only any time they could cast a sorcery" → retrieves CR 307 (sorcery timing) and CR 116 (priority) as supporting rules.

The research agent should continue expanding until either no new rule references appear in the retrieved text, or `max_steps` is reached.

**Research agent prompt instructions (summary for `research_header.txt`):**
```
You are a Magic: The Gathering rules researcher. Your job is to gather ALL rules
and card data relevant to the user's question. You do not make rulings.

Instructions:
1. Identify every card mentioned. Call lookup_card for each one.
2. Call get_card_rulings for each card — official rulings often clarify interactions.
3. Identify every rules concept involved. Call search_comprehensive_rules for each.
4. Read the results. If they reference other rule numbers or keyword abilities,
   look those up too. Repeat until no new references appear.
5. When done, output a single structured markdown context block (see output format).
   Do not add commentary, analysis, or a ruling. Only gathered facts.
```

### 7.2 Handoff — Markdown Context Block

The research agent's final output is a structured markdown document passed verbatim to the ruling agent. The format must be consistent so the ruling agent can parse it reliably.

```markdown
## MTG Rules Research Context

### Question
<the user's original question, verbatim>

### Cards
#### <Card Name>
- **Mana Cost:** ...
- **Type:** ...
- **Oracle Text:** ...
- **Keywords:** ...
- **Official Rulings:**
  - [YYYY-MM-DD] ...

### Relevant Rules
#### CR <NNN.Na> — <Rule title or first few words>
<full rule text>

#### CR <NNN.Nb> ...

### Notes
<any ambiguities or gaps the research agent noticed — e.g. "Could not find a ruling
specifically addressing this combination. The ruling agent should apply CR 614.9
(affected player chooses order) directly.">
```

The pipeline captures this output from the research agent and injects it into the ruling agent's prompt. The context block is **not** shown to the user.

### 7.3 Step 2 — Ruling Agent

**Model:** `RULING_MODEL` (default: `ollama/mistral-small3.1`)  
**Tools:** none — the ruling agent reasons only over the context block. It must not make additional tool calls.  
**System prompt:** `prompts/behaviour_header.txt` + `prompts/rules_primer.txt` (see §9)  
**Max steps:** 4 (single reasoning pass expected; low cap prevents runaway loops)

The ruling agent receives: (a) the behaviour header + rules primer as its system prompt, (b) the markdown context block from the research agent, and (c) the original user question. It produces a final ruling with cited rule numbers and card text.

**Ruling agent input prompt structure:**
```
[system prompt: behaviour_header + rules_primer]

[user turn]:
The following context has been gathered by a research agent. Use it — and only it —
plus the rules in your system prompt to answer the question. Do not call any tools.
Cite every CR rule number you rely on.

---
<markdown context block>
---

Question: <user's original question>
```

---

## 8. Research Agent System Prompt (`research_header.txt`)

The research header is intentionally lean — the research agent's job is tool use, not knowledge. It does not receive the rules primer (that would waste context window on the smaller model). It only needs clear instructions on what to retrieve and how to format the output.

Key instructions to include (full prose in the actual file):
- Look up every card mentioned, including cards referenced by other cards' Oracle text.
- Search for every rules concept mentioned, including those referenced by retrieved rules.
- Follow cross-references recursively until no new references appear or max_steps is reached.
- Output only the structured markdown context block. No analysis, no ruling, no commentary.
- If a tool call returns no results, note it in the `### Notes` section of the context block.

---

## 9. Ruling Agent System Prompt (Option B — v1)

The ruling agent carries the full domain knowledge. Its system prompt is the behaviour header plus the rules primer.

### 9.1 Behaviour Header (`behaviour_header.txt`)

```
You are an authoritative, impartial Magic: The Gathering rules judge.
You will be given a pre-assembled research context. Base your ruling entirely on that
context and the rules embedded in this system prompt. Do not call any tools.

RULES FOR ANSWERING:
1. Base your ruling only on the context block and the rules in this system prompt.
2. Always cite the CR rule number(s) that support each step of your reasoning.
3. Always quote Oracle text verbatim from the context block, never from memory.
4. For layer interactions, walk through every applicable layer in order (1–8).
5. For stack and priority questions, state explicitly who holds priority and what
   options each player has at each point.
6. For replacement effects, state which player chooses the order when multiple
   replacements apply to the same event (CR 614.9).
7. If the research context is insufficient to make a definitive ruling, say so
   clearly and recommend consulting a certified judge.
8. Structure your answer: brief conclusion first, then step-by-step reasoning,
   then cited rules.
```

### 9.2 Rules Primer (`rules_primer.txt`)

Verbatim extract from the CR covering the domains most critical to complex rulings. Loaded from file and appended to the behaviour header at startup.

| Domain | CR sections | ~Tokens | Rationale |
|---|---|---|---|
| Turn structure | 500–511 | ~1,500 | Phase/step order, priority windows |
| Stack & priority | 116–117 | ~2,500 | Core to almost every interaction |
| Replacement & prevention effects | 614–615 | ~2,500 | High complexity, frequent edge cases |
| Layer system | 613 | ~2,000 | Most misunderstood area in competitive play |
| State-based actions | 704 | ~2,000 | Lethal damage, legend rule, planeswalker rule |
| Triggered abilities | 603 | ~1,500 | Trigger conditions, stack timing |
| Combat | 506–511 | ~2,000 | Attackers/blockers, damage assignment |
| Damage & life | 119–120 | ~1,000 | Prevention, lifelink, infect |
| Keyword abilities | 702 (selected) | ~2,500 | Hexproof, indestructible, trample, deathtouch, lifelink, flash, haste, vigilance, first/double strike, menace, reach, flying, ward, protection, shroud, regenerate, persist, undying |
| Mana abilities | 605 | ~500 | Don't use the stack — common misconception |
| Copy effects | 706 | ~1,000 | What copies do and don't inherit |

**Total estimated primer:** ~19,000 tokens. Fits comfortably within `mistral-small3.1`'s 128k context window alongside the context block and conversation history.

### 9.3 Primer Extraction

```bash
# Extract and build rules_primer.txt from the local CR file
python scripts/extract_primer.py data/MagicCompRules.txt prompts/rules_primer.txt
```

`extract_primer.py` reads `CR_PRIMER_SECTIONS` from `config.py` and extracts those rule ranges verbatim. Re-run after each CR update (every major set release).

### 9.4 Prompt Assembly at Startup

```python
# agent.py
with open("prompts/behaviour_header.txt") as f:
    header = f.read()
with open("prompts/rules_primer.txt") as f:
    primer = f.read()

RULING_SYSTEM_PROMPT = (
    header
    + "\n\n--- MAGIC: THE GATHERING RULES REFERENCE ---\n\n"
    + primer
)
```

---

## 10. Tool Specifications

All three tools are registered on the **research agent only**. The ruling agent has no tools.

### 10.1 `search_comprehensive_rules`

```python
def search_comprehensive_rules(query: str) -> str:
    """
    Search the Magic: The Gathering Comprehensive Rules for rules relevant
    to the given query. Returns matching rule numbers and their full text.

    Args:
        query: A rules concept or keyword, e.g. "trample damage assignment",
               "planeswalker uniqueness", "convoke", "layer timestamp".
    Returns:
        Up to 10 matching rule entries formatted as 'CR NNN.Na: <text>'.
    """
```

**Implementation (v1 — keyword search):**
- Parse CR `.txt` at startup into `{rule_number: rule_text}`. Cache; never re-parse per call.
- Section headers stored as `NNN.0` for searchability.
- Parse CR glossary into `{term: rule_number}`. Boost results when the query contains a glossary term.
- Tokenise query, compute term-frequency score over all rules, return top 10.
- Hard-cap output at `MAX_CR_TOKENS` characters.

**Return format:**
```
CR 702.19: Trample...
CR 702.19a: Trample is a static ability...
CR 510.1: ...
```

### 10.2 `lookup_card`

```python
def lookup_card(card_name: str) -> str:
    """
    Fetch a Magic: The Gathering card's Oracle text, type line, mana cost,
    power/toughness, loyalty, and keywords from Scryfall.

    Always use this tool for card text — never rely on training knowledge,
    as Oracle text may have changed due to errata.

    Args:
        card_name: Exact or approximate card name.
    Returns:
        Formatted card attributes.
    """
```

- `GET https://api.scryfall.com/cards/named?fuzzy={card_name}`
- Return: `name`, `mana_cost`, `type_line`, `oracle_text`, `power`, `toughness`, `loyalty`, `keywords`.
- For DFCs and adventures, return all faces labelled.
- `time.sleep(0.1)` between calls. Graceful error strings on 404 or network failure. No caching.

### 10.3 `get_card_rulings`

```python
def get_card_rulings(card_name: str) -> str:
    """
    Retrieve official WotC rulings for a Magic: The Gathering card from Scryfall.
    Use this alongside lookup_card — official rulings frequently clarify edge cases
    that the Oracle text alone does not resolve.

    Args:
        card_name: The card's name.
    Returns:
        Dated official rulings, most recent first.
    """
```

- `GET /cards/named?fuzzy={card_name}` → Scryfall ID → `GET /cards/{id}/rulings`
- Filter `source: wotc` only. Sort by date descending.
- If none: `"No official rulings found for {card_name}."`.

---

## 11. Project Structure

```
mtg-judge-agent/
├── cli.py                      # Entry point, REPL loop, conversation history
├── pipeline.py                 # Orchestrates research → ruling sequence
├── agents/
│   ├── __init__.py
│   ├── research_agent.py       # ResearchAgent init (small model + all tools)
│   └── ruling_agent.py         # RulingAgent init (strong model, no tools)
├── tools/
│   ├── __init__.py
│   ├── cr_search.py            # search_comprehensive_rules + CR parser/index
│   ├── card_lookup.py          # lookup_card
│   └── card_rulings.py         # get_card_rulings
├── prompts/
│   ├── research_header.txt     # Research agent instructions (§8)
│   ├── behaviour_header.txt    # Ruling agent role + answering rules (§9.1)
│   └── rules_primer.txt        # Verbatim CR extract (§9.2) — update per set
├── scripts/
│   └── extract_primer.py       # Extracts rules_primer.txt from CR file
├── data/
│   └── MagicCompRules.txt      # Local CR file — gitignore if repo is public
├── config.py
├── requirements.txt
└── README.md
```

---

## 12. Configuration (`config.py`)

```python
# File paths
CR_FILE_PATH        = "data/MagicCompRules.txt"

# Models — run sequentially, never concurrently (12GB VRAM constraint)
RESEARCH_MODEL      = "ollama/qwen2.5:7b"       # ~5GB VRAM
RULING_MODEL        = "ollama/mistral-small3.1"  # ~10GB VRAM
OLLAMA_BASE         = "http://localhost:11434"
MODEL_TEMPERATURE   = 0.15                        # low for deterministic rulings

# Scryfall
SCRYFALL_BASE       = "https://api.scryfall.com"
SCRYFALL_DELAY      = 0.1        # seconds between API calls

# Research agent
MAX_RESEARCH_STEPS  = 16         # allow deep recursive rule lookups
MAX_CR_RESULTS      = 10
MAX_CR_TOKENS       = 3000       # hard cap on search_comprehensive_rules output

# Ruling agent
MAX_RULING_STEPS    = 4          # single reasoning pass; low cap prevents loops

# Rules primer sections (start_rule, end_rule inclusive)
CR_PRIMER_SECTIONS = [
    ("116", "117"),   # Stack and priority
    ("119", "120"),   # Damage and life
    ("500", "511"),   # Turn structure + combat
    ("603", "603"),   # Triggered abilities
    ("605", "605"),   # Mana abilities
    ("613", "613"),   # Layer system
    ("614", "615"),   # Replacement and prevention effects
    ("702", "702"),   # Keyword abilities
    ("704", "704"),   # State-based actions
    ("706", "706"),   # Copy effects
]
```

All values can be overridden by environment variables of the same name.

**CLI flags:**
```
--research-model  Override RESEARCH_MODEL
--ruling-model    Override RULING_MODEL
--verbose         Print research context block and tool call traces
```

---

## 13. Dependencies

```
# requirements.txt
smolagents>=1.0.0
litellm>=1.30.0
requests>=2.31.0
```

Pull both models before first run:
```bash
ollama pull qwen2.5:7b
ollama pull mistral-small3.1
ollama serve
```

---

## 14. Version 2 — Knowledge Strategy Options (TBD)

Choose after running the §15 benchmark against v1. The failure mode determines the option.

### Option C — TF-IDF Ranked Search

Replace keyword search in `search_comprehensive_rules` with a `TfidfVectorizer` (scikit-learn). Handles paraphrase queries that keyword search misses (e.g. "what happens when two effects conflict" retrieving CR 613 without the word "layer"). Index persisted to `data/cr_tfidf.pkl`; rebuilt automatically if the CR file is newer.

**Additional dependency:** `scikit-learn>=1.3.0`  
**Choose if:** v1 benchmark failures are caused by the wrong CR rules being retrieved.

### Option D — Ollama Modelfile with Baked Primer

Bake the behaviour header and rules primer into a custom Ollama model so the system prompt costs zero tokens per turn on the ruling agent.

```dockerfile
# Modelfile.ruling
FROM mistral-small3.1
SYSTEM """
[behaviour_header contents]
--- MAGIC: THE GATHERING RULES REFERENCE ---
[rules_primer contents]
"""
PARAMETER temperature 0.15
PARAMETER num_ctx 32768
```

```bash
ollama create mtg-judge-ruling -f Modelfile.ruling
```

`scripts/build_modelfile.py` assembles and registers the model. Must be re-run after each CR update.

**Choose if:** v1 benchmark failures are caused by context-window pressure or latency from the large system prompt.

---

## 15. Acceptance Test Scenarios

Run these against v1 before considering v2. For each scenario, verify: (a) the research agent retrieved the correct rules and card data, and (b) the ruling agent cited those rules correctly in its answer.

| Domain | CR | Example question |
|---|---|---|
| Layer system | 613 | "Humility and Glorious Anthem are both in play. What is my 2/2 creature's P/T?" |
| Layers — timestamp | 613.7 | "My opponent played Kaalia, then I played Humility. Does Kaalia keep her abilities?" |
| Stack & priority | 116–117 | "Can I cast an instant after my opponent activates a planeswalker ability but before it resolves?" |
| Replacement effects — ordering | 614.9 | "Leyline of the Void and Rest in Peace both apply. Who chooses which applies first?" |
| Prevention effects | 615 | "Can damage be redirected after it is prevented?" |
| State-based actions | 704 | "My creature has 3 toughness and has taken 3 damage. When does it die?" |
| Triggered abilities | 603 | "My creature dies triggering its own ability. Does the ability still resolve?" |
| Combat — trample + deathtouch | 702 | "How much trample damage gets through if my attacker has deathtouch?" |
| Combat — first strike ordering | 702.7 | "My first striker kills the blocker in first strike combat. Does regular combat damage still happen?" |
| Indestructible + damage | 702.12 | "Can a creature with indestructible die from state-based actions?" |
| Hexproof vs targeting | 702.11 | "Can I target my own hexproof creature with a spell?" |
| Protection | 702.16 | "Does protection from red prevent damage from a red source that isn't targeting the creature?" |
| Mana abilities | 605 | "Does my opponent get to respond to my Birds of Paradise tapping for mana?" |
| Copy effects | 706 | "If I copy a spell with targets, do I choose new targets for the copy?" |
| Recursive research | 613 + 702 + 704 | "My opponent controls Humility. I attack with a creature that has deathtouch. My opponent blocks with a 1/1. Does my creature's deathtouch still work?" |

---

## 16. Error Handling

| Scenario | Behaviour |
|---|---|
| Card not found on Scryfall | Tool returns: `"Card not found: {name}. Check spelling."` Research agent notes it in the context block's Notes section. |
| Scryfall network error | Tool returns: `"Could not reach Scryfall."` Research agent notes it. Ruling agent flags the gap in its answer. |
| CR file missing at startup | Print error, exit code 1. |
| Primer file missing at startup | Print warning, continue with behaviour header only. |
| CR search returns no results | Tool returns: `"No matching rules found for '{query}'."` Research agent tries a different query. |
| Research agent hits max_steps | Pipeline logs a warning. Passes whatever context was gathered to the ruling agent, which flags any gaps. |
| Ruling agent hits max_steps | Catch smolagents error, return: `"Could not produce a ruling in the allowed steps. Try rephrasing or breaking the question into parts."` |
| Ollama not reachable (either agent) | Catch LiteLLM error, print: `"Cannot connect to Ollama at {OLLAMA_BASE}. Is it running?"` |

---

## 17. Open Questions

1. **Primer token budget:** Measure the actual extracted token count with `tiktoken` before finalising. The ~19k estimate may be too large or small depending on how verbose the CR is in the selected sections.
2. **Context block size:** The research agent's markdown output may be large if many rules and cards are retrieved. Does `mistral-small3.1` degrade when given a 10k-token context block plus 19k-token primer? Benchmark empirically.
3. **Recursive research termination:** The "repeat until no new references appear" instruction is qualitative. Consider adding a `seen_rules: set` the research agent tracks explicitly, or limiting recursion depth to 3 hops.
4. **Scryfall in-session cache:** A `dict` cache keyed on card name (cleared on exit) would reduce latency with no freshness risk. Worth adding in v1?
5. **v2 choice — C vs D:** Retrieval failures in §15 → Option C. Context/latency failures → Option D.
6. **CR update automation:** Should the CLI warn if `MagicCompRules.txt` is older than 90 days?

---

## 18. External Links & Resources

### Rules & Card Data
- **Comprehensive Rules (official, updated each set):** https://magic.wizards.com/en/rules
- **Scryfall API documentation:** https://scryfall.com/docs/api
- **Scryfall bulk data downloads (full card JSON):** https://scryfall.com/docs/api/bulk-data
- **MTGJSON — structured card and ruling data:** https://mtgjson.com
- **MTG Wiki rules reference:** https://mtg.fandom.com/wiki/Magic:_The_Gathering_Wiki

### Datasets for Fine-tuning (v3+)
- **MTGJSON AllCards.json** — complete Oracle text, rulings, legalities, and metadata for every card ever printed: https://mtgjson.com/downloads/all-files/
- **Scryfall bulk card data** — alternative card dataset with richer image and printing metadata: https://scryfall.com/docs/api/bulk-data
- **MTG Stack Exchange** — thousands of community Q&A pairs on rules interactions, scrapeable for supervised fine-tuning data: https://boardgames.stackexchange.com/questions/tagged/magic-the-gathering
- **Judge Academy articles & policy documents** — authoritative judge-level explanations of complex rules interactions: https://judgeacademy.com
- **Comprehensive Rules changelog** — diffs between CR versions, useful for understanding how rules evolve: https://yawgatog.com/resources/magic-rules/ (unofficial, well-maintained archive)
- **MTG Salvation Rules Q&A forum** — large archive of community rules discussions: https://www.mtgsalvation.com/forums/magic-fundamentals/magic-rulings

### Tooling & Libraries
- **smolagents documentation:** https://huggingface.co/docs/smolagents
- **LiteLLM documentation (Ollama integration):** https://docs.litellm.ai/docs/providers/ollama
- **Ollama model library:** https://ollama.com/library
- **scikit-learn TF-IDF guide (for v2 Option C):** https://scikit-learn.org/stable/modules/feature_extraction.html#tf-idf-term-weighting
- **Hugging Face PEFT / LoRA (for v3 fine-tuning):** https://huggingface.co/docs/peft
- **Unsloth — efficient LoRA fine-tuning on consumer GPUs:** https://github.com/unslothai/unsloth
