"""
MTG Judge Agent — CLI entry point.

One-shot flags (run and exit):
  --search QUERY        Search the Comprehensive Rules
  --card NAME           Look up a card on Scryfall
  --rulings NAME        Fetch official WotC rulings for a card
  --build-primer        Regenerate prompts/rules_primer.txt from the CR file
  --check-ollama        Check Ollama connection and model availability
  --research PROMPT     Run only the research agent and print its context block

REPL slash commands (stay in session):
  /search <query>       Search the Comprehensive Rules
  /card <name>          Look up a card on Scryfall
  /rulings <name>       Fetch official WotC rulings for a card
  /build-primer         Regenerate prompts/rules_primer.txt from the CR file
  /check-ollama         Check Ollama connection and model availability
  /research <prompt>    Run only the research agent and print its context block
  /status               Show current config and file health
  /help                 List all slash commands
"""

import argparse
import os
import sys
import config


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="MTG Judge Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--research-model", metavar="MODEL",
                        help="Override RESEARCH_MODEL (default: %(default)s)",
                        default=config.RESEARCH_MODEL)
    parser.add_argument("--ruling-model", metavar="MODEL",
                        help="Override RULING_MODEL (default: %(default)s)",
                        default=config.RULING_MODEL)
    parser.add_argument("--verbose", action="store_true",
                        help="Print research context block and tool call traces")

    one_shot = parser.add_mutually_exclusive_group()
    one_shot.add_argument("--search", metavar="QUERY",
                          help="Search the Comprehensive Rules and exit")
    one_shot.add_argument("--card", metavar="NAME",
                          help="Look up a card on Scryfall and exit")
    one_shot.add_argument("--rulings", metavar="NAME",
                          help="Fetch official WotC rulings for a card and exit")
    one_shot.add_argument("--build-primer", action="store_true",
                          help="Regenerate prompts/rules_primer.txt and exit")
    one_shot.add_argument("--check-ollama", action="store_true",
                          help="Check Ollama connection and model availability, then exit")
    one_shot.add_argument("--research", metavar="PROMPT",
                          help="Run the research agent on PROMPT, print context block, and exit")

    return parser.parse_args()


# ---------------------------------------------------------------------------
# Prerequisite checks
# ---------------------------------------------------------------------------

