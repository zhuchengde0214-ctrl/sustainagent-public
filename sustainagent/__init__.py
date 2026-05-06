"""
SustainAgent — Autonomous sustainability intelligence platform.

Sub-packages:
    classifier  — Intent classification (Bedrock Claude / Qwen fallback)
    executors   — Skill executors (base, MCP-backed, plain chat, skill writer)
    memory      — Session memory, chat history, bi-encoder retrieval
    mcp         — FastMCP server and client
    nodes       — LangGraph pipeline nodes (context, planner, validator, executor, evaluator, memory write)
    rag         — Three-stage KB retrieval (BM25 -> Embed -> Rerank)
    skills      — Skill definitions (Markdown) and loader/catalog/registry
    utils       — Shared utilities (Bedrock embedding, cosine similarity)
"""
from .state import AppState
from .graph import build_graph

__all__ = ["AppState", "build_graph"]
