import os

# File paths
CR_FILE_PATH        = os.getenv("CR_FILE_PATH", "data/MagicCompRules.txt")

# Models — run sequentially, never concurrently (12GB VRAM constraint)
RESEARCH_MODEL      = os.getenv("RESEARCH_MODEL", "ollama/qwen2.5:7b")
RULING_MODEL        = os.getenv("RULING_MODEL",   "ollama/mistral-small3.1")
OLLAMA_BASE         = os.getenv("OLLAMA_BASE",    "http://localhost:11434")
MODEL_TEMPERATURE   = float(os.getenv("MODEL_TEMPERATURE", "0.15"))

# Scryfall
SCRYFALL_BASE       = os.getenv("SCRYFALL_BASE",  "https://api.scryfall.com")
SCRYFALL_DELAY      = float(os.getenv("SCRYFALL_DELAY", "0.1"))

# Research agent
MAX_RESEARCH_STEPS  = int(os.getenv("MAX_RESEARCH_STEPS", "16"))
MAX_CR_RESULTS      = int(os.getenv("MAX_CR_RESULTS", "10"))
MAX_CR_TOKENS       = int(os.getenv("MAX_CR_TOKENS", "3000"))

# Ruling agent
MAX_RULING_STEPS    = int(os.getenv("MAX_RULING_STEPS", "4"))

# Rules primer sections — (start, end[, depth]) inclusive.
# depth "full" (default): all subrules included (NNN.M, NNN.Ma, …)
# depth "top":            top-level rules only (NNN.M — no lettered subrules)
CR_PRIMER_SECTIONS = [
    ("116", "117"),          # Stack and priority
    ("119", "120"),          # Damage and life
    ("500", "511"),          # Turn structure + combat
    ("603", "603"),          # Triggered abilities
    ("605", "605"),          # Mana abilities
    ("613", "613"),          # Layer system
    ("614", "615"),          # Replacement and prevention effects
    ("702", "702", "top"),   # Keyword abilities — one line per keyword, no subrules
    ("704", "704"),          # State-based actions
    ("707", "707"),          # Copy effects
]
