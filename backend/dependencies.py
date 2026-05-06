"""Shared dependencies — singleton stores reused across requests."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from sustainagent.memory.chat_history import ChatHistoryStore
from sustainagent.rag import DocumentStore, _DEFAULT_FILES_CHROMA_PATH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "Data_pipeline"
DATA_INPUT_DIR = DATA_DIR / "data_input"
DATA_OUTPUT_DIR = DATA_DIR / "data_output"
DATA_INPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_chat_store() -> ChatHistoryStore:
    return ChatHistoryStore()


@lru_cache
def get_upload_store() -> DocumentStore:
    return DocumentStore(
        chroma_path=_DEFAULT_FILES_CHROMA_PATH,
        collection_name="file_documents",
    )
