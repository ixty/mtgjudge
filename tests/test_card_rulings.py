"""
Tests for rulings fetching and formatting via tools/cards.py.
Rulings are now fetched as part of fetch_card; _format_rulings handles display.
"""

import pytest
from unittest.mock import patch, MagicMock
import requests

from tools.cards import _format_rulings, fetch_card


CARD_RESPONSE = {"id": "abc-123", "name": "Lightning Bolt"}

RULINGS_WITH_WOTC = {
    "data": [
        {"source": "wotc", "published_at": "2010-08-15", "comment": "This deals 3 damage."},
        {"source": "wotc", "published_at": "2016-06-08", "comment": "Updated ruling."},
        {"source": "scryfall", "published_at": "2021-01-01", "comment": "Not a WotC ruling."},
    ]
}

RULINGS_NO_WOTC = {
    "data": [{"source": "scryfall", "published_at": "2021-01-01", "comment": "Community note."}]
}

RULINGS_EMPTY = {"data": []}


def _http_error(status_code: int) -> requests.HTTPError:
    resp = MagicMock()
    resp.status_code = status_code
    return requests.HTTPError(response=resp)


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    if status_code >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(response=resp)
    else:
        resp.raise_for_status.return_value = None
    return resp


# ---------------------------------------------------------------------------
# _format_rulings (pure formatting, no network)
# ---------------------------------------------------------------------------

class TestFormatRulings:
    def test_returns_wotc_rulings(self):
        rulings = RULINGS_WITH_WOTC["data"]
        out = _format_rulings(rulings)
        assert "This deals 3 damage." in out
        assert "Updated ruling." in out

    def test_excludes_non_wotc(self):
        rulings = RULINGS_WITH_WOTC["data"]
        out = _format_rulings(rulings)
        assert "Not a WotC ruling." not in out

    def test_most_recent_first(self):
        rulings = RULINGS_WITH_WOTC["data"]
        out = _format_rulings(rulings)
        assert out.index("2016-06-08") < out.index("2010-08-15")

    def test_no_wotc_rulings(self):
        assert "none" in _format_rulings(RULINGS_NO_WOTC["data"]).lower()

    def test_empty_list(self):
        assert "none" in _format_rulings([]).lower()


# ---------------------------------------------------------------------------
# fetch_card rulings behaviour (mocked network)
# ---------------------------------------------------------------------------

class TestFetchCardRulings:
    def test_happy_path_returns_rulings(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(CARD_RESPONSE),
                                 _mock_response(RULINGS_WITH_WOTC)]):
            _, rulings, error = fetch_card("Lightning Bolt")
        assert error is None
        assert any(r["comment"] == "This deals 3 damage." for r in rulings)

    def test_non_wotc_rulings_included_in_raw_data(self):
        # fetch_card returns all rulings; _format_rulings filters for display
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(CARD_RESPONSE),
                                 _mock_response(RULINGS_WITH_WOTC)]):
            _, rulings, _ = fetch_card("Lightning Bolt")
        sources = {r["source"] for r in rulings}
        assert "scryfall" in sources

    def test_card_not_found_404(self):
        with patch("tools.cards.requests.get",
                   return_value=_mock_response({}, status_code=404)):
            data, rulings, error = fetch_card("Xyzzy the Nonexistent")
        assert data is None
        assert "not found" in error.lower()

    def test_rulings_endpoint_failure_returns_empty(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(CARD_RESPONSE),
                                 requests.RequestException("timeout")]):
            data, rulings, error = fetch_card("Lightning Bolt")
        assert error is None
        assert rulings == []

    def test_network_error_on_card_lookup(self):
        with patch("tools.cards.requests.get",
                   side_effect=requests.RequestException("timeout")):
            data, rulings, error = fetch_card("Lightning Bolt")
        assert data is None
        assert "scryfall" in error.lower()

    def test_makes_two_scryfall_calls(self):
        with patch("tools.cards.requests.get",
                   side_effect=[_mock_response(CARD_RESPONSE),
                                 _mock_response(RULINGS_EMPTY)]) as mock_get:
            fetch_card("Lightning Bolt")
        assert mock_get.call_count == 2
        call_urls = [c.args[0] for c in mock_get.call_args_list]
        assert any("/cards/named" in u for u in call_urls)
        assert any("/rulings" in u for u in call_urls)
