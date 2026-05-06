"""
Skill Loader — Read *.md skill files from skills/definitions/

Each file uses a YAML front-matter block to declare how the skill maps
AppState fields onto an MCP tool call or Python callable.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SKILLS_DIR = Path(__file__).parent / "definitions"

_FRONTMATTER_RE = re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---", re.DOTALL)


@dataclass
class SkillConfig:
    """Immutable configuration loaded from a single skill .md file."""
    name: str
    mcp_tool: str = ""
    py_call: str = ""
    description: str = ""
    param_map: dict[str, str] = field(default_factory=dict)
    result_map: dict[str, str] = field(default_factory=dict)
    fallback_llm: bool = False
    system_prompt: str = ""
    source_file: str = ""

    def dispatch_mode(self) -> str:
        if self.py_call:
            return "py_call"
        if self.mcp_tool:
            return "mcp_tool"
        return "unknown"


def _extract_frontmatter(text: str) -> dict[str, Any]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}
    try:
        return yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}


def _parse_skill_file(md_path: Path) -> SkillConfig | None:
    try:
        raw = md_path.read_text(encoding="utf-8")
    except OSError:
        return None
    meta = _extract_frontmatter(raw)
    if not meta.get("name") or not (meta.get("mcp_tool") or meta.get("py_call")):
        return None
    return SkillConfig(
        name=str(meta["name"]),
        mcp_tool=str(meta.get("mcp_tool", "")),
        py_call=str(meta.get("py_call", "")),
        description=str(meta.get("description", "")),
        param_map=dict(meta.get("param_map", {})),
        result_map=dict(meta.get("result_map", {})),
        fallback_llm=bool(meta.get("fallback_llm", False)),
        system_prompt=str(meta.get("system_prompt", "")),
        source_file=str(md_path),
    )


def load_skills(skills_dir: Path = SKILLS_DIR) -> dict[str, SkillConfig]:
    skills: dict[str, SkillConfig] = {}
    if not skills_dir.exists():
        return skills
    for md_file in sorted(skills_dir.glob("*.md")):
        cfg = _parse_skill_file(md_file)
        if cfg is not None:
            skills[cfg.name] = cfg
    return skills


def list_skill_names(skills_dir: Path = SKILLS_DIR) -> list[str]:
    return list(load_skills(skills_dir).keys())
