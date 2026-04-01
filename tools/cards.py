"""
Card data: Scryfall API access, card formatting, and rulings formatting.
"""

import time
import requests
import config


# ---------------------------------------------------------------------------
# Scryfall API
# ---------------------------------------------------------------------------

def _scryfall_get(path: str, params: dict) -> dict:
    """GET from Scryfall with rate-limit delay. Raises on HTTP errors."""
    time.sleep(config.SCRYFALL_DELAY)
    url = config.SCRYFALL_BASE + path
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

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
        header = f"Name: {data.get('name')}  [layout: {data.get('layout', 'unknown')}]"
        face_blocks = [_format_face(face) for face in card_faces]
        parts = [header] + face_blocks
        if data.get("keywords"):
            parts.append(f"Keywords: {', '.join(data['keywords'])}")
        return "\n".join(parts)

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


def _format_rulings(rulings: list[dict]) -> str:
    """Format a list of Scryfall ruling dicts into a readable string."""
    wotc = [r for r in rulings if r.get("source") == "wotc"]
    if not wotc:
        return "Official Rulings: none"
    wotc.sort(key=lambda r: r["published_at"], reverse=True)
    lines = "\n".join(f"  [{r['published_at']}] {r['comment']}" for r in wotc)
    return f"Official Rulings:\n{lines}"


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------

def fetch_card(card_name: str) -> tuple[dict | None, list[dict], str | None]:
    """
    Fetch card data and rulings from Scryfall.
    Returns (card_data, rulings, error_message).
    On success error_message is None; on failure card_data is None, rulings is [].
    """
    try:
        data = _scryfall_get("/cards/named", {"fuzzy": card_name})
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return None, [], f"Card not found: {card_name}. Check spelling."
        return None, [], "Could not reach Scryfall."
    except requests.RequestException:
        return None, [], "Could not reach Scryfall."

    try:
        rulings_data = _scryfall_get(f"/cards/{data['id']}/rulings", {})
        rulings = rulings_data.get("data", [])
    except (requests.HTTPError, requests.RequestException, KeyError):
        rulings = []

    return data, rulings, None
