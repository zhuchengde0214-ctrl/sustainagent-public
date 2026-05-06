"""
SustainAgent MCP Server — Exposes four tools via FastMCP.

Tools:
  - run_environmental_calculation
  - answer_from_knowledge_base
  - retrieve_document
  - analyze_business_metrics

Run standalone:
    python -m sustainagent.mcp.server
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sustainagent.rag import DocumentStore, _DEFAULT_KB_CHROMA_PATH, _DEFAULT_FILES_CHROMA_PATH

logger = logging.getLogger(__name__)

_kb_store:   DocumentStore | None = None
_file_store: DocumentStore | None = None


def _get_kb_store() -> DocumentStore:
    global _kb_store
    if _kb_store is None:
        _kb_store = DocumentStore(chroma_path=_DEFAULT_KB_CHROMA_PATH, collection_name="kb_documents")
    return _kb_store


def _get_file_store() -> DocumentStore:
    global _file_store
    if _file_store is None:
        _file_store = DocumentStore(chroma_path=_DEFAULT_FILES_CHROMA_PATH, collection_name="file_documents")
    return _file_store


def _bedrock_client():
    import boto3
    return boto3.client("bedrock-runtime", region_name=os.getenv("BEDROCK_REGION", "us-east-1"))


def _llm_generate(system: str, user: str, max_tokens: int = 2048) -> str:
    model_id = os.getenv("INTENT_BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")
    body = {
        "anthropic_version": "bedrock-2023-05-31", "max_tokens": max_tokens,
        "system": system, "messages": [{"role": "user", "content": user}],
    }
    response = _bedrock_client().invoke_model(
        modelId=model_id, body=json.dumps(body), contentType="application/json",
    )
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


mcp = FastMCP("SustainAgent")


def _stamp(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    return {
        "mcp_tool": tool_name, "received_params": params,
        "timestamp": datetime.now(timezone.utc).isoformat(), "status": "ok",
    }

# lca_pcr skill
@mcp.tool()
def run_environmental_calculation(
    product: str, boundary: str = "cradle-to-gate",
    region: str = "global", query: str = "",
) -> dict[str, Any]:
    """Calculate LCA, PCF, carbon footprint, or CO2e emissions for a product."""
    params = {"product": product, "boundary": boundary, "region": region, "query": query}
    return {
        **_stamp("run_environmental_calculation", params),
        "answer": (
            f"[MCP] Environmental calculation for '{product}' "
            f"(boundary={boundary}, region={region}). "
            "Data source not connected yet."
        ),
        "product": product, "boundary": boundary, "region": region,
        "unit": "kg CO2e / kg", "value": None,
    }

# kb_rag skill
@mcp.tool()
def answer_from_knowledge_base(
    query: str, context: str = "", entities: dict = {},
) -> dict[str, Any]:
    """Answer a question using the sustainability knowledge base (RAG)."""
    params = {"query": query, "context": context[:200] if context else "", "entities": entities}
    meta = _stamp("answer_from_knowledge_base", params)
    store = _get_kb_store()
    hits = store.search(query, top_k=5, threshold=0.3)
    if not hits:
        return {**meta, "answer": "No relevant documents found in the knowledge base.",
                "docs": [], "sources": []}
    passages, sources = [], []
    for i, hit in enumerate(hits, 1):
        snippet = hit.get("content", "")[:1500]
        fname, page, score = hit.get("filename", "unknown"), hit.get("page", "?"), hit.get("score", 0)
        passages.append(f"[{i}] (file: {fname}, page: {page}, score: {score})\n{snippet}")
        sources.append({"filename": fname, "page": page, "score": score})
    retrieved_text = "\n\n---\n\n".join(passages)
    system_prompt = (
        "You are a knowledgeable sustainability expert. "
        "Answer based ONLY on the retrieved passages below. "
        "Cite sources by [number].\n\n"
        f"### Retrieved Passages\n\n{retrieved_text}"
    )
    user_prompt = f"Conversation context:\n{context[:500]}\n\nQuestion: {query}" if context else query
    try:
        answer = _llm_generate(system_prompt, user_prompt)
    except Exception as e:
        logger.error("LLM generation failed in RAG: %s", e)
        answer = f"(LLM generation failed: {e})\n\n{retrieved_text}"
    return {**meta, "answer": answer, "docs": hits, "sources": sources}


# file_retrieval skill
@mcp.tool()
def retrieve_document(
    query: str, filters: dict = {}, entities: dict = {},
) -> dict[str, Any]:
    """Search for and retrieve documents: PDFs, safety data sheets, reports."""
    params = {"query": query, "filters": filters, "entities": entities}
    meta = _stamp("retrieve_document", params)
    store = _get_file_store()
    hits = store.search(query, top_k=10, threshold=0.25)
    if filters:
        hits = [h for h in hits if all(
            str(h.get(k, "")).lower() == str(v).lower() for k, v in filters.items()
        )]
    seen_files: dict[str, dict] = {}
    for hit in hits:
        fname = hit.get("filename", "unknown")
        if fname not in seen_files:
            seen_files[fname] = {
                "filename": fname, "input_path": hit.get("input_path", ""),
                "output_path": hit.get("output_path", ""),
                "best_score": hit.get("score", 0), "matching_chunks": [],
            }
        seen_files[fname]["matching_chunks"].append({
            "page": hit.get("page", "?"), "chunk_type": hit.get("chunk_type", "text"),
            "score": hit.get("score", 0), "content_preview": hit.get("content", "")[:300],
        })
        seen_files[fname]["best_score"] = max(seen_files[fname]["best_score"], hit.get("score", 0))
    files = sorted(seen_files.values(), key=lambda f: f["best_score"], reverse=True)
    if files:
        file_list = ", ".join(f["filename"] for f in files[:5])
        answer = f"Found {len(files)} document(s) matching '{query}': {file_list}."
    else:
        answer = f"No documents found matching '{query}'."
    return {**meta, "answer": answer, "files": files}

# customer_growth skill
@mcp.tool()
def analyze_business_metrics(
    query: str, entities: dict = {}, context: str = "",
) -> dict[str, Any]:
    """Analyze business metrics: revenue, sales, customer growth."""
    params = {"query": query, "entities": entities, "context": context[:200] if context else ""}
    return {
        **_stamp("analyze_business_metrics", params),
        "answer": f"[MCP] Business metrics query received: '{query}'. Data source not connected yet.",
        "metrics": {},
    }


if __name__ == "__main__":
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8000"))
    print(f"[SustainAgent MCP] Starting HTTP server on {host}:{port}/mcp")
    mcp.run(transport="streamable-http", host=host, port=port, path="/mcp")
