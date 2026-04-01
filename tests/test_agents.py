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
    def _get_agent(self, mock_model):
        """Force recreation of the cached agent with a mock model."""
        import agents.research_agent as mod
        mod._agent = None
        mod._collector = None
        agent, _ = mod._get_agent_and_collector()
        return agent

    def test_builds_without_error(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            agent = self._get_agent(_mock_model())
            assert isinstance(agent, ToolCallingAgent)

    def test_has_two_tools(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            agent = self._get_agent(_mock_model())
            # smolagents always adds final_answer; we expect our 2 + that 1
            assert len(agent.tools) == 3

    def test_tool_names(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            agent = self._get_agent(_mock_model())
            names = set(agent.tools.keys())
            assert {"search_comprehensive_rules", "lookup_card"} <= names

    def test_max_steps(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            import config
            agent = self._get_agent(_mock_model())
            assert agent.max_steps == config.MAX_RESEARCH_STEPS

    def test_instructions_loaded(self):
        with patch("agents.research_agent.LiteLLMModel", return_value=_mock_model()):
            agent = self._get_agent(_mock_model())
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
