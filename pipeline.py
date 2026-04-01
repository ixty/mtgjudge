"""
Orchestrates the research → ruling two-step pipeline for each user turn.
"""

import config
from agents.research_agent import run_research
from agents.ruling_agent import build_ruling_agent

_ruling_agent = None


def _get_ruling_agent():
    global _ruling_agent
    if _ruling_agent is None:
        _ruling_agent = build_ruling_agent()
    return _ruling_agent


def _build_research_prompt(question: str, history: list[dict]) -> str:
    # TODO: incorporate conversation history into research prompt
    return question


def _build_ruling_prompt(question: str, context_block: str, history: list[dict]) -> str:
    # TODO: incorporate conversation history
    return (
        "The following context has been gathered by a research agent. Use it — and only it —\n"
        "plus the rules in your system prompt to answer the question. Do not call any tools.\n"
        "Cite every CR rule number you rely on.\n\n"
        "---\n"
        f"{context_block}\n"
        "---\n\n"
        f"Question: {question}"
    )


def run_pipeline(question: str, history: list[dict], verbose: bool = False) -> str:
    """
    Run the full research → ruling pipeline for one user turn.

    Args:
        question:  The user's natural-language question.
        history:   Conversation history as list of {"role": ..., "content": ...} dicts.
        verbose:   If True, print the research context block and tool traces.

    Returns:
        The ruling agent's final answer as a string.
    """
    ruling_agent = _get_ruling_agent()

    # Step 1: Research
    research_prompt = _build_research_prompt(question, history)
    context_block = run_research(research_prompt)

    if verbose:
        print("\n--- RESEARCH CONTEXT ---")
        print(context_block)
        print("--- END CONTEXT ---\n")

    # Step 2: Ruling
    ruling_prompt = _build_ruling_prompt(question, context_block, history)
    try:
        ruling = ruling_agent.run(ruling_prompt)
    except Exception as e:
        ruling = (
            "Could not produce a ruling in the allowed steps. "
            "Try rephrasing or breaking the question into parts."
        )

    return ruling
