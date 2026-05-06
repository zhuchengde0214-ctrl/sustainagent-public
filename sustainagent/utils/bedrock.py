"""
Bedrock Embedding Utilities — Cohere embed-multilingual-v3 via AWS Bedrock.

Shared by RAG ranker, document store, bi-encoder retriever, and other modules.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import boto3
import numpy as np

logger = logging.getLogger(__name__)

_MODEL_ID = os.getenv("EMBED_MODEL_ID", "cohere.embed-multilingual-v3")
_REGION = os.getenv("BEDROCK_REGION", "us-east-1")
_MAX_BATCH = 96


def embed_texts(
    texts: list[str],
    input_type: str = "search_document",
) -> np.ndarray:
    """Embed a list of texts using Cohere via Bedrock.

    Args:
        texts:      List of strings to embed.
        input_type: ``"search_document"`` for corpus, ``"search_query"`` for queries.

    Returns:
        numpy array of shape ``(len(texts), embedding_dim)``.
    """
    if not texts:
        return np.empty((0, 0), dtype=np.float32)

    client = boto3.client("bedrock-runtime", region_name=_REGION)
    all_embeddings: list[list[float]] = []

    for start in range(0, len(texts), _MAX_BATCH):
        batch = texts[start : start + _MAX_BATCH]
        body = {
            "texts": batch,
            "input_type": input_type,
        }
        response = client.invoke_model(
            modelId=_MODEL_ID,
            body=json.dumps(body),
            contentType="application/json",
        )
        result = json.loads(response["body"].read())
        all_embeddings.extend(result["embeddings"])

    return np.array(all_embeddings, dtype=np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Row-wise cosine similarity between arrays *a* and *b*.

    Args:
        a: shape ``(M, D)``
        b: shape ``(N, D)``

    Returns:
        shape ``(M, N)``
    """
    a_norm = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-10)
    b_norm = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-10)
    return a_norm @ b_norm.T
