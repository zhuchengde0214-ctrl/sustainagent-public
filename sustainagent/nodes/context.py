"""
Context Build-up Node — Assembles the full conversation context before planning.

Responsibilities:
1. Resolve referents in user query (it / this / that -> entity)
2. Retrieve short-term and long-term session memory
3. Retrieve relevant chunks from user-uploaded documents (file_documents collection)

NOTE — Two separate ChromaDB stores (never mixed):
    file_documents  <- data_storage/file_retrieve/chroma/  collection: file_documents
                      Written by the upload API when a user uploads a PDF
                      READ HERE to build retrieved_docs context
    kb_documents    <- data_storage/kb_data/chroma/       collection: kb_documents
                      Developer/maintainer-maintained knowledge base
                      READ ONLY by MCP tools (answer_from_knowledge_base,
                      retrieve_document) — never touched here

Output fields written to AppState:
    user_query      — referent-resolved query forwarded downstream
    enriched_query  — same, explicit field for schema clarity
    memory_context  — full memory bundle (recent turns, facts, entities, ...)
    retrieved_docs  — top-5 user-upload chunks relevant to this query
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from langgraph.types import Command

from sustainagent.memory.session import SessionMemory
from sustainagent.memory.bi_encoder import BiEncoderRetriever
from sustainagent.state import AppState
from sustainagent.rag import DocumentStore, _DEFAULT_FILES_CHROMA_PATH

logger = logging.getLogger(__name__)


class MemoryResolver:
    """Resolve context and referents from session memory."""

    REFERENTS = {"it", "this", "that", "its"}

    def resolve_referent(
        self, query: str, session: SessionMemory
    ) -> tuple[str, dict[str, Any]]:
        """Detect and resolve referents in query.

        Returns:
            (enriched_query, resolved_context)
        """
        resolved_context: dict[str, Any] = {}
        enriched_query = query

        has_referent = any(ref in query.lower() for ref in self.REFERENTS)

        if has_referent and len(session.history) > 0:
            last_product = session.get_context_var("current_product")
            last_boundary = session.get_context_var("current_boundary")
            last_intent = session.history[-1].get("metadata", {}).get("intent")
            
            if last_product:
                enriched_query = enriched_query.replace("it", last_product)
                enriched_query = enriched_query.replace("this", last_product)
                resolved_context["resolved_product"] = last_product

            if last_boundary:
                resolved_context["resolved_boundary"] = last_boundary

            if last_intent:
                resolved_context["previous_intent"] = last_intent

        return enriched_query, resolved_context

    def extract_context_summary(self, session: SessionMemory) -> dict[str, Any]:
        """Extract a brief summary of the session context."""
        summary: dict[str, Any] = {
            "session_id": session.session_id,
            "turn_count": len(session.history),
            "context_vars": dict(session.context),
        }
        if session.history:
            last_turn = session.history[-1]
            summary["last_intent"] = last_turn.get("metadata", {}).get("intent")
            summary["last_product"] = session.get_context_var("current_product")
        return summary


def context_buildup_node(
    state: AppState,
    session_memory: SessionMemory | None = None,
    user_upload_store: DocumentStore | None = None,
) -> Command[Literal["planner_node"]]:
    """Build full conversation context before planning.

    Steps:
        1. Resolve referents in the user query.
        2. Retrieve recent + semantically-relevant turns (within- and
           cross-session).
        3. Collect facts and entities from flexible memory.
        4. Search user-uploaded documents (user_uploads.json) and inject
           the top matches into ``retrieved_docs``.

    Args:
        state:             Current AppState.
        session_memory:    Injected SessionMemory (created per-session in
                           graph.py via closure).
        user_upload_store: Optional injected DocumentStore pointing at
                           user_uploads.json (useful for testing / DI).
    """
    user_query = state.get("user_query", "").strip()
    session_id = state.get("session_id", "default")

    session = session_memory or SessionMemory(session_id=session_id)
    resolver = MemoryResolver()
    retriever = BiEncoderRetriever()

    # -- 1  Referent resolution
    enriched_query, resolved_context = resolver.resolve_referent(user_query, session)

    # -- 2  Session summary
    context_summary = resolver.extract_context_summary(session)

    # -- 3  Recent turns (fast path)
    recent_context = session.get_context(num_turns=3)

    # -- 4  Bi-encoder retrieval — same session
    recent_queries = {t["query"] for t in session.history[-3:]}
    retrieved_turns = [
        t
        for t in retriever.retrieve(
            query=enriched_query,
            turns=session.history,
            top_k=3,
        )
        if t["query"] not in recent_queries
    ]

    # -- 4b Cross-session retrieval
    within_session_queries = recent_queries | {t["query"] for t in retrieved_turns}
    cross_session_pool = session.get_cross_session_turns(limit=200)
    cross_session_turns = [
        t
        for t in retriever.retrieve(
            query=enriched_query,
            turns=cross_session_pool,
            top_k=3,
        )
        if t["query"] not in within_session_queries
    ]

    # -- 5  Facts and entities
    facts = session.get_facts()
    entities = session.get_entities()

    # -- 6  Memory context bundle
    enrichment: dict[str, Any] = {
        "original_query": user_query,
        "enriched_query": enriched_query,
        "resolved_referents": resolved_context,
        "session_context": context_summary,
        "recent_context": recent_context,
        "retrieved_turns": retrieved_turns,
        "cross_session_turns": cross_session_turns,
        "facts": facts,
        "entities": entities,
    }

    # -- 7  User-upload document retrieval
    # Searches file_documents collection only — the KB (kb_documents)
    # is exclusively accessed by MCP tools and is never read here.
    store = user_upload_store or DocumentStore(
        chroma_path=_DEFAULT_FILES_CHROMA_PATH,
        collection_name="file_documents",
    )
    try:
        raw_docs = store.search(enriched_query, top_k=5, threshold=0.2)
    except Exception as exc:
        logger.warning("User-upload retrieval failed (%s); continuing without docs.", exc)
        raw_docs = []

    retrieved_docs = [
        {
            "filename": r["filename"],
            "page": r.get("page", 0),
            "chunk_type": r.get("chunk_type", "text"),
            "heading": r.get("heading", ""),
            "score": r["score"],
            "content": r["content"][:2000],
        }
        for r in raw_docs
    ]

    logger.info(
        "context_buildup_node: session=%s enriched=%r user_docs=%d",
        session_id,
        enriched_query,
        len(retrieved_docs),
    )

    return Command(
        update={
            "user_query": enriched_query,
            "enriched_query": enriched_query,
            "memory_context": enrichment,
            "retrieved_docs": retrieved_docs,
        },
        goto="planner_node",
    )
