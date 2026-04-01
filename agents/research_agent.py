"""
Research agent: small-model ToolCallingAgent that gathers all relevant CR rules
and card data for a given question.

Raw tool results are stored as Python objects in ResearchCollector and formatted
into the context block by build() — the LLM never writes the output.

Cards referenced as [cardname] in the prompt are looked up automatically before
the agent runs; the agent only needs to focus on CR rule searches.
"""

from smolagents import ToolCallingAgent, LiteLLMModel
import config
import tools.tools as agent_tools
from tools.tools import lookup_card, search_comprehensive_rules
from tools.cards import _format_card, _format_rulings

def _load_system_prompt() -> str:
    with open("prompts/research_header.txt") as f:
        return f.read()


class ResearchCollector:
    """Stores raw tool results and builds the context block from Python objects."""

    def reset(self, question: str) -> None:
        self.question = question
        self.cards: dict[str, dict] = {}          # card_name -> Scryfall card dict
        self.rulings: dict[str, list[dict]] = {}  # card_name -> list of ruling dicts
        self.rules: dict[str, str] = {}           # rule_num -> rule_text (dedup by number)

    def add_card(self, name: str, card_data: dict, rulings: list[dict]) -> None:
        self.cards[name] = card_data
        self.rulings[name] = rulings

    def add_rules(self, rules: dict[str, str]) -> None:
        """Merge rules into the set, deduplicating by rule number."""
        self.rules.update(rules)

    def build(self) -> str:
        cards_parts = []
        for name, card_data in self.cards.items():
            rulings = self.rulings.get(name, [])
            card_text = _format_card(card_data) + "\n" + _format_rulings(rulings)
            cards_parts.append(f"### {name}\n{card_text}")
        cards_block = "\n\n".join(cards_parts) or "none"

        rules_block = "\n".join(
            f"CR {num}: {text}" for num, text in self.rules.items()
        ) or "none"

        return (
            f"# MTG Rules Research Context\n\n"
            f"## Question\n{self.question}\n\n"
            f"## Cards\n{cards_block}\n\n"
            f"## Relevant Rules\n{rules_block}\n\n"
            f"## Notes\nnone\n"
        )


_agent: ToolCallingAgent | None = None
_collector: ResearchCollector | None = None


def _get_agent_and_collector() -> tuple[ToolCallingAgent, ResearchCollector]:
    global _agent, _collector
    if _agent is None:
        _collector = ResearchCollector()
        model = LiteLLMModel(
            model_id=config.RESEARCH_MODEL,
            api_base=config.OLLAMA_BASE,
            temperature=config.MODEL_TEMPERATURE,
            num_ctx=config.OLLAMA_NUM_CTX,
        )
        _agent = ToolCallingAgent(
            tools=[lookup_card, search_comprehensive_rules],
            model=model,
            instructions=_load_system_prompt(),
            max_steps=config.MAX_RESEARCH_STEPS,
        )
        _agent.tools["final_answer"].description = (
            "Signal that all research is complete and no more tool calls are needed. "
            "Call this only after all lookup_card and search_comprehensive_rules calls "
            "are done. Pass the string 'done' as the argument. Do not use this to "
            "answer or summarise the question."
        )
    return _agent, _collector


def run_research(prompt: str) -> str:
    """Run the research agent and return a programmatically-built context block."""
    agent, collector = _get_agent_and_collector()
    collector.reset(prompt)
    agent_tools.set_collector(collector)
    try:
        agent.run(prompt)
    except Exception:
        pass
    return collector.build()
