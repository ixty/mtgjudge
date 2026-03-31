"""
Tests for tools/card_lookup.py — card formatting and error handling.
All tests are offline: requests.get is fully mocked.
"""

import pytest
from unittest.mock import patch, MagicMock
import requests

from tools.card_lookup import lookup_card, _format_card


# ---------------------------------------------------------------------------
# Canned Scryfall responses
# ---------------------------------------------------------------------------

NORMAL_CARD = {
    "name": "Birds of Paradise",
    "layout": "normal",
    "mana_cost": "{G}",
    "type_line": "Creature — Bird",
    "oracle_text": "Flying\n{T}: Add one mana of any color.",
    "power": "0",
    "toughness": "1",
    "keywords": ["Flying"],
}

PLANESWALKER_CARD = {
    "name": "Jace, the Mind Sculptor",
    "layout": "normal",
    "mana_cost": "{2}{U}{U}",
    "type_line": "Legendary Planeswalker — Jace",
    "oracle_text": "+2: Look at the top card of target player's library...",
    "loyalty": "3",
    "keywords": [],
}

TRANSFORM_DFC = {
    "name": "Delver of Secrets // Insectile Aberration",
    "layout": "transform",
    "type_line": "Creature — Human Wizard // Creature — Human Insect",
    "keywords": ["Flying", "Transform"],
    "card_faces": [
        {
            "name": "Delver of Secrets",
            "mana_cost": "{U}",
            "type_line": "Creature — Human Wizard",
            "oracle_text": "At the beginning of your upkeep, look at the top card of your library. You may reveal that card. If an instant or sorcery card is revealed this way, transform this creature.",
            "power": "1",
            "toughness": "1",
        },
        {
            "name": "Insectile Aberration",
            "mana_cost": "",
            "type_line": "Creature — Human Insect",
            "oracle_text": "Flying",
            "power": "3",
            "toughness": "2",
        },
    ],
}

ADVENTURE_CARD = {
    "name": "Bonecrusher Giant // Stomp",
    "layout": "adventure",
    "keywords": [],
    "card_faces": [
        {
            "name": "Bonecrusher Giant",
            "mana_cost": "{2}{R}",
            "type_line": "Creature — Giant",
            "oracle_text": "Whenever this creature becomes the target of a spell, this creature deals 2 damage to that spell's controller.",
            "power": "4",
            "toughness": "3",
        },
        {
            "name": "Stomp",
            "mana_cost": "{1}{R}",
            "type_line": "Instant — Adventure",
            "oracle_text": "Damage can't be prevented this turn. Stomp deals 2 damage to any target.",
        },
    ],
}

MODAL_DFC = {
    "name": "Valki, God of Lies // Tibalt, Cosmic Impostor",
    "layout": "modal_dfc",
    "keywords": [],
    "card_faces": [
        {
            "name": "Valki, God of Lies",
            "mana_cost": "{1}{B}",
            "type_line": "Legendary Creature — God",
            "oracle_text": "When Valki enters the battlefield...",
            "power": "2",
            "toughness": "1",
        },
        {
            "name": "Tibalt, Cosmic Impostor",
            "mana_cost": "{5}{B}{R}",
            "type_line": "Legendary Planeswalker — Tibalt",
            "oracle_text": "As Tibalt enters the battlefield...",
            "loyalty": "5",
        },
    ],
}


# ---------------------------------------------------------------------------
# Helper: build a mock requests.get response
# ---------------------------------------------------------------------------

def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    if status_code >= 400:
        http_err = requests.HTTPError(response=resp)
        resp.raise_for_status.side_effect = http_err
    else:
        resp.raise_for_status.return_value = None
    return resp


# ---------------------------------------------------------------------------
# _format_card unit tests (no network)
# ---------------------------------------------------------------------------

