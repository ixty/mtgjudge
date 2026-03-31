"""
Card lookup tool: fetches Oracle text and metadata from Scryfall.

Handles single-face cards, double-faced cards (transform, modal_dfc, flip,
reversible_card), and adventure cards — all of which use Scryfall's card_faces
list.
"""

import time

import requests
from smolagents import tool

import config


def _scryfall_get(path: str, params: dict) -> dict:
    """GET from Scryfall with rate-limit delay. Raises on HTTP errors."""
    time.sleep(config.SCRYFALL_DELAY)
    url = config.SCRYFALL_BASE + path
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    return resp.json()


def _format_face(face: dict) -> str:
    """Format one card face (from card_faces list) into a readable block."""
    lines = [f"  Name: {face.get('name')}"]

    mana_cost = face.get("mana_cost", "")
    lines.append(f"  Mana Cost: {mana_cost if mana_cost else 'N/A'}")
    lines.append(f"  Type: {face.get('type_line', 'N/A')}")
    lines.append(f"  Oracle Text: {face.get('oracle_text', 'N/A')}")

    if face.get("power") is not None:
        lines.append(f"  Power/Toughness: {face['power']}/{face['toughness']}")
    if face.get("loyalty") is not None:
        lines.append(f"  Loyalty: {face['loyalty']}")
    if face.get("defense") is not None:
        lines.append(f"  Defense: {face['defense']}")

    return "\n".join(lines)


def _format_card(data: dict) -> str:
    """Format a Scryfall card object into a readable string."""
    card_faces = data.get("card_faces")

    if card_faces:
        # Multi-face card: DFC (transform / modal_dfc / flip / reversible_card)
        # or adventure. All relevant per-face fields live inside card_faces.
        header = f"Name: {data.get('name')}  [layout: {data.get('layout', 'unknown')}]"
        face_blocks = []
        for face in card_faces:
            face_blocks.append(_format_face(face))

        parts = [header] + face_blocks

        # Keywords are top-level for multi-face cards.
        if data.get("keywords"):
            parts.append(f"Keywords: {', '.join(data['keywords'])}")

        return "\n".join(parts)

    # Single-face card.
    lines = [
        f"Name: {data.get('name')}",
        f"Mana Cost: {data.get('mana_cost', 'N/A')}",
        f"Type: {data.get('type_line')}",
        f"Oracle Text: {data.get('oracle_text', 'N/A')}",
    ]
    if data.get("power") is not None:
        lines.append(f"Power/Toughness: {data['power']}/{data['toughness']}")
    if data.get("loyalty") is not None:
        lines.append(f"Loyalty: {data['loyalty']}")
    if data.get("defense") is not None:
        lines.append(f"Defense: {data['defense']}")
    if data.get("keywords"):
        lines.append(f"Keywords: {', '.join(data['keywords'])}")

    return "\n".join(lines)


@tool
def lookup_card(card_name: str) -> str:
    """
    Fetch a Magic: The Gathering card's Oracle text, type line, mana cost,
    power/toughness, loyalty, and keywords from Scryfall.

    Always use this tool for card text — never rely on training knowledge,
    as Oracle text may have changed due to errata.

    Args:
        card_name: Exact or approximate card name.

    Returns:
        Formatted card attributes, with each face shown separately for
        double-faced and adventure cards.
    """
    try:
        data = _scryfall_get("/cards/named", {"fuzzy": card_name})
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return f"Card not found: {card_name}. Check spelling."
        return "Could not reach Scryfall."
    except requests.RequestException:
        return "Could not reach Scryfall."

    return _format_card(data)
