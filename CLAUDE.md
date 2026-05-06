# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

SustainAgent is an autonomous sustainability AI agent built on LangGraph. A 6-node
plan → validate → execute → evaluate loop (with replan) dispatches to Markdown-declared
skills backed by AWS Bedrock (Claude Sonnet + Cohere Embed/Rerank) and an MCP tool server.
Adding a new skill usually means writing a single `.md` file — no Python changes needed.

## Commands

### Setup
```bash
pip install -e .                # install package + dependencies
cd frontend && npm install      # frontend deps
```

### Running the app (React + FastAPI, SSE streaming)
```bash
./start.sh                      # FastAPI on :8001 + Vite on :5173
./start.sh stop                 # kill both

# MCP server runs separately (required by kb_rag / file_retrieval / lca_pcr skills)
python -m sustainagent.mcp.server
```

### Running via Docker (FastAPI + MCP + frontend via supervisord)
```bash
docker build -t sustainagent .
docker run -p 8000:8000 -p 8001:8001 -p 5173:5173 \
  -v $(pwd)/data_storage:/app/data_storage \
  -e AWS_ACCESS_KEY_ID=... -e AWS_SECRET_ACCESS_KEY=... sustainagent
```

### Interactive demos
```bash
python -m sustainagent.demos.agent_demo         # REPL to drive the full graph
python -m sustainagent.demos.skill_writer_demo  # End-to-end skill_writer demo
```

### Data ingestion
```bash
# Knowledge base (admin-managed)
python data_storage/kb_data/create_db.py add          # ingest PDFs from upload_files/
python data_storage/kb_data/create_db.py add -u       # re-ingest (overwrite)
python data_storage/kb_data/create_db.py delete X.pdf
python data_storage/kb_data/create_db.py init         # wipe & recreate

# User-uploaded file retrieval (same interface)
python data_storage/file_retrieve/create_db.py add
```

### PDF pipeline (PDF → Markdown preprocessing)
```bash
cd Data_pipeline && python run_pipeline.py path/to/file.pdf
```

### Frontend
```bash
cd frontend
npm run dev                     # Vite dev server on :5173
npm run build                   # production build
npm run lint                    # ESLint
```

### Evals
```bash
python -m evals.runner --dry-run                      # list cases
python -m evals.runner                                # run full eval set
python -m evals.judge evals/results/<ts>/raw.json     # LLM-as-judge scoring
python -m evals.aggregate evals/results/<ts>/judged.json  # CSV + markdown report
```

## Architecture

### LangGraph Pipeline (6 nodes)

```
START → context_buildup → planner → validator ─┬─[pass]→ executor_loop → evaluator ─┬─[satisfied]→ memory_write → END
                              ↑                 └─[fail]→ planner (re-plan)           └─[needs_more]→ planner
```

All nodes share a single `AppState` TypedDict (`sustainagent/state.py`). Routing between nodes is driven by `Command(goto=...)` returned from each node — no explicit edges in the graph.

- **context_buildup** (`nodes/context.py`): Resolves referents (it/this/that), retrieves session memory via bi-encoder, searches user-uploaded documents from `file_documents` ChromaDB.
- **planner** (`nodes/planner.py`): Calls Bedrock Claude with the full skill catalog to produce a multi-step JSON execution plan. Falls back to `IntentClassifier` regex+LLM if Bedrock fails.
- **validator** (`nodes/validator.py`): Pure-Python constraint checks (whitelist, max steps, duplicates, params). Force-passes after max loops or repeated identical errors.
- **executor_loop** (`nodes/executor_loop.py`): Iterates plan steps, resolves each to a `SkillExecutor` via `SKILL_CONFIGS` registry.
- **evaluator** (`nodes/evaluator.py`): Fast-path (no LLM) when all steps succeed; LLM evaluation only on multi-step errors.
- **memory_write** (`nodes/memory_write.py`): Persists turn, facts, entities, and execution trace to ChromaDB.

### Skill System (Markdown-driven)