class TestFormatCard:
    def test_normal_card_contains_name(self):
        out = _format_card(NORMAL_CARD)
        assert "Birds of Paradise" in out

    def test_normal_card_mana_cost(self):
        assert "{G}" in _format_card(NORMAL_CARD)

    def test_normal_card_oracle_text(self):
        assert "Add one mana of any color" in _format_card(NORMAL_CARD)

    def test_normal_card_power_toughness(self):
        assert "0/1" in _format_card(NORMAL_CARD)

    def test_normal_card_keywords(self):
        assert "Flying" in _format_card(NORMAL_CARD)

    def test_planeswalker_shows_loyalty(self):
        out = _format_card(PLANESWALKER_CARD)
        assert "Loyalty: 3" in out
        assert "Power/Toughness" not in out

    def test_transform_dfc_shows_layout(self):
        out = _format_card(TRANSFORM_DFC)
        assert "transform" in out.lower()

    def test_transform_dfc_shows_both_faces(self):
        out = _format_card(TRANSFORM_DFC)
        assert "Delver of Secrets" in out
        assert "Insectile Aberration" in out

    def test_transform_dfc_back_face_empty_mana_cost(self):
        out = _format_card(TRANSFORM_DFC)
        # Back face has mana_cost="" — should display as N/A, not blank.
        # Find the indented face-name line (not the top-level combined name line).
        lines = out.splitlines()
        insectile_idx = next(
            i for i, l in enumerate(lines) if l.strip().startswith("Name: Insectile")
        )
        mana_line = lines[insectile_idx + 1]
        assert "N/A" in mana_line

    def test_transform_dfc_keywords_shown(self):
        out = _format_card(TRANSFORM_DFC)
        assert "Keywords:" in out
        assert "Transform" in out

    def test_adventure_shows_both_faces(self):
        out = _format_card(ADVENTURE_CARD)
        assert "Bonecrusher Giant" in out
        assert "Stomp" in out

    def test_adventure_creature_face_has_pt(self):
        out = _format_card(ADVENTURE_CARD)
        assert "4/3" in out

    def test_adventure_spell_face_no_pt(self):
        out = _format_card(ADVENTURE_CARD)
        # Stomp has no power/toughness — make sure we don't crash or invent one
        assert "Instant — Adventure" in out

    def test_modal_dfc_planeswalker_face_loyalty(self):
        out = _format_card(MODAL_DFC)
        assert "Loyalty: 5" in out

    def test_modal_dfc_creature_face_pt(self):
        out = _format_card(MODAL_DFC)
        assert "2/1" in out


# ---------------------------------------------------------------------------
# lookup_card integration tests (mocked network)
# ---------------------------------------------------------------------------

class TestLookupCard:
    def test_normal_card(self):
        with patch("tools.card_lookup.requests.get",
                   return_value=_mock_response(NORMAL_CARD)):
            result = lookup_card("Birds of Paradise")
        assert "Birds of Paradise" in result
        assert "{G}" in result

    def test_transform_dfc(self):
        with patch("tools.card_lookup.requests.get",
                   return_value=_mock_response(TRANSFORM_DFC)):
            result = lookup_card("Delver of Secrets")
        assert "Delver of Secrets" in result
        assert "Insectile Aberration" in result

    def test_adventure_card(self):
        with patch("tools.card_lookup.requests.get",
                   return_value=_mock_response(ADVENTURE_CARD)):
            result = lookup_card("Bonecrusher Giant")
        assert "Bonecrusher Giant" in result
        assert "Stomp" in result

    def test_404_returns_friendly_message(self):
        with patch("tools.card_lookup.requests.get",
                   return_value=_mock_response({}, status_code=404)):
            result = lookup_card("Xyzzy the Nonexistent")
        assert "not found" in result.lower()

    def test_network_error_returns_friendly_message(self):
        with patch("tools.card_lookup.requests.get",
                   side_effect=requests.RequestException("timeout")):
            result = lookup_card("Birds of Paradise")
        assert "scryfall" in result.lower()

    def test_rate_limit_delay_called(self):
        with patch("tools.card_lookup.requests.get",
                   return_value=_mock_response(NORMAL_CARD)):
            with patch("tools.card_lookup.time.sleep") as mock_sleep:
                lookup_card("Birds of Paradise")
        mock_sleep.assert_called_once()
