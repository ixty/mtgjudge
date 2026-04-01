"""
Tests for tools/cr.py (index loading and search_rules) and
tools/tools.search_comprehensive_rules (tool wrapper).

All tests run against the real CR file (data/MagicCompRules.txt).
They check structure and well-known facts rather than pinning exact rule counts.
"""

import pytest
from tools.cr import _cr_index, _cr_glossary, search_rules
from tools.tools import search_comprehensive_rules


# ---------------------------------------------------------------------------
# Index loading
# ---------------------------------------------------------------------------

class TestIndexLoading:
    def test_index_is_nonempty(self):
        assert len(_cr_index) > 0, "CR index loaded no rules"

    def test_index_has_plausible_size(self):
        assert 2500 < len(_cr_index) < 5000, (
            f"Unexpected rule count: {len(_cr_index)}"
        )

    def test_glossary_is_nonempty(self):
        assert len(_cr_glossary) > 0, "Glossary loaded no terms"

    def test_glossary_has_plausible_size(self):
        assert 300 < len(_cr_glossary) < 1000, (
            f"Unexpected glossary term count: {len(_cr_glossary)}"
        )

    def test_section_headers_present(self):
        for section in ["100.0", "116.0", "613.0", "702.0", "704.0"]:
            assert section in _cr_index, f"Section header {section} missing from index"

    def test_section_header_text(self):
        assert "State-Based Actions" in _cr_index["704.0"]
        assert "Interaction of Continuous Effects" in _cr_index["613.0"]

    def test_known_rules_present(self):
        known = ["100.1", "116.1", "117.1", "613.5", "614.1", "702.19", "704.5a"]
        for rn in known:
            assert rn in _cr_index, f"Rule {rn} missing from index"

    def test_rule_704_5a_text(self):
        assert "0 or less life" in _cr_index["704.5a"]

    def test_rule_702_19_is_trample_header(self):
        assert _cr_index["702.19"].strip() == "Trample"

    def test_lettered_subrules_present(self):
        for rn in ["704.5a", "704.5b", "704.5k", "704.5m"]:
            assert rn in _cr_index, f"Lettered subrule {rn} missing"

    def test_toc_not_duplicated(self):
        assert _cr_index.get("704.0") is not None

    def test_glossary_known_terms(self):
        expected = {
            "trample":    "702.19",
            "hexproof":   "702.11",
            "deathtouch": "702.2",
            "lifelink":   "702.15",
            "haste":      "702.10",
            "flying":     "702.9",
        }
        for term, expected_rule in expected.items():
            assert term in _cr_glossary, f"Glossary missing term '{term}'"
            assert _cr_glossary[term] == expected_rule, (
                f"Glossary['{term}'] = {_cr_glossary[term]!r}, expected {expected_rule!r}"
            )


# ---------------------------------------------------------------------------
# search_rules (returns dict)
# ---------------------------------------------------------------------------

class TestSearchRules:
    def test_returns_dict(self):
        assert isinstance(search_rules("trample"), dict)

    def test_trample_returns_702_19(self):
        # "702.19" may appear as a key or as a prefix of a subrule key (e.g. "702.19a")
        results = search_rules("trample damage assignment")
        assert any("702.19" in k for k in results)

    def test_layer_system_returns_613(self):
        results = search_rules("layer system continuous effects")
        assert any(k.startswith("613") for k in results)

    def test_state_based_actions_returns_704(self):
        results = search_rules("state-based actions lethal damage creature dies")
        assert any(k.startswith("704") for k in results)

    def test_empty_index_returns_empty_dict(self, monkeypatch):
        import tools.cr as mod
        monkeypatch.setattr(mod, "_cr_index", {})
        assert search_rules("trample") == {}

    def test_no_match_returns_empty_dict(self):
        assert search_rules("xyzzy quux frobnicate") == {}

    def test_see_rule_refs_followed(self):
        # Refs found in the PRIMARY top-N results should be added to the dict.
        # Refs found in those secondary additions are not recursively followed.
        import re
        import config
        _SEE_RULE_RE = re.compile(r'[Ss]ee rules?\s+(\d+\.\d+[a-z]*)')
        results = search_rules("trample damage assignment")
        primary_keys = list(results.keys())[:config.MAX_CR_RESULTS]
        for rn in primary_keys:
            for ref in _SEE_RULE_RE.findall(results[rn]):
                if ref in _cr_index:
                    assert ref in results, (
                        f"Primary CR {rn} says 'see rule {ref}' but it was not followed"
                    )


# ---------------------------------------------------------------------------
# search_comprehensive_rules tool (returns string, token-capped)
# ---------------------------------------------------------------------------

class TestSearchComprehensiveRules:
    def test_returns_string(self):
        assert isinstance(search_comprehensive_rules("trample"), str)

    def test_trample_returns_702_19(self):
        assert "702.19" in search_comprehensive_rules("trample damage assignment")

    def test_priority_returns_117(self):
        assert "117" in search_comprehensive_rules("priority stack instant response")

    def test_no_match_returns_not_found(self):
        assert "no matching rules found" in search_comprehensive_rules("xyzzy quux frobnicate").lower()

    def test_output_respects_token_cap(self):
        import config
        result = search_comprehensive_rules("the")
        assert len(result) <= config.MAX_CR_TOKENS + 200

    def test_empty_index_returns_not_found(self, monkeypatch):
        import tools.cr as mod
        monkeypatch.setattr(mod, "_cr_index", {})
        result = search_comprehensive_rules("trample")
        assert "no matching rules found" in result.lower() or "empty" in result.lower()
