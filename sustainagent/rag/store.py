"""
Document Store — ChromaDB-backed persistence for parsed PDF chunks.

Two separate stores (never mixed):
    KB store      -> data_storage/kb_data/chroma/      collection: kb_documents
    File store    -> data_storage/file_retrieve/chroma/ collection: file_documents
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import chromadb

from sustainagent.utils.bedrock import embed_texts
from sustainagent.rag.ranker import Ranker
from .chunking import chunk_markdown, Chunk

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

_DEFAULT_KB_CHROMA_PATH    = _PROJECT_ROOT / "data_storage" / "kb_data"    / "chroma"
_DEFAULT_FILES_CHROMA_PATH = _PROJECT_ROOT / "data_storage" / "file_retrieve" / "chroma"

_DUMMY_EMB = [0.0]


def _flatten_meta(d: dict) -> dict:
    out: dict = {}
    for k, v in d.items():
        if isinstance(v, (str, int, float, bool)):
            out[k] = v
        elif v is None:
            out[k] = ""
        else:
            out[k] = json.dumps(v, ensure_ascii=False)
    return out


class DocumentStore:
    """ChromaDB-backed store for parsed PDF chunks.

    Each instance targets ONE collection (kb_documents OR file_documents).
    Search is delegated to ``Ranker`` (BM25 -> embed -> rerank).
    """

    def __init__(
        self,
        chroma_path: Path = _DEFAULT_FILES_CHROMA_PATH,
        collection_name: str = "file_documents",
    ):
        chroma_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._col = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def _delete_by_filename(self, filename: str) -> None:
        try:
            results = self._col.get(where={"filename": filename}, include=[])
            ids = results.get("ids") or []
            if ids:
                self._col.delete(ids=ids)
        except Exception:
            pass

    def _get_docs(self, where: dict, include: list | None = None) -> dict:
        try:
            return self._col.get(
                where=where,
                include=include or ["documents", "metadatas", "embeddings"],
                limit=100_000,
            )
        except Exception:
            return {"ids": [], "documents": [], "metadatas": [], "embeddings": []}

    def upsert_document(
        self, filename: str, input_path: str, output_path: str,
        output_dir: str, markdown_content: str,
    ) -> int:
        self._delete_by_filename(filename)
        chunks = chunk_markdown(markdown_content, filename)
        now = time.time()
        contents = [c.content for c in chunks]
        try:
            embeddings = embed_texts(contents, input_type="search_document")
            embedding_lists = embeddings.tolist()
        except Exception as e:
            logger.warning("Embedding failed during upsert (%s), storing without embeddings.", e)
            embedding_lists = [_DUMMY_EMB] * len(chunks)

        chunk_ids = [f"{filename}::chunk::{i}" for i in range(len(chunks))]
        chunk_metas = [
            _flatten_meta({
                "type": "doc_chunk", "filename": c.filename, "page": c.page,
                "chunk_type": c.chunk_type, "heading": c.heading,
                "token_count": c.token_count, "input_path": input_path,
                "output_path": output_path, "output_dir": output_dir,
                "parsed_at": now,
            })
            for c in chunks
        ]
        if chunk_ids:
            self._col.add(
                ids=chunk_ids, documents=contents,
                embeddings=embedding_lists, metadatas=chunk_metas,
            )

        page_nums = {c.page for c in chunks}
        meta_doc = {
            "type": "doc_meta", "filename": filename,
            "stem": Path(filename).stem, "input_path": input_path,
            "output_path": output_path, "output_dir": output_dir,
            "pages": max(page_nums) if page_nums else 0,
            "chunks": len(chunks), "parsed_at": now, "status": "success",
        }
        self._col.upsert(
            ids=[f"{filename}::meta"], documents=[filename],
            embeddings=[_DUMMY_EMB], metadatas=[_flatten_meta(meta_doc)],
        )
        return len(chunks)

    def delete_document(self, filename: str) -> None:
        self._delete_by_filename(filename)

    def mark_failed(self, filename: str, error: str) -> None:
        self._delete_by_filename(filename)
        meta_doc = {
            "type": "doc_meta", "filename": filename,
            "stem": Path(filename).stem, "parsed_at": time.time(),
            "status": "failed", "error": error[:500],
        }
        self._col.upsert(
            ids=[f"{filename}::meta"], documents=[filename],
            embeddings=[_DUMMY_EMB], metadatas=[_flatten_meta(meta_doc)],
        )

    def list_documents(self) -> list[dict]:
        results = self._get_docs(
            where={"$and": [{"type": "doc_meta"}, {"status": "success"}]},
            include=["metadatas"],
        )
        docs = results.get("metadatas") or []
        docs.sort(key=lambda d: d.get("parsed_at", 0), reverse=True)
        return docs

    def get_chunks(self, filename: str | None = None) -> list[dict]:
        if filename:
            where = {"$and": [{"type": "doc_chunk"}, {"filename": filename}]}
        else:
            where = {"type": "doc_chunk"}
        results = self._get_docs(where=where, include=["documents", "metadatas", "embeddings"])
        ids        = results.get("ids") or []
        docs       = results.get("documents") or []
        metadatas  = results.get("metadatas") or []
        embeddings = results.get("embeddings") or []
        chunks = []
        for doc_id, content, meta, emb in zip(ids, docs, metadatas, embeddings):
            chunk = dict(meta)
            chunk["content"] = content
            chunk["embedding"] = emb
            chunks.append(chunk)
        return chunks

    def search(
        self, query: str, top_k: int = 5, threshold: float = 0.3,
        bm25_candidates: int = 100, embed_candidates: int = 20,
        filename: str | None = None,
    ) -> list[dict]:
        chunks = self.get_chunks(filename=filename)
        ranker = Ranker(chunks)
        return ranker.rank(
            query, top_k=top_k, threshold=threshold,
            bm25_candidates=bm25_candidates, embed_candidates=embed_candidates,
        )
