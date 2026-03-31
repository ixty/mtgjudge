"""
Smoke tests for agent initialisation — no Ollama required.

LiteLLMModel is patched out so these tests pass fully offline and fast.
They verify that both agents can be built without errors and are wired
up with the right tools, step limits, and instructions.
"""

from unittest.mock import MagicMock, patch
import pytest
from smolagents import ToolCallingAgent


def _mock_model():
    """Return a MagicMock that satisfies ToolCallingAgent's type expectations."""
    m = MagicMock()
    m.last_input_token_count = 0
    m.last_output_token_count = 0
    return m


# ---------------------------------------------------------------------------
# Research agent
# ---------------------------------------------------------------------------

class TestResearchAgent:
    def test_builds_without_error(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.research_agent import build_research_agent
            agent = build_research_agent()
            assert isinstance(agent, ToolCallingAgent)

    def test_has_three_tools(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.research_agent import build_research_agent
            agent = build_research_agent()
            # smolagents always adds final_answer; we expect our 3 + that 1
            assert len(agent.tools) == 4

    def test_tool_names(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.research_agent import build_research_agent
            agent = build_research_agent()
            names = set(agent.tools.keys())
            assert {"search_comprehensive_rules", "lookup_card", "get_card_rulings"} <= names

    def test_max_steps(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            import config
            from agents.research_agent import build_research_agent
            agent = build_research_agent()
            assert agent.max_steps == config.MAX_RESEARCH_STEPS

    def test_instructions_loaded(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.research_agent import build_research_agent
            agent = build_research_agent()
            # instructions is stored directly on the agent as agent.instructions
            assert "research" in agent.instructions.lower()


# ---------------------------------------------------------------------------
# Ruling agent
# ---------------------------------------------------------------------------

class TestRulingAgent:
    def test_builds_without_error(self):
        with patch("agents.ruling_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.ruling_agent import build_ruling_agent
            agent = build_ruling_agent()
            assert isinstance(agent, ToolCallingAgent)

    def test_has_no_tools(self):
        with patch("agents.ruling_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.ruling_agent import build_ruling_agent
            agent = build_ruling_agent()
            # Only the built-in FinalAnswerTool should be present
            non_final = [n for n in agent.tools if n != "final_answer"]
            assert non_final == []

    def test_max_steps(self):
        with patch("agents.ruling_agent.LiteLLMModel", return_value=_mock_model()):
            import config
            from agents.ruling_agent import build_ruling_agent
            agent = build_ruling_agent()
            assert agent.max_steps == config.MAX_RULING_STEPS

    def test_instructions_include_behaviour_header(self):
        with patch("agents.ruling_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.ruling_agent import _load_system_prompt
            prompt = _load_system_prompt()
            assert "judge" in prompt.lower()

    def test_instructions_include_primer(self):
        with patch("agents.ruling_agent.LiteLLMModel", return_value=_mock_model()):
            from agents.ruling_agent import _load_system_prompt
            prompt = _load_system_prompt()
            assert "MAGIC: THE GATHERING RULES REFERENCE" in prompt
