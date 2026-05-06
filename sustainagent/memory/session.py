"""
Agent Memory — Flexible document-based memory backed by ChromaDB (local persistent).

Document types (by convention): turn, fact, entity, trace

ChromaDB location: data_storage/memory_data/chroma/
Collection: agent_memory
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

import chromadb

_DEFAULT_CHROMA_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "data_storage" / "memory_data" / "chroma"
)
_DEFAULT_TTL = 24 * 3600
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


def _uid(prefix: str) -> str:
    return f"{prefix}::{uuid.uuid4().hex[:12]}"


class MemoryStore:
    """Schemaless document store on top of ChromaDB."""

    def __init__(self, chroma_path: Path = _DEFAULT_CHROMA_PATH):
        chroma_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(chroma_path))
        self._col = self._client.get_or_create_collection(
            name="agent_memory",
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def put(self, doc: dict[str, Any]) -> str:
        doc.setdefault("ts", time.time())
        doc_id = _uid(f"{doc.get('session_id', 'x')}::{doc.get('type', 'x')}")
        self._col.add(
            ids=[doc_id], documents=[json.dumps(doc, ensure_ascii=False)],
            metadatas=[_flatten(doc)], embeddings=[_DUMMY_EMB],
        )
        return doc_id

    def put_many(self, docs: list[dict[str, Any]]) -> list[str]:
        now = time.time()
        ids, documents, metadatas = [], [], []
        for doc in docs:
            doc.setdefault("ts", now)
            doc_id = _uid(f"{doc.get('session_id', 'x')}::{doc.get('type', 'x')}")
            ids.append(doc_id)
            documents.append(json.dumps(doc, ensure_ascii=False))
            metadatas.append(_flatten(doc))
        self._col.add(
            ids=ids, documents=documents, metadatas=metadatas,
            embeddings=[_DUMMY_EMB] * len(ids),
        )
        return ids

    def upsert_by_id(self, doc_id: str, doc: dict[str, Any]) -> None:
        doc.setdefault("ts", time.time())
        self._col.upsert(
            ids=[doc_id], documents=[json.dumps(doc, ensure_ascii=False)],
            metadatas=[_flatten(doc)], embeddings=[_DUMMY_EMB],
        )

    def _parse_results(self, results: dict) -> list[dict]:
        docs = []
        for raw in results.get("documents") or []:
            if raw:
                try:
                    docs.append(json.loads(raw))
                except json.JSONDecodeError:
                    docs.append({"_raw": raw})
        return docs

    def find_by_session(self, session_id: str, doc_type: str | None = None, limit: int = 0) -> list[dict]:
        if doc_type:
            where: dict = {"$and": [{"session_id": session_id}, {"type": doc_type}]}
        else:
            where = {"session_id": session_id}
        try:
            results = self._col.get(where=where, include=["documents"], limit=limit or 10_000)
        except Exception:
            return []
        docs = self._parse_results(results)
        docs.sort(key=lambda d: d.get("ts", 0), reverse=True)
        return docs

    def find_by_type(self, doc_type: str, limit: int = 0) -> list[dict]:
        try:
            results = self._col.get(where={"type": doc_type}, include=["documents"], limit=limit or 10_000)
        except Exception:
            return []
        docs = self._parse_results(results)
        docs.sort(key=lambda d: d.get("ts", 0), reverse=True)
        return docs

    def all(self) -> list[dict]:
        try:
            results = self._col.get(include=["documents"])
        except Exception:
            return []
        return self._parse_results(results)

    def remove_session(self, session_id: str):
        try:
            results = self._col.get(where={"session_id": session_id}, include=[])
            ids = results.get("ids") or []
            if ids:
                self._col.delete(ids=ids)
        except Exception:
            pass

    def cleanup_expired(self, ttl: float = _DEFAULT_TTL):
        cutoff = time.time() - ttl
        try:
            results = self._col.get(where={"ts": {"$lt": cutoff}}, include=[])
            ids = results.get("ids") or []
            if ids:
                self._col.delete(ids=ids)
        except Exception:
            pass

    def clear_all(self):
        try:
            results = self._col.get(include=[])
            ids = results.get("ids") or []
            if ids:
                self._col.delete(ids=ids)
        except Exception:
            pass


class SessionMemory:
    """Agent memory scoped to a session."""

    def __init__(
        self, session_id: str, max_history: int = 20,
        persist: bool = True, ttl: float = _DEFAULT_TTL,
        chroma_path: Path = _DEFAULT_CHROMA_PATH,
    ):
        self.session_id = session_id
        self.max_history = max_history
        self._ttl = ttl
        self.store: MemoryStore | None = MemoryStore(chroma_path) if persist else None
        self.history: List[Dict[str, Any]] = []
        self.context: Dict[str, Any] = {}
        if self.store:
            self._load_from_store()

    def _load_from_store(self):
        cutoff = time.time() - self._ttl
        turns = self.store.find_by_session(self.session_id, doc_type="turn")
        turns = [t for t in turns if t.get("ts", 0) > cutoff]
        turns.sort(key=lambda d: d.get("ts", 0))
        self.history = [
            {"query": t.get("query", ""), "response": t.get("response", ""),
             "metadata": t.get("metadata", {}), "timestamp": t.get("ts", 0)}
            for t in turns[-self.max_history:]
        ]
        facts = self.store.find_by_session(self.session_id, doc_type="fact")
        for f in facts:
            if f.get("ts", 0) > cutoff:
                self.context[f["key"]] = f["value"]

    def add_turn(self, query: str, response: str, metadata: Dict[str, Any] | None = None):
        turn = {"query": query, "response": response, "metadata": metadata or {}, "timestamp": time.time()}
        self.history.append(turn)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        if self.store:
            self.store.put({"type": "turn", "session_id": self.session_id,
                            "query": query, "response": response, "metadata": metadata or {}})

    def set_context_var(self, key: str, value: Any):
        self.context[key] = value
        if self.store:
            doc_id = f"{self.session_id}::fact::{key}"
            self.store.upsert_by_id(doc_id, {"type": "fact", "session_id": self.session_id,
                                              "key": key, "value": value, "source": "context_var"})

    def get_context_var(self, key: str, default: Any = None):
        return self.context.get(key, default)

    def add_fact(self, key: str, value: Any, source: str = "agent"):
        self.context[key] = value
        if self.store:
            doc_id = f"{self.session_id}::fact::{key}"
            self.store.upsert_by_id(doc_id, {"type": "fact", "session_id": self.session_id,
                                              "key": key, "value": value, "source": source})

    def add_entity(self, name: str, category: str, attributes: dict[str, Any] | None = None):
        if self.store:
            doc_id = f"{self.session_id}::entity::{name}"
            self.store.upsert_by_id(doc_id, {"type": "entity", "session_id": self.session_id,
                                              "name": name, "category": category,
                                              "attributes": attributes or {}})

    def add_trace(self, trace: list[dict[str, Any]], plan: list[dict[str, Any]] | None = None, result: str = ""):
        if self.store:
            self.store.put({"type": "trace", "session_id": self.session_id,
                            "trace": trace, "plan": plan or [], "result": result})

    def get_context(self, num_turns: int = 3) -> str:
        recent = self.history[-num_turns:]
        lines = [f"User: {t['query']}\nAssistant: {t['response']}" for t in recent]
        return "\n\n".join(lines)

    def get_facts(self) -> dict[str, Any]:
        if not self.store:
            return dict(self.context)
        facts = self.store.find_by_session(self.session_id, doc_type="fact")
        return {f["key"]: f["value"] for f in facts if "key" in f}

    def get_entities(self, category: str | None = None) -> list[dict]:
        if not self.store:
            return []
        entities = self.store.find_by_session(self.session_id, doc_type="entity")
        if category:
            entities = [e for e in entities if e.get("category") == category]
        return entities

    def get_traces(self, limit: int = 5) -> list[dict]:
        if not self.store:
            return []
        return self.store.find_by_session(self.session_id, doc_type="trace", limit=limit)

    def get_all_memories(self, limit: int = 50) -> list[dict]:
        if not self.store:
            return []
        return self.store.find_by_session(self.session_id, limit=limit)

    def get_cross_session_turns(self, limit: int = 200, ttl: float = _DEFAULT_TTL) -> list[dict]:
        if not self.store:
            return []
        cutoff = time.time() - ttl
        all_turns = self.store.find_by_type("turn", limit=limit)
        return [
            {"query": t.get("query", ""), "response": t.get("response", ""),
             "metadata": t.get("metadata", {}), "timestamp": t.get("ts", 0),
             "session_id": t.get("session_id", "")}
            for t in all_turns
            if t.get("session_id") != self.session_id and t.get("ts", 0) > cutoff
        ]

    def clear(self):
        self.history.clear()
        self.context.clear()
        if self.store:
            self.store.remove_session(self.session_id)