def check_prerequisites() -> None:
    if not os.path.exists(config.CR_FILE_PATH):
        print(f"Error: CR file not found at {config.CR_FILE_PATH}", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Individual command implementations (shared by flags and REPL)
# ---------------------------------------------------------------------------

def cmd_search(query: str) -> None:
    from tools.tools import search_comprehensive_rules
    print(search_comprehensive_rules(query))


def cmd_card(name: str) -> None:
    from tools.tools import lookup_card
    print(lookup_card(name))


def cmd_rulings(name: str) -> None:
    from tools.cards import fetch_card, _format_rulings
    _, rulings, error = fetch_card(name)
    print(error if error else _format_rulings(rulings))


def cmd_build_primer() -> None:
    import scripts.extract_primer as ep
    ep.main(out_file="prompts/rules_primer.txt")


def cmd_check_ollama() -> None:
    import requests as req
    base = config.OLLAMA_BASE
    try:
        resp = req.get(f"{base}/api/tags", timeout=5)
        resp.raise_for_status()
    except req.exceptions.ConnectionError:
        print(f"FAIL  Cannot connect to Ollama at {base}")
        return
    except req.exceptions.RequestException as e:
        print(f"FAIL  Ollama request error: {e}")
        return

    available = {m["name"] for m in resp.json().get("models", [])}

    def _check_model(label: str, model_id: str) -> None:
        # Strip "ollama/" provider prefix before comparing
        name = model_id.removeprefix("ollama/")
        # Ollama API returns names with tags (e.g. "mistral-small3.1:latest");
        # treat a tag-less config name as matching any tag.
        if ":" in name:
            found = name in available
        else:
            found = name in available or f"{name}:latest" in available
        status = "OK  " if found else "MISSING"
        print(f"  {status}  {label}: {name}")

    print(f"OK    Ollama reachable at {base}")
    print(f"      Models pulled ({len(available)} total):")
    _check_model("research", config.RESEARCH_MODEL)
    _check_model("ruling  ", config.RULING_MODEL)


def cmd_research(prompt: str) -> None:
    from agents.research_agent import run_research
    print("Running research agent… (Ctrl-C to stop and print what was gathered)", flush=True)
    try:
        context_block = run_research(prompt)
    except KeyboardInterrupt:
        # run_research catches exceptions internally; KeyboardInterrupt propagates
        from agents.research_agent import _collector
        print("\n[interrupted]", flush=True)
        context_block = _collector.build() if _collector else ""

    print("\n--- RESEARCH CONTEXT BLOCK ---")
    print(context_block)
    print("--- END ---")


def cmd_status() -> None:
    import importlib
    importlib.reload(config)   # pick up any runtime overrides

    cr_exists   = os.path.exists(config.CR_FILE_PATH)
    primer_path = "prompts/rules_primer.txt"
    primer_exists = os.path.exists(primer_path)

    primer_stale = False
    if cr_exists and primer_exists:
        primer_stale = (
            os.path.getmtime(primer_path) < os.path.getmtime(config.CR_FILE_PATH)
        )

    def mark(ok: bool) -> str:
        return "OK" if ok else "MISSING"

    print(f"CR file    : {config.CR_FILE_PATH}  [{mark(cr_exists)}]")
    print(f"Primer     : {primer_path}  [{mark(primer_exists)}]"
          + ("  [STALE — run /build-primer]" if primer_stale else ""))
    print(f"Research   : {config.RESEARCH_MODEL}")
    print(f"Ruling     : {config.RULING_MODEL}")
    print(f"Ollama     : {config.OLLAMA_BASE}")
    print(f"Ollama ctx : {config.OLLAMA_NUM_CTX} tokens")
    print(f"Max steps  : research={config.MAX_RESEARCH_STEPS}  ruling={config.MAX_RULING_STEPS}")


_HELP_TEXT = """\
Slash commands
  /search <query>     Search the Comprehensive Rules
  /card <name>        Look up a card on Scryfall
  /rulings <name>     Fetch official WotC rulings for a card
  /build-primer       Regenerate prompts/rules_primer.txt from the CR file
  /check-ollama       Check Ollama connection and model availability
  /research <prompt>  Run only the research agent and print its context block
  /status             Show current config and file health
  /help               Show this message
  quit / exit / q     End the session\
"""

def cmd_help() -> None:
    print(_HELP_TEXT)


# ---------------------------------------------------------------------------
# REPL dispatch table
# ---------------------------------------------------------------------------

# Maps slash-command prefix → (needs_arg, handler)
_COMMANDS: list[tuple[str, bool, callable]] = [
    ("/search ",      True,  cmd_search),
    ("/card ",        True,  cmd_card),
    ("/rulings ",     True,  cmd_rulings),
    ("/build-primer", False, lambda: cmd_build_primer()),
    ("/check-ollama", False, cmd_check_ollama),
    ("/research ",    True,  cmd_research),
    ("/status",       False, cmd_status),
    ("/help",         False, cmd_help),
]


def _dispatch(line: str) -> bool:
    """
    Try to match line against the slash-command table.
    Returns True if a command was matched and handled, False otherwise.
    """
    lower = line.lower()
    for prefix, needs_arg, handler in _COMMANDS:
        if needs_arg:
            if lower.startswith(prefix):
                handler(line[len(prefix):].strip())
                return True
        else:
            if lower.rstrip() == prefix.rstrip():
                handler()
                return True
    return False


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()

    config.RESEARCH_MODEL = args.research_model
    config.RULING_MODEL   = args.ruling_model

    check_prerequisites()

    # One-shot modes — run and exit without starting the agents
    if args.search:
        cmd_search(args.search)
        return
    if args.card:
        cmd_card(args.card)
        return
    if args.rulings:
        cmd_rulings(args.rulings)
        return
    if args.build_primer:
        cmd_build_primer()
        return
    if args.check_ollama:
        cmd_check_ollama()
        return
    if args.research:
        cmd_research(args.research)
        return

    # Interactive REPL
    from pipeline import run_pipeline

    print("MTG Judge Agent — ask a rules question, or type /help for commands.\n")

    history: list[dict] = []

    while True:
        try:
            line = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            continue
        if line.lower() in {"quit", "exit", "q"}:
            break
        if _dispatch(line):
            print()
            continue

        ruling = run_pipeline(line, history, verbose=args.verbose)
        print(f"\nJudge: {ruling}\n")

        history.append({"role": "user",      "content": line})
        history.append({"role": "assistant",  "content": ruling})


if __name__ == "__main__":
    main()
