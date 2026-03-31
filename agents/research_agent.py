"""
Research agent: small-model ToolCallingAgent that gathers all relevant CR rules
and card data for a given question. Returns a structured markdown context block.
"""

from smolagents import ToolCallingAgent, LiteLLMModel
import config
from tools.cr_search import search_comprehensive_rules
from tools.card_lookup import lookup_card
from tools.card_rulings import get_card_rulings


def _load_system_prompt() -> str:
    with open("prompts/research_header.txt") as f:
        return f.read()


def build_research_agent() -> ToolCallingAgent:
    model = LiteLLMModel(
        model_id=config.RESEARCH_MODEL,
        api_base=config.OLLAMA_BASE,
        temperature=config.MODEL_TEMPERATURE,
    )
    return ToolCallingAgent(
        tools=[search_comprehensive_rules, lookup_card, get_card_rulings],
        model=model,
        instructions=_load_system_prompt(),
        max_steps=config.MAX_RESEARCH_STEPS,
    )