Skills live in `sustainagent/skills/definitions/*.md`. Each file's YAML front-matter declares `name`, dispatch mode (`mcp_tool` or `py_call`), `param_map`, `result_map`, `fallback_llm`, and `system_prompt`. The loader (`skills/loader.py`) parses these into `SkillConfig` dataclasses, cached globally in `skills/registry.py` as `SKILL_CONFIGS`.

Two dispatch modes in `executors/skill.py`:
- **mcp_tool**: HTTP call via `MCPClient` → `MCP Server` (separate process on :8000). Used by kb_rag, file_retrieval, lca_pcr, customer_growth.
- **py_call**: Direct `importlib.import_module` in-process. If the imported object is a `BaseExecutor` subclass, calls `.execute(state)` with full AppState. Used by plain_chat, skill_writer.

Both modes support `fallback_llm: true` — on failure, falls back to streaming Bedrock Claude using the skill's `system_prompt`.

### RAG Pipeline (`sustainagent/rag/`)

Three-stage retrieval funnel: BM25 sparse (top-100) → Cohere embedding cosine-sim (top-20) → Cohere Rerank cross-encoder (top-5). Each stage has fallback: embed fails → BM25 top-20 into rerank; rerank fails → return embed results; all fail → dense cosine-sim only.

Chunking (`rag/chunking.py`): splits parsed-PDF markdown by `## Page N`, then extracts JSON blocks, table sections, and text paragraphs (sub-chunked at 300 tokens).

### ChromaDB Stores (4 collections, 3 directories)

| Collection | Path | Written By |
|---|---|---|
| `kb_documents` | `data_storage/kb_data/chroma/` | Admin via `create_db.py` |
| `file_documents` | `data_storage/file_retrieve/chroma/` | Upload API or `create_db.py` |
| `agent_memory` | `data_storage/memory_data/chroma/` | App runtime (turns, facts, entities, traces) |
| `chat_history` | `data_storage/memory_data/chroma/` | App runtime (sessions, messages) |

These stores are **never mixed**. `context_buildup_node` reads `file_documents` only. MCP tools read `kb_documents` and `file_documents`. Memory nodes read/write `agent_memory`.

### Frontend

React + FastAPI (`frontend/` + `backend/`): FastAPI streams graph execution as SSE events; React consumes via the `useSSE` hook.

## Key Environment Variables

| Variable | Default | Used By |
|---|---|---|
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | (required) | All Bedrock calls |
| `BEDROCK_REGION` | `us-east-1` | Bedrock client region |
| `INTENT_MODEL_BACKEND` | `bedrock` | IntentClassifier: `bedrock` or `local` (Qwen) |
| `INTENT_BEDROCK_MODEL_ID` | `us.anthropic.claude-sonnet-4-6` | IntentClassifier model |
| `JUDGE_MODEL_ID` | `us.anthropic.claude-sonnet-4-6` | Eval LLM-as-judge model |
| `EMBED_MODEL_ID` | `cohere.embed-multilingual-v3` | Embedding model |
| `RERANK_MODEL_ID` | `cohere.rerank-v3-5:0` | Rerank model |
| `MCP_SERVER_URL` | `http://localhost:8000/mcp` | MCPClient target |
| `MCP_HOST` / `MCP_PORT` | `0.0.0.0` / `8000` | MCP Server bind |

## Conventions

- Package layout: `sustainagent/{nodes,executors,skills,rag,memory,mcp,classifier,demos,utils}/`. The top-level `README.md` describes this structure; `docs/architecture.html` has a visual graph.
- Planner and evaluator LLM calls target `us.anthropic.claude-sonnet-4-6` hardcoded in their respective files.
- `lca_pcr` and `customer_growth` MCP tools are **stub** implementations returning "Data source not connected yet".
- `skill_writer` is a meta-skill that generates new `.md` skill files at runtime and hot-reloads the registry.
- `transformers` + `torch` are only needed for the local Qwen fallback classifier; can be omitted for Bedrock-only deployments.
- `evals/` contains the end-to-end evaluation harness — case definitions (YAML), runner, LLM-as-judge, and aggregator. See `evals/README.md`.
