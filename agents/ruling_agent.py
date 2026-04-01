"""
Ruling agent: stronger-model ToolCallingAgent with no tools.
Reasons over the context block assembled by the research agent and delivers
a cited, step-by-step ruling.
"""

from smolagents import ToolCallingAgent, LiteLLMModel
import config


def _load_system_prompt() -> str:
    with open("prompts/behaviour_header.txt") as f:
        header = f.read()
    try:
        with open("prompts/rules_primer.txt") as f:
            primer = f.read()
    except FileNotFoundError:
        print("Warning: prompts/rules_primer.txt not found. Run scripts/extract_primer.py first.")
        primer = ""

    if primer:
        return header + "\n\n--- MAGIC: THE GATHERING RULES REFERENCE ---\n\n" + primer
    return header


def build_ruling_agent() -> ToolCallingAgent:
    model = LiteLLMModel(
        model_id=config.RULING_MODEL,
        api_base=config.OLLAMA_BASE,
        temperature=config.MODEL_TEMPERATURE,
        num_ctx=config.OLLAMA_NUM_CTX,
    )
    return ToolCallingAgent(
        tools=[],
        model=model,
        instructions=_load_system_prompt(),
        max_steps=config.MAX_RULING_STEPS,
    )
