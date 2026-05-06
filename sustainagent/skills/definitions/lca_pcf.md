---
name: lca_pcr
mcp_tool: run_environmental_calculation
description: >
  Calculate LCA, PCF, carbon footprint, or CO2e emissions for a product.
  Supports cradle-to-gate and cradle-to-grave system boundaries across
  multiple geographic regions.

param_map:
  product:  entities.product
  boundary: entities.boundary
  region:   entities.region
  query:    user_query

result_map:
  final_answer: answer
  calc_result:  __self__

fallback_llm: true
system_prompt: |
  You are a sustainability expert specialised in Life Cycle Assessment (LCA),
  Product Carbon Footprint (PCF) and CO2e calculations.
  Use the conversation context when available to resolve ambiguous product
  names or system boundaries.
---

# LCA / PCF Calculation Skill

Handles carbon footprint, life cycle assessment, PCF, and CO2e emission
calculation requests.

## MCP tool
`run_environmental_calculation` — dispatches to the LCA calculation engine
and returns numeric results with unit and boundary metadata.

## Param mapping

| MCP param  | AppState path       |
|------------|---------------------|
| `product`  | `entities.product`  |
| `boundary` | `entities.boundary` |
| `region`   | `entities.region`   |
| `query`    | `user_query`        |

> **Note:** `entities.boundary` defaults to `"cradle-to-gate"` and
> `entities.region` defaults to `"global"` when not extracted by the router.

## Result mapping

| AppState field | MCP result key  |
|----------------|-----------------|
| `final_answer` | `answer`        |
| `calc_result`  | `__self__`      |

`__self__` means the entire MCP result dict is stored verbatim in
`calc_result` — the `SkillExecutor` handles this automatically via the
`final_answer` fallback path.

## Fallback
Falls back to a direct Bedrock LLM call when the MCP server is unavailable.
