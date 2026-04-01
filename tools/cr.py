"""
Comprehensive Rules: file loading, index building, and rule searching.
"""

import re
import sys
import config


# ---------------------------------------------------------------------------
# Regexes
# ---------------------------------------------------------------------------

_RULE_RE = re.compile(r'^(\d+\.\d+[a-z]*)\.?\s+(.+)$')
_SECTION_RE = re.compile(r'^(\d+)\.\s+(.+)$')
_GLOSS_REF_RE = re.compile(r'[Ss]ee rule (\d+\.\d+[a-z]*)')
_SEE_RULE_RE = re.compile(r'[Ss]ee rules?\s+(\d+\.\d+[a-z]*)')


# ---------------------------------------------------------------------------
# CR index — populated once at import time
# ---------------------------------------------------------------------------

_cr_index: dict[str, str] = {}
_cr_glossary: dict[str, str] = {}


def _load_cr() -> None:
    try:
        with open(config.CR_FILE_PATH, encoding="utf-8", errors="replace") as f:
            lines = [line.rstrip("\r\n") for line in f]
    except FileNotFoundError:
        print(f"Warning: CR file not found at {config.CR_FILE_PATH}", file=sys.stderr)
        return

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

    for line in lines[body_start:rules_end]:
        if not line.strip():
            continue
        m = _RULE_RE.match(line)
        if m:
            _cr_index[m.group(1)] = m.group(2)
            continue
        m = _SECTION_RE.match(line)
        if m:
            _cr_index[f"{m.group(1)}.0"] = m.group(2)

    if glossary_start is None:
        return

    gloss_lines = lines[glossary_start + 1: glossary_end]
    i = 0
    while i < len(gloss_lines):
        if not gloss_lines[i].strip():
            i += 1
            continue
        term = gloss_lines[i].strip()
        i += 1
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
    "a", "an", "the", "of", "in", "is", "it", "to", "and", "or", "that",
    "this", "be", "as", "at", "by", "for", "on", "with", "from", "if",
    "are", "was", "not", "no", "may", "its", "their", "they", "has", "have",
    "which", "when", "any", "all", "one", "each", "such", "more", "than",
    "least", "once", "into", "than", "would", "also", "only", "then",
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
    rule_set = set(rule_tokens)
    return sum(1 for t in query_tokens if t in rule_set)


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search_rules(query: str) -> dict[str, str]:
    """
    Search the CR index for rules matching query.

    Returns {rule_num: rule_text} ordered by relevance, with "see rule NNN.Na"
    references followed and appended. Returns an empty dict on no match.
    """
    print(f"  [cr] query={query!r}", flush=True)

    if not _cr_index:
        print("  [cr] ERROR: index is empty", flush=True)
        return {}

    query_tokens = _tokenise(query)
    print(f"  [cr] tokens={query_tokens}", flush=True)

    if not query_tokens:
        print("  [cr] no usable tokens after stop-word removal", flush=True)
        return {}

    glossary_boosted: set[str] = set()
    matched_terms: list[str] = []
    for term, rule_num in _cr_glossary.items():
        term_words = set(_PUNCT_RE.sub(" ", term).split())
        if query_tokens and term_words and (term_words & set(query_tokens)):
            matched_terms.append(f"{term!r}→{rule_num}")
            glossary_boosted.add(rule_num)
            prefix = rule_num.rstrip("abcdefghijklmnopqrstuvwxyz")
            for rn in _cr_index:
                if rn.startswith(prefix):
                    glossary_boosted.add(rn)

    if matched_terms:
        print(f"  [cr] glossary hits: {', '.join(matched_terms)}", flush=True)
        print(f"  [cr] boosted rule numbers: {len(glossary_boosted)}", flush=True)
    else:
        print("  [cr] no glossary hits", flush=True)

    scored: list[tuple[int, str]] = []
    for rule_num, rule_text in _cr_index.items():
        rule_tokens = _tokenise(rule_text + " " + rule_num)
        base = _score(rule_tokens, query_tokens)
        if base == 0 and rule_num not in glossary_boosted:
            continue
        boost = 3 if rule_num in glossary_boosted else 0
        scored.append((base + boost, rule_num))

    print(f"  [cr] candidates before cap: {len(scored)}", flush=True)

    if not scored:
        print("  [cr] no matches found", flush=True)
        return {}

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = scored[: config.MAX_CR_RESULTS]

    # Build result dict (insertion order = relevance order)
    selected: dict[str, str] = {rn: _cr_index[rn] for _, rn in top}

    # Follow "see rule NNN.Na" references
    followed: list[str] = []
    for rule_text in list(selected.values()):
        for ref in _SEE_RULE_RE.findall(rule_text):
            if ref not in selected and ref in _cr_index:
                selected[ref] = _cr_index[ref]
                followed.append(ref)
    if followed:
        print(f"  [cr] followed see-rule refs: {followed}", flush=True)

    print(f"  [cr] returning {len(selected)} rules", flush=True)
    return selected
