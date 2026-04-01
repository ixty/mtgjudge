"""
Agent-facing tools. Each tool writes raw data to the active ResearchCollector
and returns a formatted string for the LLM's context window.
"""

from smolagents import tool
import config
from tools.cards import fetch_card, _format_card, _format_rulings
from tools.cr import search_rules

_collector = None


def set_collector(collector) -> None:
    """Register the ResearchCollector that tools should write raw data into."""
    global _collector
    _collector = collector


@tool
def lookup_card(card_name: str) -> str:
    """
    Fetch a Magic: The Gathering card's Oracle text, type line, mana cost,
    power/toughness, loyalty, keywords, and official rulings from Scryfall.

    Always use this tool for card text — never rely on training knowledge,
    as Oracle text may have changed due to errata.

    Args:
        card_name: Exact or approximate card name.

    Returns:
        Formatted card attributes and official rulings, with each face shown
        separately for double-faced and adventure cards.
    """
    card_data, rulings, error = fetch_card(card_name)
    if error:
        return error
    if _collector is not None:
        _collector.add_card(card_name, card_data, rulings)
    return _format_card(card_data) + "\n" + _format_rulings(rulings)


@tool
def search_comprehensive_rules(query: str) -> str:
    """
    Search the Magic: The Gathering Comprehensive Rules for rules relevant
    to the given query. Returns matching rule numbers and their full text,
    following any "see rule NNN.Na" cross-references automatically.

    Args:
        query: A rules concept or keyword, e.g. "trample damage assignment",
               "planeswalker uniqueness", "convoke", "layer timestamp".

    Returns:
        Matching rule entries formatted as 'CR NNN.Na: <text>'.
    """
    rules = search_rules(query)
    if not rules:
        return f"No matching rules found for '{query}'."
    if _collector is not None:
        _collector.add_rules(rules)
    # Return token-capped string for the LLM — the collector already has all rules.
    lines: list[str] = []
    total_chars = 0
    for num, text in rules.items():
        entry = f"CR {num}: {text}"
        if total_chars + len(entry) > config.MAX_CR_TOKENS:
            break
        lines.append(entry)
        total_chars += len(entry) + 1
    return "\n".join(lines) if lines else f"No matching rules found for '{query}'."
