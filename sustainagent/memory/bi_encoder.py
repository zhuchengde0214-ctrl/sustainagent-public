"""
Embedding-based retrieval for conversation history.

Uses cohere.embed-multilingual-v3 via AWS Bedrock for semantic similarity.
Falls back to keyword scoring when the embedding call is unavailable.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class BiEncoderRetriever:
    """Retrieve the most relevant turns from conversation history."""

    def retrieve(self, query: str, turns: List[Dict[str, Any]], top_k: int = 3) -> List[Dict[str, Any]]:
        if not turns:
            return []
        try:
            scored = self._embedding_score(query, turns)
        except Exception as e:
            logger.warning("Embedding retrieval failed (%s), falling back to keyword scoring.", e)
            scored = self._keyword_score(query, turns)
        scored.sort(key=lambda x: x["_score"], reverse=True)
        return scored[:top_k]

    def _embedding_score(self, query: str, turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        from sustainagent.utils.bedrock import embed_texts, cosine_similarity

        turn_texts = [f"{t.get('query', '')} {t.get('response', '')}".strip() for t in turns]
        query_vec = embed_texts([query], input_type="search_query")
        turn_vecs = embed_texts(turn_texts, input_type="search_document")
        scores = cosine_similarity(query_vec, turn_vecs).flatten()
        results = []
        for turn, score in zip(turns, scores):
            scored_turn = dict(turn)
            scored_turn["_score"] = float(score)
            results.append(scored_turn)
        return results

    def _keyword_score(self, query: str, turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        query_tokens = set(query.lower().split())
        results = []
        for turn in turns:
            turn_text = f"{turn['query']} {turn['response']}".lower()
            turn_tokens = set(turn_text.split())
            scored_turn = dict(turn)
            scored_turn["_score"] = len(query_tokens & turn_tokens)
            results.append(scored_turn)
        return results
