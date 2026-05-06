---
name: kb_rag
mcp_tool: answer_from_knowledge_base
description: >
  Answer sustainability knowledge questions via vector search over the
  knowledge base.  Covers LCA methodology, material properties, chemical
  regulations, circularity guidelines, and product sustainability data sheets.

param_map:
  query:    user_query
  context:  memory_context.recent_context
  entities: entities

result_map:
  final_answer:   answer
  retrieved_docs: docs

fallback_llm: true
system_prompt: |
  You are a knowledgeable assistant specialised in sustainability, materials
  science, chemical products (polycarbonates, blends, flame-retardant grades),
  and circular economy.
  Answer accurately and cite the conversation context when it is available.
---

# Knowledge Base Q&A Skill

Handles concept explanations, definitions, material property questions,
regulatory queries, and sustainability guideline look-ups.

## MCP tool
`answer_from_knowledge_base` — executes a semantic search against the vector
database and returns ranked passages plus source metadata.

## Param mapping

| MCP param  | AppState path                    |
|------------|----------------------------------|
| `query`    | `user_query`                     |
| `context`  | `memory_context.recent_context`  |
| `entities` | `entities`                       |

## Result mapping

| AppState field    | MCP result key |
|-------------------|----------------|
| `final_answer`    | `answer`       |
| `retrieved_docs`  | `docs`         |

## Fallback
Falls back to a direct Bedrock LLM call when the MCP server is unavailable.
