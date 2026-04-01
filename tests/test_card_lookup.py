"""
Tests for tools/cards.py and tools/tools.lookup_card.
All network tests are offline: requests.get is fully mocked.
"""

import pytest
from unittest.mock import patch, MagicMock
import requests

from tools.cards import _format_card, _format_rulings, fetch_card
from tools.tools import lookup_card


# ---------------------------------------------------------------------------
# Canned Scryfall responses
# ---------------------------------------------------------------------------

EMPTY_RULINGS = {"data": []}
WOTC_RULINGS = {
    "data": [
        {"source": "wotc", "published_at": "2021-03-19", "comment": "This is a ruling."},
    ]
}

NORMAL_CARD = {
    "id": "bird-id-001",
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
    "id": "jace-id-001",
    "name": "Jace, the Mind Sculptor",
    "layout": "normal",
    "mana_cost": "{2}{U}{U}",
    "type_line": "Legendary Planeswalker — Jace",
    "oracle_text": "+2: Look at the top card of target player's library...",
    "loyalty": "3",
    "keywords": [],
}

TRANSFORM_DFC = {
    "id": "delver-id-001",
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
    "id": "bonecrusher-id-001",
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
    "id": "valki-id-001",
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
        assert "Birds of Paradise" in _format_card(NORMAL_CARD)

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
        assert "transform" in _format_card(TRANSFORM_DFC).lower()

    def test_transform_dfc_shows_both_faces(self):
        out = _format_card(TRANSFORM_DFC)
        assert "Delver of Secrets" in out
        assert "Insectile Aberration" in out

    def test_transform_dfc_back_face_empty_mana_cost(self):
        lines = _format_card(TRANSFORM_DFC).splitlines()
        insectile_idx = next(
            i for i, l in enumerate(lines) if l.strip().startswith("Name: Insectile")
        )
        assert "N/A" in lines[insectile_idx + 1]

    def test_transform_dfc_keywords_shown(self):
        out = _format_card(TRANSFORM_DFC)
        assert "Keywords:" in out
        assert "Transform" in out

    def test_adventure_shows_both_faces(self):
        out = _format_card(ADVENTURE_CARD)
        assert "Bonecrusher Giant" in out
        assert "Stomp" in out

    def test_adventure_creature_face_has_pt(self):
        assert "4/3" in _format_card(ADVENTURE_CARD)

    def test_adventure_spell_face_no_pt(self):
        assert "Instant — Adventure" in _format_card(ADVENTURE_CARD)

    def test_modal_dfc_planeswalker_face_loyalty(self):
        assert "Loyalty: 5" in _format_card(MODAL_DFC)

    def test_modal_dfc_creature_face_pt(self):
        assert "2/1" in _format_card(MODAL_DFC)


# ---------------------------------------------------------------------------
# _format_rulings unit tests (no network)
# ---------------------------------------------------------------------------

class TestFormatRulings:
    def test_empty_list(self):
        assert "none" in _format_rulings([]).lower()

    def test_non_wotc_excluded(self):
        rulings = [{"source": "scryfall", "published_at": "2021-01-01", "comment": "Note."}]
        assert "none" in _format_rulings(rulings).lower()

    def test_wotc_rulings_shown(self):
        rulings = [{"source": "wotc", "published_at": "2021-01-01", "comment": "A ruling."}]
        assert "A ruling." in _format_rulings(rulings)

    def test_sorted_most_recent_first(self):
        rulings = [
            {"source": "wotc", "published_at": "2010-01-01", "comment": "Old."},
            {"source": "wotc", "published_at": "2021-01-01", "comment": "New."},
        ]
        out = _format_rulings(rulings)
        assert out.index("2021") < out.index("2010")


# ---------------------------------------------------------------------------
# fetch_card tests (mocked network)
# ---------------------------------------------------------------------------

class TestFetchCard:
    def test_returns_card_data_and_rulings(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(WOTC_RULINGS)]):
            data, rulings, error = fetch_card("Birds of Paradise")
        assert error is None
        assert data["name"] == "Birds of Paradise"
        assert any(r["comment"] == "This is a ruling." for r in rulings)

    def test_404_returns_error(self):
        with patch("tools.cards.requests.get",
                   return_value=_mock_response({}, status_code=404)):
            data, rulings, error = fetch_card("Xyzzy")
        assert data is None
        assert rulings == []
        assert "not found" in error.lower()

    def test_network_error_returns_error(self):
        with patch("tools.cards.requests.get",
                   side_effect=requests.RequestException("timeout")):
            data, rulings, error = fetch_card("Birds of Paradise")
        assert data is None
        assert "scryfall" in error.lower()

    def test_rulings_fetch_failure_returns_empty_list(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD),
                                 requests.RequestException("timeout")]):
            data, rulings, error = fetch_card("Birds of Paradise")
        assert error is None
        assert data is not None
        assert rulings == []

    def test_two_scryfall_calls(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(EMPTY_RULINGS)]) as mock_get:
            fetch_card("Birds of Paradise")
        assert mock_get.call_count == 2

    def test_rate_limit_delay_called_twice(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(EMPTY_RULINGS)]):
            with patch("tools.cards.time.sleep") as mock_sleep:
                fetch_card("Birds of Paradise")
        assert mock_sleep.call_count == 2


# ---------------------------------------------------------------------------
# lookup_card tool tests (mocked network)
# ---------------------------------------------------------------------------

class TestLookupCard:
    def test_normal_card(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(EMPTY_RULINGS)]):
            result = lookup_card("Birds of Paradise")
        assert "Birds of Paradise" in result
        assert "{G}" in result

    def test_includes_rulings_when_present(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(WOTC_RULINGS)]):
            result = lookup_card("Birds of Paradise")
        assert "Official Rulings" in result
        assert "This is a ruling." in result

    def test_shows_none_when_no_rulings(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(NORMAL_CARD), _mock_response(EMPTY_RULINGS)]):
            result = lookup_card("Birds of Paradise")
        assert "Official Rulings: none" in result

    def test_transform_dfc(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(TRANSFORM_DFC), _mock_response(EMPTY_RULINGS)]):
            result = lookup_card("Delver of Secrets")
        assert "Delver of Secrets" in result
        assert "Insectile Aberration" in result

    def test_adventure_card(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(ADVENTURE_CARD), _mock_response(EMPTY_RULINGS)]):
            result = lookup_card("Bonecrusher Giant")
        assert "Bonecrusher Giant" in result
        assert "Stomp" in result

    def test_404_returns_friendly_message(self):
        with patch("tools.cards.requests.get",
                   return_value=_mock_response({}, status_code=404)):
            result = lookup_card("Xyzzy the Nonexistent")
        assert "not found" in result.lower()

    def test_network_error_returns_friendly_message(self):
        with patch("tools.cards.requests.get",
                   side_effect=requests.RequestException("timeout")):
            result = lookup_card("Birds of Paradise")
        assert "scryfall" in result.lower()
