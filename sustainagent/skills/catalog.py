"""
Skill Catalog — Build a text description of all available skills for the planner LLM.
"""
from __future__ import annotations

from .loader import load_skills, SkillConfig

_HARDCODED_EXECUTORS: dict[str, str] = {
    "lca_pcr": "Calculate LCA, PCF, carbon footprint, CO2e for products",
    "kb_rag": "Answer sustainability knowledge questions via vector search",
    "file_retrieval": "Retrieve and locate documents and files",
    "customer_growth": "Analyze business metrics, revenue, sales, growth",
}


def build_catalog() -> str:
    skills = load_skills()
    lines: list[str] = []
    seen_names: set[str] = set()
    for name, cfg in sorted(skills.items()):
        lines.append(_format_skill(name, cfg))
        seen_names.add(name)
    for name, desc in sorted(_HARDCODED_EXECUTORS.items()):
        if name not in seen_names:
            lines.append(
                f"- SKILL: {name}\n"
                f"  DESCRIPTION: {desc}\n"
                f"  PARAMS: (accepts full AppState)\n"
            )
    return "\n".join(lines)


def get_valid_skill_names() -> set[str]:
    names = set(load_skills().keys())
    names.update(_HARDCODED_EXECUTORS.keys())
    return names


def _format_skill(name: str, cfg: SkillConfig) -> str:
    params = ", ".join(cfg.param_map.keys()) if cfg.param_map else "(accepts full AppState)"
    desc = cfg.description or "(no description)"
    mode = cfg.dispatch_mode()
    return (
        f"- SKILL: {name}\n"
        f"  DESCRIPTION: {desc}\n"
        f"  PARAMS: {params}\n"
        f"  MODE: {mode}\n"
    )
