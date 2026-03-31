"""
CR search tool: parses the Comprehensive Rules .txt file into a rule index
and exposes search_comprehensive_rules() for the research agent.

Index layout
------------
_cr_index   : {rule_number: rule_text}
              rule_number examples: "100.1", "100.1a", "704.5k", "116.0" (section header)
_cr_glossary: {term_lower: rule_number}
              e.g. {"trample": "702.19", "deathtouch": "702.2"}
"""

import re
import sys
from smolagents import tool
import config

# ---------------------------------------------------------------------------
# Regexes
# ---------------------------------------------------------------------------

# Matches numbered/lettered rules:  "100.1. text"  or  "100.1a text"
# Group 1 = rule number ("100.1", "100.1a", "704.5k")
# The dot after the number is present for non-lettered rules, absent for lettered.
_RULE_RE = re.compile(r'^(\d+\.\d+[a-z]*)\.?\s+(.+)$')

# Matches section headers:  "100. General"  (only one numeric part before the dot)
# Won't match "100.1. text" because \.\s+ requires space immediately after the dot.
# Group 1 = section number ("100"), Group 2 = title ("General")
_SECTION_RE = re.compile(r'^(\d+)\.\s+(.+)$')

# Extracts rule references from glossary definitions: "See rule 702.19"
_GLOSS_REF_RE = re.compile(r'[Ss]ee rule (\d+\.\d+[a-z]*)')

# ---------------------------------------------------------------------------
# CR index — populated once at import time
# ---------------------------------------------------------------------------

_cr_index: dict[str, str] = {}    # {rule_number: rule_text}
_cr_glossary: dict[str, str] = {} # {term_lower: rule_number}


def _load_cr() -> None:
    """
    Parse the CR .txt file into _cr_index and _cr_glossary.
    Called once at module import. Errors are printed but not fatal (the CLI
    startup check in cli.py will catch a missing file before agents are built).
    """
    try:
        with open(config.CR_FILE_PATH, encoding="utf-8", errors="replace") as f:
            # Strip Windows CRLF; preserve blank lines as empty strings.
            lines = [line.rstrip("\r\n") for line in f]
    except FileNotFoundError:
        print(f"Warning: CR file not found at {config.CR_FILE_PATH}", file=sys.stderr)
        return

    # ------------------------------------------------------------------
    # Locate body and glossary boundaries.
    #
    # The file has two copies of every section header: one in the TOC
    # (lines ~11-179) and one in the actual body.  We skip the TOC by
    # waiting for the *second* occurrence of "1. Game Concepts".
    #
    # Layout (approximate line numbers in the Feb 2026 CR):
    #   11   : "1. Game Concepts"   ← TOC entry
    #  181   : "1. Game Concepts"   ← body starts here
    # 7014   : "Glossary"           ← glossary body
    # 9235   : "Credits"            ← glossary ends here
    # ------------------------------------------------------------------

    body_start: int | None = None
    glossary_start: int | None = None
    glossary_end: int = len(lines)
    seen_game_concepts = 0

    for i, line in enumerate(lines):
        if line == "1. Game Concepts":
            seen_game_concepts += 1
            if seen_game_concepts == 2:
                body_start = i
        elif line == "Glossary" and body_start is not None and glossary_start is None:
            glossary_start = i
        elif line == "Credits" and glossary_start is not None:
            glossary_end = i
            break

    if body_start is None:
        print("Warning: could not locate CR body — index will be empty.", file=sys.stderr)
        return

    rules_end = glossary_start if glossary_start is not None else glossary_end

    # ------------------------------------------------------------------
    # Parse rules body
    # ------------------------------------------------------------------
    for line in lines[body_start:rules_end]:
        if not line.strip():
            continue

        m = _RULE_RE.match(line)
        if m:
            _cr_index[m.group(1)] = m.group(2)
            continue

        m = _SECTION_RE.match(line)
        if m:
            # Store section headers as "NNN.0" so they're searchable.
            _cr_index[f"{m.group(1)}.0"] = m.group(2)

    # ------------------------------------------------------------------
    # Parse glossary  →  term_lower: first_referenced_rule_number
    # ------------------------------------------------------------------
    if glossary_start is None:
        return

    gloss_lines = lines[glossary_start + 1 : glossary_end]
    i = 0
    while i < len(gloss_lines):
        # Skip blank lines between entries.
        if not gloss_lines[i].strip():
            i += 1
            continue

        # First non-blank line after a gap is the term.
        term = gloss_lines[i].strip()
        i += 1

        # Collect definition lines (until next blank line).
        defn_parts: list[str] = []
        while i < len(gloss_lines) and gloss_lines[i].strip():
            defn_parts.append(gloss_lines[i].strip())
            i += 1

        if not defn_parts:
            continue

        defn = " ".join(defn_parts)
        refs = _GLOSS_REF_RE.findall(defn)
        if refs:
            _cr_glossary[term.lower()] = refs[0]


