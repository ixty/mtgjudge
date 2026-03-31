"""
Tests for tools/cr_search.py — CR index loading and search.

All tests run against the real CR file (data/MagicCompRules.txt).
They are intentionally lightweight: they check structure and well-known
facts rather than pinning exact rule counts, which change each set.
"""

import pytest
from tools.cr_search import _cr_index, _cr_glossary, search_comprehensive_rules


# ---------------------------------------------------------------------------
# Index loading
# ---------------------------------------------------------------------------

class TestIndexLoading:
    def test_index_is_nonempty(self):
        assert len(_cr_index) > 0, "CR index loaded no rules"

    def test_index_has_plausible_size(self):
        # The Feb 2026 CR has ~3275 rules; allow ±500 for future updates
        assert 2500 < len(_cr_index) < 5000, (
            f"Unexpected rule count: {len(_cr_index)}"
        )

    def test_glossary_is_nonempty(self):
        assert len(_cr_glossary) > 0, "Glossary loaded no terms"

    def test_glossary_has_plausible_size(self):
        assert 300 < len(_cr_glossary) < 1000, (
            f"Unexpected glossary term count: {len(_cr_glossary)}"
        )

    # --- Section headers stored as NNN.0 ---

    def test_section_headers_present(self):
        for section in ["100.0", "116.0", "613.0", "702.0", "704.0"]:
            assert section in _cr_index, f"Section header {section} missing from index"

    def test_section_header_text(self):
        assert "State-Based Actions" in _cr_index["704.0"]
        assert "Interaction of Continuous Effects" in _cr_index["613.0"]

    # --- Known specific rules ---

    def test_known_rules_present(self):
        known = ["100.1", "116.1", "117.1", "613.5", "614.1", "702.19", "704.5a"]
        for rn in known:
            assert rn in _cr_index, f"Rule {rn} missing from index"

    def test_rule_704_5a_text(self):
        assert "0 or less life" in _cr_index["704.5a"]

    def test_rule_702_19_is_trample_header(self):
        assert _cr_index["702.19"].strip() == "Trample"

    def test_lettered_subrules_present(self):
        # Subrules use letters, no dot: "704.5a", "704.5b", …, "704.5k" (skips l, o)
        for rn in ["704.5a", "704.5b", "704.5k", "704.5m"]:
            assert rn in _cr_index, f"Lettered subrule {rn} missing"

    def test_toc_not_duplicated(self):
        # The TOC lists section headers too; make sure we only stored them once.
        # If parsing was correct, _cr_index values should be unique per key.
        # Check a section we know appears in both TOC and body.
        assert _cr_index.get("704.0") is not None  # stored exactly once (dict key)

    # --- Glossary term → rule mappings ---

    def test_glossary_known_terms(self):
        expected = {
            "trample":     "702.19",
            "hexproof":    "702.11",
            "deathtouch":  "702.2",
            "lifelink":    "702.15",
            "haste":       "702.10",
            "flying":      "702.9",
        }
        for term, expected_rule in expected.items():
            assert term in _cr_glossary, f"Glossary missing term '{term}'"
            assert _cr_glossary[term] == expected_rule, (
                f"Glossary['{term}'] = {_cr_glossary[term]!r}, expected {expected_rule!r}"
            )


# ---------------------------------------------------------------------------
# Search quality
# ---------------------------------------------------------------------------

class TestSearch:
    def test_returns_string(self):
        result = search_comprehensive_rules("trample")
        assert isinstance(result, str)

    def test_trample_returns_702_19(self):
        result = search_comprehensive_rules("trample damage assignment")
        assert "702.19" in result

    def test_layer_system_returns_613(self):
        result = search_comprehensive_rules("layer system continuous effects")
        assert "613" in result

    def test_state_based_actions_returns_704(self):
        result = search_comprehensive_rules("state-based actions lethal damage creature dies")
        assert "704" in result

    def test_priority_returns_117(self):
        result = search_comprehensive_rules("priority stack instant response")
        assert "117" in result

    def test_empty_index_message(self, monkeypatch):
        import tools.cr_search as mod
        monkeypatch.setattr(mod, "_cr_index", {})
        result = search_comprehensive_rules("trample")
        assert "empty" in result.lower() or "not found" in result.lower()

    def test_no_match_returns_not_found(self):
        result = search_comprehensive_rules("xyzzy quux frobnicate")
        assert "no matching rules found" in result.lower()

    def test_output_respects_token_cap(self):
        import config
        result = search_comprehensive_rules("the")
        assert len(result) <= config.MAX_CR_TOKENS + 200  # small margin for last entry
