"""
Tests for scripts/extract_primer.py — section extraction and depth filtering.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.extract_primer import extract_sections, rule_sort_key


# ---------------------------------------------------------------------------
# rule_sort_key
# ---------------------------------------------------------------------------

class TestRuleSortKey:
    def test_section_header(self):
        assert rule_sort_key("116.0") == (116, 0, "")

    def test_numbered_rule(self):
        assert rule_sort_key("116.1") == (116, 1, "")

    def test_lettered_subrule(self):
        assert rule_sort_key("116.1a") == (116, 1, "a")

    def test_deep_lettered_subrule(self):
        assert rule_sort_key("704.5k") == (704, 5, "k")

    def test_ordering(self):
        rules = ["704.5b", "704.5a", "704.1", "704.0", "704.5"]
        assert sorted(rules, key=rule_sort_key) == [
            "704.0", "704.1", "704.5", "704.5a", "704.5b"
        ]


# ---------------------------------------------------------------------------
# extract_sections — full depth
# ---------------------------------------------------------------------------

class TestExtractSectionsFull:
    def test_returns_string(self):
        result = extract_sections([("704", "704")])
        assert isinstance(result, str)

    def test_contains_section_header(self):
        result = extract_sections([("704", "704")])
        assert "## 704." in result

    def test_includes_lettered_subrules(self):
        result = extract_sections([("704", "704")])
        # 704.5a, 704.5b, … should all be present
        assert "704.5a" in result
        assert "704.5b" in result

    def test_range_includes_all_sections(self):
        result = extract_sections([("116", "117")])
        assert "## 116." in result
        assert "## 117." in result

    def test_excludes_sections_outside_range(self):
        result = extract_sections([("704", "704")])
        lines = result.splitlines()
        # No line should *start* with a rule number from outside the requested section.
        assert not any(l.startswith("116.") for l in lines)
        assert not any(l.startswith("702.") for l in lines)

    def test_empty_sections_returns_empty(self):
        result = extract_sections([])
        assert result.strip() == ""


# ---------------------------------------------------------------------------
# extract_sections — top depth (no lettered subrules)
# ---------------------------------------------------------------------------

class TestExtractSectionsTop:
    def test_no_lettered_subrules_in_702(self):
        result = extract_sections([("702", "702", "top")])
        lines = result.splitlines()
        for line in lines:
            # No line should start with "702.Na" (digit followed by letter)
            import re
            assert not re.match(r"^702\.\d+[a-z]", line), (
                f"Lettered subrule found in top-only section: {line}"
            )

    def test_top_level_keywords_present(self):
        result = extract_sections([("702", "702", "top")])
        assert "702.19" in result   # Trample header
        assert "702.2" in result    # Deathtouch header
        assert "702.11" in result   # Hexproof header

    def test_section_header_still_present(self):
        result = extract_sections([("702", "702", "top")])
        assert "## 702." in result

    def test_full_sections_unaffected_alongside_top(self):
        # 704 full + 702 top: 704 lettered subrules must still appear
        result = extract_sections([("702", "702", "top"), ("704", "704")])
        import re
        assert not any(
            re.match(r"^702\.\d+[a-z]", line) for line in result.splitlines()
        ), "702 lettered subrule leaked into top-only output"
        assert "704.5a" in result, "704.5a missing from full-depth section"

    def test_default_depth_is_full(self):
        # A 2-tuple should behave identically to ("704", "704", "full")
        result_implicit = extract_sections([("704", "704")])
        result_explicit = extract_sections([("704", "704", "full")])
        assert result_implicit == result_explicit
