---
name: customer_growth
mcp_tool: analyze_business_metrics
description: >
  Analyse revenue, sales volumes, customer growth, pipeline metrics, and
  year-over-year business trends.

param_map:
  query:    user_query
  entities: entities
  context:  memory_context.recent_context

result_map:
  final_answer:   answer
  growth_result:  __self__

fallback_llm: true
system_prompt: |
  You are a business analyst.
  Analyse revenue, sales, customer growth, pipeline metrics, and business
  trends.  Be concise, data-driven, and highlight key takeaways.
---

# Business Metrics / Customer Growth Skill

Handles revenue analysis, sales volume queries, customer growth metrics,
YoY trends, and pipeline reporting.

## MCP tool
`analyze_business_metrics` — connects to the analytics backend and returns
computed metrics with trend indicators.

## Param mapping

| MCP param  | AppState path                   |
|------------|---------------------------------|
| `query`    | `user_query`                    |
| `entities` | `entities`                      |
| `context`  | `memory_context.recent_context` |

## Result mapping

| AppState field  | MCP result key |
|-----------------|----------------|
| `final_answer`  | `answer`       |
| `growth_result` | `__self__`     |

## Fallback
Falls back to a direct Bedrock LLM call when the MCP server is unavailable.
