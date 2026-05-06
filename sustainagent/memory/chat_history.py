"""
Chat History Store — Long-term conversation history backed by ChromaDB.

ChromaDB location: data_storage/memory_data/chroma/
Collection: chat_history
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import chromadb

_DEFAULT_CHROMA_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "data_storage" / "memory_data" / "chroma"
)
_DUMMY_EMB = [0.0]


def _flatten(doc: dict) -> dict:
    meta: dict = {}
    for k, v in doc.items():
        if isinstance(v, (str, int, float, bool)):
            meta[k] = v
        elif v is None:
            meta[k] = ""
        else:
            meta[k] = json.dumps(v, ensure_ascii=False)
    return meta


class ChatHistoryStore:
    """Persistent store for all chat sessions and their messages."""

    def __init__(self, chroma_path: Path = _DEFAULT_CHROMA_PATH):
        chroma_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._col = self._client.get_or_create_collection(
            name="chat_history", metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def _get_docs(self, where: dict, limit: int = 10_000) -> list[dict]:
        try:
            results = self._col.get(where=where, include=["documents"], limit=limit)
        except Exception:
            return []
        docs = []
        for raw in results.get("documents") or []:
            if raw:
                try:
                    docs.append(json.loads(raw))
                except json.JSONDecodeError:
                    pass
        return docs

    def create_session(self, session_id: str, title: str = "New Chat") -> dict:
        doc = {"type": "session", "session_id": session_id, "title": title,
               "created_at": time.time(), "updated_at": time.time()}
        self._col.add(
            ids=[f"session::{session_id}"],
            documents=[json.dumps(doc, ensure_ascii=False)],
            metadatas=[_flatten(doc)], embeddings=[_DUMMY_EMB],
        )
        return doc

    def list_sessions(self) -> list[dict]:
        docs = self._get_docs({"type": "session"})
        docs.sort(key=lambda d: d.get("updated_at", 0), reverse=True)
        return docs

    def get_session(self, session_id: str) -> dict | None:
        try:
            results = self._col.get(ids=[f"session::{session_id}"], include=["documents"])
        except Exception:
            return None
        for raw in results.get("documents") or []:
            if raw:
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    pass
        return None

    def update_session_title(self, session_id: str, title: str):
        existing = self.get_session(session_id)
        if not existing:
            return
        existing["title"] = title
        existing["updated_at"] = time.time()
        self._col.upsert(
            ids=[f"session::{session_id}"],
            documents=[json.dumps(existing, ensure_ascii=False)],
            metadatas=[_flatten(existing)], embeddings=[_DUMMY_EMB],
        )

    def touch_session(self, session_id: str):
        existing = self.get_session(session_id)
        if not existing:
            return
        existing["updated_at"] = time.time()
        self._col.upsert(
            ids=[f"session::{session_id}"],
            documents=[json.dumps(existing, ensure_ascii=False)],
            metadatas=[_flatten(existing)], embeddings=[_DUMMY_EMB],
        )

    def delete_session(self, session_id: str):
        try:
            self._col.delete(ids=[f"session::{session_id}"])
        except Exception:
            pass
        try:
            results = self._col.get(
                where={"$and": [{"session_id": session_id}, {"type": "message"}]}, include=[],
            )
            ids = results.get("ids") or []
            if ids:
                self._col.delete(ids=ids)
        except Exception:
            pass

    def add_message(self, session_id: str, role: str, content: str, metadata: dict[str, Any] | None = None):
        ts = time.time()
        doc = {"type": "message", "session_id": session_id, "role": role,
               "content": content, "metadata": metadata or {}, "ts": ts}
        self._col.add(
            ids=[f"message::{session_id}::{ts}"],
            documents=[json.dumps(doc, ensure_ascii=False)],
            metadatas=[_flatten(doc)], embeddings=[_DUMMY_EMB],
        )
        self.touch_session(session_id)

    def get_messages(self, session_id: str) -> list[dict]:
        docs = self._get_docs({"$and": [{"session_id": session_id}, {"type": "message"}]})
        docs.sort(key=lambda d: d.get("ts", 0))
        return docs

    def count_messages(self, session_id: str) -> int:
        return len(self.get_messages(session_id))
