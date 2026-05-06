---
name: skill_writer
py_call: sustainagent.executors.skill_writer.SkillWriterExecutor
description: >
  Meta-skill: when the user requests a capability that doesn't match any
  existing skill, generate a new skill .md file using an LLM and hot-reload
  it into the dispatcher immediately.
fallback_llm: false
---

# Skill Writer (Meta-Skill)

This skill is triggered when `router_node` returns `route = "skill_writer"`,
which happens when the user describes a **new capability** that doesn't map
to any of the existing skills.

## What it does

1. Reads the user's request from `state["user_query"]`
2. Introspects the live system:
   - All `AppState` field names
   - All currently loaded skill names
   - All MCP tools advertised by the server
3. Calls the Bedrock LLM with a structured prompt
4. Validates the generated YAML front-matter
5. Writes `main_node/skills/<name>.md`
6. Hot-reloads `executor_dispatch._SKILL_CONFIGS` — **new skill is live immediately**

## Dispatch mode

Uses `py_call` (direct Python import) — no MCP HTTP involved.

## Example triggers

| User query | Generated skill name |
|---|---|
| "I need a tool that looks up supplier ESG ratings" | `supplier_esg` |
| "Can you add a feature to summarise PDF reports?" | `pdf_summariser` |
| "I want to query real-time CO2 prices" | `co2_price_lookup` |

## Output (AppState fields written)

| Field | Content |
|---|---|
| `final_answer` | Confirmation message with skill name and mapped fields |
| `new_skill_name` | The `name` field from the generated skill |
| `new_skill_path` | Absolute path to the written `.md` file |
