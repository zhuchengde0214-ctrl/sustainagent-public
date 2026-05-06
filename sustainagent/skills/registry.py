"""
Skill Registry — loaded from Markdown files at import time.

Adding a new skill requires only a new .md file in definitions/ — no Python changes.
"""
from .loader import load_skills

SKILL_CONFIGS = load_skills()
