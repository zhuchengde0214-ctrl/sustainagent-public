"""
Ranker — three-stage retrieval funnel for SustainAgent KB RAG.

    Stage 1  BM25 sparse keyword retrieval   -> top-100
    Stage 2  Cohere embedding cosine-sim      -> top-20
    Stage 3  Cohere Rerank cross-encoder      -> top-5

Fallback chain:
    Stage 2 fails  -> skip to Stage 3 with BM25 top-20
    Stage 3 fails  -> return Stage 2 embedding results
    Full pipeline  -> dense cosine-similarity only
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

import boto3
import numpy as np
from rank_bm25 import BM25Okapi

from sustainagent.utils.bedrock import embed_texts, cosine_similarity

logger = logging.getLogger(__name__)

_RERANK_MODEL_ID = os.getenv("RERANK_MODEL_ID", "cohere.rerank-v3-5:0")
_BEDROCK_REGION  = os.getenv("BEDROCK_REGION", "us-east-1")

_SPLIT_RE = re.compile(r"[\s\-_/\\|,.;:!?(){}[\]<>\"'`~@#$%^&*+=]+")


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _SPLIT_RE.split(text.lower()) if len(tok) > 1]


def _cohere_rerank(query: str, documents: list[str], top_n: int) -> list[dict]:
    if not documents:
        return []
    client = boto3.client("bedrock-runtime", region_name=_BEDROCK_REGION)
    body = {
        "api_version": 2,
        "query": query,
        "documents": documents,
        "top_n": min(top_n, len(documents)),
    }
    response = client.invoke_model(
        modelId=_RERANK_MODEL_ID,
        body=json.dumps(body),
        contentType="application/json",
    )
    result = json.loads(response["body"].read())
    ranked = result.get("results", [])
    ranked.sort(key=lambda r: r["relevance_score"], reverse=True)
    return ranked


class Ranker:
    """Three-stage funnel: BM25 -> Embed cosine-sim -> Cohere Rerank."""

    def __init__(self, chunks: list[dict]):
        self._chunks = chunks
        self._bm25: BM25Okapi | None = None

        if chunks:
            corpus = [
                _tokenize(c.get("content", ""))
                + _tokenize(Path(c.get("filename", "")).stem)
                for c in chunks
            ]
            self._bm25 = BM25Okapi(corpus)
            logger.info("Ranker: BM25 index built over %d chunks.", len(chunks))

    def rank(
        self,
        query: str,
        top_k: int = 5,
        threshold: float = 0.3,
        bm25_candidates: int = 100,
        embed_candidates: int = 20,
    ) -> list[dict]:
        if not self._chunks or not self._bm25:
            return []
        try:
            return self._three_stage(query, top_k, threshold, bm25_candidates, embed_candidates)
        except Exception as e:
            logger.warning("Three-stage ranking failed (%s), falling back to dense search.", e)
            return self._dense_fallback(query, top_k, threshold)

    def _three_stage(self, query, top_k, threshold, bm25_candidates, embed_candidates):
        bm25_hits = self._stage1_bm25(query, bm25_candidates)
        if not bm25_hits:
            return []

        try:
            embed_hits = self._stage2_embed(query, bm25_hits, embed_candidates)
        except Exception as e:
            logger.warning("Embed stage failed (%s), using BM25 top-%d.", e, embed_candidates)
            embed_hits = [(idx, score, 0.0) for idx, score in bm25_hits[:embed_candidates]]

        try:
            return self._stage3_rerank(query, embed_hits, top_k, threshold)
        except Exception as e:
            logger.warning("Rerank stage failed (%s), returning embed results.", e)
            return self._embed_hits_to_results(embed_hits, top_k, threshold)

    def _stage1_bm25(self, query, bm25_candidates):
        scores = self._bm25.get_scores(_tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:bm25_candidates]
        hits = [(i, scores[i]) for i in ranked if scores[i] > 0]
        if hits:
            logger.info("Stage 1 BM25: %d candidates (top=%.3f)", len(hits), hits[0][1])
        return hits

    def _stage2_embed(self, query, bm25_hits, embed_candidates):
        query_vec = embed_texts([query], input_type="search_query")
        emb_rows, valid = [], []
        for idx, bm25_score in bm25_hits:
            emb = self._chunks[idx].get("embedding")
            if emb is not None:
                emb_rows.append(emb)
                valid.append((idx, bm25_score))
        if not emb_rows:
            raise ValueError("No stored embeddings on BM25 candidates")
        emb_matrix = np.array(emb_rows, dtype=np.float32)
        cos_scores = cosine_similarity(query_vec, emb_matrix).flatten()
        top_idx = np.argsort(cos_scores)[::-1][:embed_candidates]
        hits = [(valid[i][0], valid[i][1], float(cos_scores[i])) for i in top_idx]
        logger.info("Stage 2 Embed: %d -> %d candidates (top cosine=%.3f)",
                     len(valid), len(hits), hits[0][2] if hits else 0)
        return hits

    def _stage3_rerank(self, query, embed_hits, top_k, threshold):
        candidate_docs  = [self._chunks[idx] for idx, _, _ in embed_hits]
        candidate_texts = [d.get("content", "") for d in candidate_docs]
        rerank_results = _cohere_rerank(query, candidate_texts, top_n=top_k)
        results = []
        for rr in rerank_results:
            score = rr["relevance_score"]
            if score < threshold:
                continue
            i = rr["index"]
            _, bm25_score, embed_score = embed_hits[i]
            doc = {k: v for k, v in candidate_docs[i].items() if k != "embedding"}
            doc["score"]       = round(score, 4)
            doc["embed_score"] = round(embed_score, 4)
            doc["bm25_score"]  = round(bm25_score, 4)
            results.append(doc)
        logger.info("Stage 3 Rerank: %d results (threshold=%.2f)", len(results), threshold)
        return results

    def _dense_fallback(self, query, top_k, threshold):
        ready = [c for c in self._chunks if c.get("embedding") is not None]
        if not ready:
            return []
        try:
            query_vec = embed_texts([query], input_type="search_query")
        except Exception as e:
            logger.warning("Query embedding failed (%s).", e)
            return []
        matrix = np.array([c["embedding"] for c in ready], dtype=np.float32)
        scores = cosine_similarity(query_vec, matrix).flatten()
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        results = []
        for idx, score in ranked[:top_k]:
            if score < threshold:
                break
            doc = {k: v for k, v in ready[idx].items() if k != "embedding"}
            doc["score"] = round(float(score), 4)
            results.append(doc)
        return results

    def _embed_hits_to_results(self, embed_hits, top_k, threshold):
        results = []
        for idx, bm25_score, embed_score in embed_hits[:top_k]:
            if embed_score < threshold:
                continue
            doc = {k: v for k, v in self._chunks[idx].items() if k != "embedding"}
            doc["score"]       = round(embed_score, 4)
            doc["embed_score"] = round(embed_score, 4)
            doc["bm25_score"]  = round(bm25_score, 4)
            results.append(doc)
        return results