_load_cr()


# ---------------------------------------------------------------------------
# Search helpers
# ---------------------------------------------------------------------------

_PUNCT_RE = re.compile(r"[^\w\s]")
_STOPWORDS = {
    # Common English
    "a", "an", "the", "of", "in", "is", "it", "to", "and", "or", "that",
    "this", "be", "as", "at", "by", "for", "on", "with", "from", "if",
    "are", "was", "not", "no", "may", "its", "their", "they", "has", "have",
    "which", "when", "any", "all", "one", "each", "such", "more", "than",
    "least", "once", "into", "than", "would", "also", "only", "then",
    # Near-universal MTG doc words that appear in almost every rule
    "player", "players", "game", "object", "objects", "card", "cards",
    "permanent", "permanents", "ability", "abilities", "effect", "effects",
    "rule", "rules", "see", "following",
}


def _tokenise(text: str) -> list[str]:
    return [
        w for w in _PUNCT_RE.sub(" ", text.lower()).split()
        if w not in _STOPWORDS and len(w) > 1
    ]


def _score(rule_tokens: list[str], query_tokens: list[str]) -> int:
    """Count how many query tokens appear in the rule token list."""
    rule_set = set(rule_tokens)
    return sum(1 for t in query_tokens if t in rule_set)


# ---------------------------------------------------------------------------
# Tool
# ---------------------------------------------------------------------------

@tool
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
    if not _cr_index:
        return "CR index is empty — check that the CR file loaded correctly."

    query_tokens = _tokenise(query)
    if not query_tokens:
        return f"No matching rules found for '{query}'."

    # Collect rule numbers that the glossary says are relevant to this query.
    # Any rule number directly referenced by a matching glossary term is boosted.
    # Use word-level matching (not substring) to avoid "layer" matching "player".
    glossary_boosted: set[str] = set()
    for term, rule_num in _cr_glossary.items():
        term_words = set(_PUNCT_RE.sub(" ", term).split())
        if query_tokens and term_words and (term_words & set(query_tokens)):
            glossary_boosted.add(rule_num)
            # Also boost the whole subsection (e.g. term maps to 702.19 → boost all 702.19*)
            prefix = rule_num.rstrip("abcdefghijklmnopqrstuvwxyz")
            for rn in _cr_index:
                if rn.startswith(prefix):
                    glossary_boosted.add(rn)

    # Score every rule.
    scored: list[tuple[int, str]] = []
    for rule_num, rule_text in _cr_index.items():
        rule_tokens = _tokenise(rule_text + " " + rule_num)
        base = _score(rule_tokens, query_tokens)
        if base == 0 and rule_num not in glossary_boosted:
            continue
        boost = 3 if rule_num in glossary_boosted else 0
        scored.append((base + boost, rule_num))

    if not scored:
        return f"No matching rules found for '{query}'."

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = scored[: config.MAX_CR_RESULTS]

    # Format output, respecting the token cap.
    lines: list[str] = []
    total_chars = 0
    for _, rule_num in top:
        entry = f"CR {rule_num}: {_cr_index[rule_num]}"
        if total_chars + len(entry) > config.MAX_CR_TOKENS:
            break
        lines.append(entry)
        total_chars += len(entry) + 1  # +1 for newline

    return "\n".join(lines) if lines else f"No matching rules found for '{query}'."
