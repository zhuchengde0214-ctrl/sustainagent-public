"""
SkillWriterExecutor — Meta-skill that generates a new skill .md file.

Flow: introspect system -> LLM prompt -> validate -> write .md -> hot-reload
"""
from __future__ import annotations

import re
import textwrap
from pathlib import Path
from typing import Any

from sustainagent.state import AppState
from sustainagent.skills.loader import SKILLS_DIR, SkillConfig, _parse_skill_file, load_skills
from .base import BaseExecutor

_SYSTEM = textwrap.dedent("""\
    You are a skill-configuration generator for the SustainAgent system.
    The user wants a new capability.  Your job is to produce a valid skill .md
    file in the exact format described below.

    -- SKILL FILE FORMAT --
    A skill file starts with a YAML front-matter block (between --- lines),
    followed by optional free-text documentation.

    Required front-matter fields:
      name         (str)   unique snake_case route key
      mcp_tool     (str)   name of an existing MCP tool
      py_call      (str)   dotted import path to a Python callable

    Optional fields:
      description  (str)
      param_map    (dict)  mcp_param_name: appstate_dotted_path
      result_map   (dict)  appstate_field: mcp_result_key
      fallback_llm (bool)  true -> call Bedrock LLM when tool is unavailable
      system_prompt (str)  role / instruction for LLM fallback

    -- AVAILABLE MCP TOOLS --
    {mcp_tools}

    -- AVAILABLE AppState FIELDS --
    {appstate_fields}

    -- EXISTING SKILL NAMES (do NOT reuse) --
    {existing_skills}

    -- OUTPUT RULES --
    - Output ONLY the raw .md file content, starting with ---
    - No explanation, no markdown code fences, no extra text
    - The name field must be unique
    - param_map values must be valid AppState field paths
    - mcp_tool value must be from the available MCP tools list
""")

_USER = textwrap.dedent("""\
    User request:
    "{user_request}"

    Generate the skill .md file now.
""")


def _get_appstate_fields() -> list[str]:
    from sustainagent.state import AppState as _AS
    return list(_AS.__annotations__.keys())


def _get_mcp_tool_names() -> list[str]:
    try:
        import asyncio
        from fastmcp import Client
        import os
        url = os.environ.get("MCP_SERVER_URL", "http://localhost:8000/mcp")

        async def _fetch():
            async with Client(url) as c:
                tools = await c.list_tools()
                return [t.name for t in tools]

        return asyncio.run(_fetch())
    except Exception:
        return [
            "run_environmental_calculation", "answer_from_knowledge_base",
            "retrieve_document", "analyze_business_metrics",
        ]


def _validate_and_write(md_content: str) -> tuple[SkillConfig, Path]:
    md_content = re.sub(r"^```[^\n]*\n", "", md_content.strip())
    md_content = re.sub(r"\n```$", "", md_content.strip())
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = SKILLS_DIR / "_skill_writer_tmp.md"
    tmp_path.write_text(md_content, encoding="utf-8")
    cfg = _parse_skill_file(tmp_path)
    if cfg is None:
        tmp_path.unlink(missing_ok=True)
        raise ValueError("Generated skill file is missing required front-matter fields.")
    final_path = SKILLS_DIR / f"{cfg.name}.md"
    tmp_path.rename(final_path)
    return cfg, final_path


def _hot_reload():
    try:
        import sustainagent.skills.registry as registry_mod
        registry_mod.SKILL_CONFIGS = load_skills()
    except Exception:
        pass


class SkillWriterExecutor(BaseExecutor):

    def execute(self, state: AppState) -> dict[str, Any]:
        user_request = state.get("user_query", "").strip()
        if not user_request:
            return {"final_answer": "Please describe the new capability you want to add.",
                    "error": "empty user_query for skill_writer"}

        appstate_fields = _get_appstate_fields()
        mcp_tools = _get_mcp_tool_names()
        existing_skills = list(load_skills().keys())

        system = _SYSTEM.format(
            mcp_tools="\n".join(f"  - {t}" for t in mcp_tools),
            appstate_fields="\n".join(f"  - {f}" for f in appstate_fields),
            existing_skills="\n".join(f"  - {s}" for s in existing_skills) or "  (none yet)",
        )
        user = _USER.format(user_request=user_request)

        try:
            md_content = self._llm_chat(system, user, max_tokens=1024)
        except Exception as err:
            return {"final_answer": f"LLM call failed while generating skill: {err}", "error": str(err)}

        try:
            cfg, path = _validate_and_write(md_content)
        except ValueError as err:
            return {"final_answer": f"The generated skill file was invalid: {err}\n\nRaw LLM output:\n```\n{md_content}\n```",
                    "error": str(err)}

        _hot_reload()

        return {
            "final_answer": (
                f"New skill **`{cfg.name}`** created at `{path}`.\n\n"
                f"It will be active immediately for future queries.\n\n"
                f"**MCP tool:** `{cfg.mcp_tool or '-'}`  "
                f"**py_call:** `{cfg.py_call or '-'}`\n\n"
                f"**param_map:** {cfg.param_map}\n\n"
                f"**result_map:** {cfg.result_map}"
            ),
            "new_skill_name": cfg.name,
            "new_skill_path": str(path),
        }
