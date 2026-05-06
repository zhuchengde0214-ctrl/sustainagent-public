# SustainAgent

Autonomous sustainability agent built on LangGraph. Handles LCA/PCF calculations,
knowledge-base Q&A, document retrieval, and business metrics through a
plan → validate → execute → evaluate loop with replan, dispatching to Markdown-declared
skills backed by AWS Bedrock (Claude Sonnet + Cohere Embed/Rerank) and an MCP tool server.

---

## Project Structure

```
sustainagent/                          # Repository root
├── sustainagent/                      # Main Python package
│   ├── graph.py                       # LangGraph StateGraph builder
│   ├── state.py                       # Shared AppState (TypedDict)
│   │
│   ├── nodes/                         # 6 graph nodes
│   │   ├── context.py                 # Context build-up (memory + user docs)
│   │   ├── planner.py                 # LLM skill planner (Claude)
│   │   ├── validator.py               # Plan constraints (pure Python)
│   │   ├── executor_loop.py           # Dispatches skills per plan step
│   │   ├── evaluator.py               # Fast-path / LLM quality check
│   │   └── memory_write.py            # Persists turn / facts / entities / trace
│   │
│   ├── skills/                        # Declarative skill system
│   │   ├── definitions/               # One .md per skill (YAML front-matter + docs)
│   │   │   ├── kb_rag.md
│   │   │   ├── file_retrieval.md
│   │   │   ├── lca_pcf.md
│   │   │   ├── customer_growth.md
│   │   │   ├── plain_chat.md
│   │   │   └── skill_writer.md
│   │   ├── loader.py                  # Parses .md → SkillConfig
│   │   ├── catalog.py                 # Builds the planner's skill catalog
│   │   └── registry.py                # Module-level SKILL_CONFIGS cache
│   │
│   ├── executors/                     # Skill execution layer
│   │   ├── base.py                    # BaseExecutor (Bedrock helpers)
│   │   ├── skill.py                   # Generic config-driven SkillExecutor
│   │   ├── plain_chat.py              # Conversational fallback
│   │   └── skill_writer.py            # Meta-skill that writes new skill .md files
│   │
│   ├── rag/                           # Three-stage retrieval
│   │   ├── store.py                   # DocumentStore — ChromaDB wrapper
│   │   ├── chunking.py                # Semantic chunking (JSON / table / text)
│   │   └── ranker.py                  # BM25 → Embed → Cohere Rerank funnel
│   │
│   ├── memory/                        # Session memory
│   │   ├── session.py                 # Turn / fact / entity / trace docs
│   │   ├── chat_history.py            # UI-facing message history
│   │   └── bi_encoder.py              # Semantic retrieval over turns
│   │
│   ├── mcp/                           # Model Context Protocol
│   │   ├── server.py                  # FastMCP server exposing 4 tools
│   │   └── client.py                  # Sync wrapper over async fastmcp client
│   │
│   ├── classifier/                    # Fallback intent classifier (for planner)
│   │   └── intent.py                  # Bedrock Claude or local Qwen backend
│   │
│   ├── demos/                         # Interactive demos
│   │   ├── agent_demo.py              # REPL over the full graph
│   │   └── skill_writer_demo.py       # End-to-end skill_writer flow
│   │
│   └── utils/
│       └── bedrock.py                 # Shared Cohere embed + cosine helpers
│
├── backend/                           # FastAPI app (SSE streaming)
│   ├── main.py                        # /api/chat SSE endpoint + REST CRUD
│   ├── schemas.py                     # Pydantic request/response models
│   └── dependencies.py                # Shared stores + paths
│
├── frontend/                          # React + Vite (user-facing UI)
│   └── src/
│       ├── App.tsx                    # Root component
│       ├── hooks/
│       │   ├── useSSE.ts              # Consumes the SSE event stream
│       │   └── useAPI.ts              # REST API helpers (sessions, documents)
│       └── components/
│           ├── ChatPanel.tsx          # Message list + input box
│           ├── SessionSidebar.tsx     # Session list + new chat button
│           ├── TraceViewer.tsx        # Agent execution trace display
│           └── DocumentUploader.tsx   # PDF upload UI
│
├── evals/                             # End-to-end evaluation harness
│   ├── cases/                         # YAML eval cases (7 categories × ~7)
│   ├── runner.py                      # Runs cases through graph.invoke()
│   ├── judge.py                       # LLM-as-judge (accuracy/completeness/format)
│   ├── aggregate.py                   # CSV + Markdown report
│   ├── schema.md
│   └── README.md
│
├── Data_pipeline/                     # PDF → Markdown preprocessing
│   ├── run_pipeline.py                # Entry point — convert one PDF
│   ├── modules/                       # Text / table / flowchart extractors
│   ├── data_input/                    # Source PDFs
│   └── data_output/                   # Parsed Markdown + images
│
├── data_storage/                      # Runtime data (three isolated stores)
│   ├── kb_data/                       # Knowledge base (admin-managed)
│   │   ├── create_db.py
│   │   ├── upload_files/              # Drop PDFs here, run create_db.py add
│   │   └── chroma/                    # collection: kb_documents
│   ├── file_retrieve/                 # User-uploaded files
│   │   ├── create_db.py
│   │   ├── upload_files/
│   │   └── chroma/                    # collection: file_documents
│   └── memory_data/
│       └── chroma/                    # collections: agent_memory, chat_history
│
├── docker/supervisord.conf
├── Dockerfile
├── start.sh                           # Local dev: starts FastAPI + Vite
├── pyproject.toml
├── requirements.txt
├── CLAUDE.md                          # Guidance for Claude Code / repo agents
└── docs/architecture.html             # Interactive architecture graph
```

