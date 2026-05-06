"""
rag — Three-stage KB retrieval for SustainAgent.

Pipeline: BM25 (top-100) -> Embed cosine-sim (top-20) -> Cohere Rerank (top-5)
"""
from .store import DocumentStore, _DEFAULT_KB_CHROMA_PATH, _DEFAULT_FILES_CHROMA_PATH
from .ranker import Ranker
from .chunking import chunk_markdown, Chunk

__all__ = [
    "DocumentStore",
    "Ranker",
    "chunk_markdown",
    "Chunk",
    "_DEFAULT_KB_CHROMA_PATH",
    "_DEFAULT_FILES_CHROMA_PATH",
]
