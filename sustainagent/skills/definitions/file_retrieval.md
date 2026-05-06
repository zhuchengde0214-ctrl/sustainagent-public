---
name: file_retrieval
mcp_tool: retrieve_document
description: >
  Find and retrieve documents: PDFs, safety data sheets (SDS), technical
  data sheets (TDS), product specifications, and sustainability reports.

param_map:
  query:    user_query
  filters:  filters
  entities: entities

result_map:
  final_answer:     answer
  retrieved_files:  files

fallback_llm: true
system_prompt: |
  You are a document retrieval assistant.
  Help users locate files, safety data sheets, technical specifications,
  and sustainability reports in the document library.
---

# Document / File Retrieval Skill

Handles requests to find PDFs, safety data sheets (SDS/SDB), technical
data sheets (TDS), product specs, and regulatory documents.

## MCP tool
`retrieve_document` — searches the document store and returns matching file
references with names, paths, and relevance scores.

## Param mapping

| MCP param  | AppState path |
|------------|---------------|
| `query`    | `user_query`  |
| `filters`  | `filters`     |
| `entities` | `entities`    |

## Result mapping

| AppState field     | MCP result key |
|--------------------|----------------|
| `final_answer`     | `answer`       |
| `retrieved_files`  | `files`        |

## Fallback
Falls back to a direct Bedrock LLM call when the MCP server is unavailable.