---

## Agent Graph

```
START
  │
  ▼
context_buildup_node     Resolves referents, retrieves session memory,
  │                      searches user-uploaded documents
  ▼
planner_node             Selects and sequences skills based on query
  │
  ▼
validator_node ──[fail]──► planner_node (re-plan)
  │ [pass]
  ▼
executor_loop_node       Runs each planned skill (MCP tool or Python)
  │
  ▼
evaluator_node ──[needs_more]──► planner_node
  │ [satisfied]
  ▼
memory_write_node        Persists turn to session memory
  │
  ▼
END
```

An interactive version of this graph is in `docs/architecture.html`.

---

## Data Stores

| Store | Location | Collection | Written By |
|---|---|---|---|
| Knowledge base | `data_storage/kb_data/chroma/` | `kb_documents` | Admin via `create_db.py` |
| File retrieval | `data_storage/file_retrieve/chroma/` | `file_documents` | Upload API or `create_db.py` |
| Session memory | `data_storage/memory_data/chroma/` | `agent_memory` | App at runtime |
| Chat history | `data_storage/memory_data/chroma/` | `chat_history` | App at runtime |

All stores use **ChromaDB** and are fully independent — never mixed.

---

## Admin: Ingesting Documents

Both `kb_data/` and `file_retrieve/` follow the same pipeline:

```
upload_files/*.pdf  →  Data_pipeline (PDF → Markdown)  →  chunk_markdown()  →  Cohere embed  →  ChromaDB upsert
```

```bash
# Knowledge base (S3-backed if CHROMA_S3_BUCKET is set)
python data_storage/kb_data/create_db.py add          # ingest all PDFs in upload_files/
python data_storage/kb_data/create_db.py add -u       # re-ingest (overwrite)
python data_storage/kb_data/create_db.py delete report.pdf
python data_storage/kb_data/create_db.py init         # wipe and recreate

# File retrieval library (local only) — same interface
python data_storage/file_retrieve/create_db.py add
python data_storage/file_retrieve/create_db.py add -u
python data_storage/file_retrieve/create_db.py delete report.pdf
python data_storage/file_retrieve/create_db.py init
```

---

## Running the App

```bash
# Install dependencies
pip install -e .
cd frontend && npm install && cd ..

# Start the MCP server (one terminal)
python -m sustainagent.mcp.server

# Start the FastAPI backend + React frontend (another terminal)
./start.sh                      # FastAPI on :8001, Vite on :5173
./start.sh stop                 # kill both

# Or try the REPL demos
python -m sustainagent.demos.agent_demo
python -m sustainagent.demos.skill_writer_demo
```

Docker:

```bash
docker build -t sustainagent .
docker run -p 8000:8000 -p 8001:8001 -p 5173:5173 \
  -v $(pwd)/data_storage:/app/data_storage \
  -e AWS_ACCESS_KEY_ID=... \
  -e AWS_SECRET_ACCESS_KEY=... \
  -e AWS_DEFAULT_REGION=us-east-1 \
  sustainagent
```

---

## Running Evaluations

```bash
# Dry run — see what would be executed
python -m evals.runner --dry-run

# Run the full suite
python -m evals.runner

# Score with LLM-as-judge and aggregate
python -m evals.judge evals/results/<timestamp>/raw.json
python -m evals.aggregate evals/results/<timestamp>/judged.json
```

Details: `evals/README.md`.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `AWS_ACCESS_KEY_ID` | Yes | AWS credentials for Bedrock |
| `AWS_SECRET_ACCESS_KEY` | Yes | AWS credentials for Bedrock |
| `AWS_DEFAULT_REGION` | Yes | AWS region (e.g. `us-east-1`) |
| `BEDROCK_REGION` | No | Override region for Bedrock calls |
| `EMBED_MODEL_ID` | No | Cohere model ID (default: `cohere.embed-multilingual-v3`) |
| `RERANK_MODEL_ID` | No | Cohere rerank model (default: `cohere.rerank-v3-5:0`) |
| `INTENT_MODEL_BACKEND` | No | `bedrock` (default) or `local` (Qwen fallback) |
| `INTENT_BEDROCK_MODEL_ID` | No | Default: `us.anthropic.claude-sonnet-4-6` |
| `JUDGE_MODEL_ID` | No | Eval LLM-as-judge model (default: same as intent) |
| `MCP_SERVER_URL` | No | Default: `http://localhost:8000/mcp` |
| `MCP_HOST` / `MCP_PORT` | No | MCP server bind (default: `0.0.0.0:8000`) |
| `CHROMA_S3_BUCKET` | KB admin | S3 bucket for `kb_documents` sync |
| `CHROMA_S3_PREFIX` | No | Key prefix inside bucket (default: `chroma`) |
