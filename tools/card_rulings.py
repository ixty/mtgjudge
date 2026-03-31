"""
Card rulings tool: fetches official WotC rulings from Scryfall.
"""

import time
import requests
from smolagents import tool
import config
from tools.card_lookup import _scryfall_get


@tool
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
    try:
        card = _scryfall_get("/cards/named", {"fuzzy": card_name})
        card_id = card["id"]
        rulings_data = _scryfall_get(f"/cards/{card_id}/rulings", {})
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return f"Card not found: {card_name}. Check spelling."
        return "Could not reach Scryfall."
    except requests.RequestException:
        return "Could not reach Scryfall."

    wotc_rulings = [
        r for r in rulings_data.get("data", []) if r.get("source") == "wotc"
    ]
    if not wotc_rulings:
        return f"No official rulings found for {card_name}."

    # Most recent first
    wotc_rulings.sort(key=lambda r: r["published_at"], reverse=True)
    lines = [f"[{r['published_at']}] {r['comment']}" for r in wotc_rulings]
    return "\n".join(lines)
