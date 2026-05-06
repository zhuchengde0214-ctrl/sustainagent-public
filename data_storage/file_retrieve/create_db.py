#!/usr/bin/env python3
"""
create_db.py — Build and maintain the file-retrieval ChromaDB (local only).

Collection : file_documents
Storage    : Local only at data_storage/file_retrieve/chroma/
Admin only : never called by the web UI or user flows.

Workflow
--------
1. Drop PDF files into  data_storage/file_retrieve/upload_files/
2. Run:  python data_storage/file_retrieve/create_db.py add
3. Each PDF is processed through the Data_pipeline (PDF → Markdown),
   chunked with the project chunking strategy, embedded via Cohere on
   Bedrock, and upserted into the file_documents ChromaDB collection locally.

Operations
----------
    init          Wipe and recreate a fresh empty collection locally.
    add           Process all PDFs in upload_files/ and upsert into file_documents.
    delete <name> Remove all chunks for one or more filenames from the collection.

Flags
-----
    -u / --update   Re-ingest files that already exist (default: skip)

Environment variables
---------------------
    BEDROCK_REGION   AWS region for Cohere embed (default: us-east-1)
    EMBED_MODEL_ID   Cohere model ID (default: cohere.embed-multilingual-v3)

Usage
-----
    # Drop PDFs into upload_files/, then:
    python data_storage/file_retrieve/create_db.py add
    python data_storage/file_retrieve/create_db.py add -u   # overwrite existing
    python data_storage/file_retrieve/create_db.py delete report.pdf
    python data_storage/file_retrieve/create_db.py init
"""
from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import chromadb

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

# ── Paths ──────────────────────────────────────────────────────────────────
_THIS_DIR          = Path(__file__).resolve().parent          # data_storage/file_retrieve/
_PROJECT_ROOT      = _THIS_DIR.parent.parent                  # project root
_DATA_PIPELINE_DIR = _PROJECT_ROOT / "Data_pipeline"
_DATA_OUTPUT_DIR   = _DATA_PIPELINE_DIR / "data_output"
_UPLOAD_DIR        = _THIS_DIR / "upload_files"
_LOCAL_CHROMA_DIR  = _THIS_DIR / "chroma"

if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sustainagent.rag.chunking import chunk_markdown  # noqa: E402
from sustainagent.utils.bedrock import embed_texts     # noqa: E402

# ── Config ─────────────────────────────────────────────────────────────────
_COLLECTION = "file_documents"


# ── ChromaDB helpers ───────────────────────────────────────────────────────

def _open_collection():
    _LOCAL_CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(_LOCAL_CHROMA_DIR))
    collection = client.get_or_create_collection(
        name=_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    return client, collection


def _existing_filenames(collection) -> set[str]:
    results = collection.get(include=["metadatas"])
    return {m["filename"] for m in results["metadatas"] if m} if results["metadatas"] else set()


def _delete_file_chunks(collection, filename: str) -> int:
    results = collection.get(where={"filename": filename}, include=[])
    ids = results.get("ids", [])
    if ids:
        collection.delete(ids=ids)
    return len(ids)


# ── PDF → Markdown (Data_pipeline) ────────────────────────────────────────

def _run_pipeline(pdf_path: Path) -> Path | None:
    """Run the Data_pipeline on a PDF. Returns path to output .md or None on failure."""
    logger.info("  Parsing:   %s", pdf_path.name)
    result = subprocess.run(
        [sys.executable, "run_pipeline.py", str(pdf_path)],
        cwd=str(_DATA_PIPELINE_DIR),
        capture_output=True,
        text=True,
        timeout=600,
    )
    output_md = _DATA_OUTPUT_DIR / pdf_path.stem / f"{pdf_path.stem}.md"
    if result.returncode == 0 and output_md.exists():
        return output_md
    err = (result.stderr or result.stdout or "unknown")[:400]
    logger.error("  Pipeline failed for %s: %s", pdf_path.name, err)
    return None


# ── Chunk → Embed → Upsert ────────────────────────────────────────────────

def _upsert_pdf(pdf_path: Path, collection, update: bool) -> int:
    """Full pipeline for one PDF: parse → chunk → embed → upsert.

    Returns number of chunks upserted, -1 if skipped, 0 on failure.
    """
    filename = pdf_path.name
    existing = _existing_filenames(collection)

    if filename in existing:
        if not update:
            logger.info("  [skip]   %s already in collection (use -u to update)", filename)
            return -1
        n_del = _delete_file_chunks(collection, filename)
        logger.info("  [update] Removed %d existing chunks for %s", n_del, filename)

    # Step 1 — PDF → Markdown via Data_pipeline
    output_md = _run_pipeline(pdf_path)
    if output_md is None:
        return 0

    # Step 2 — Markdown → Chunks (project chunking strategy)
    md_content = output_md.read_text(encoding="utf-8")
    chunks = chunk_markdown(md_content, filename)
    if not chunks:
        logger.warning("  No chunks produced for %s", filename)
        return 0
    logger.info("  Chunked:   %d chunks  (%s)", len(chunks), filename)

    # Step 3 — Embed all chunks in one batched call (Cohere via Bedrock)
    # Truncate to 2000 chars — Cohere embed API limit is 2048 tokens
    texts = [c.content[:2000] for c in chunks]
    logger.info("  Embedding: %d chunks …", len(chunks))
    embeddings = embed_texts(texts, input_type="search_document")

    # Step 4 — Upsert into ChromaDB
    collection.upsert(
        ids=[f"{filename}::{c.page}::{i}" for i, c in enumerate(chunks)],
        documents=texts,
        embeddings=embeddings.tolist(),
        metadatas=[
            {
                "filename":    c.filename,
                "page":        c.page,
                "chunk_type":  c.chunk_type,
                "heading":     c.heading,
                "token_count": c.token_count,
            }
            for c in chunks
        ],
    )
    logger.info("  [✓]        %s → %d chunks upserted", filename, len(chunks))
    return len(chunks)


# ── Operations ─────────────────────────────────────────────────────────────

def op_init() -> None:
    """Wipe and recreate a fresh empty file_documents collection locally."""
    _LOCAL_CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(_LOCAL_CHROMA_DIR))
    try:
        client.delete_collection(_COLLECTION)
    except Exception:
        pass
    client.create_collection(name=_COLLECTION, metadata={"hnsw:space": "cosine"})
    logger.info("Initialised empty collection '%s' at %s", _COLLECTION, _LOCAL_CHROMA_DIR)


def op_add(update: bool) -> None:
    """Process all PDFs in upload_files/ and upsert into file_documents."""
    _UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(_UPLOAD_DIR.glob("*.pdf"))
    if not pdfs:
        logger.warning("No PDFs found in %s", _UPLOAD_DIR)
        return
    logger.info("Found %d PDF(s) in upload_files/", len(pdfs))

    _, collection = _open_collection()

    ok = skip = fail = 0
    for pdf in pdfs:
        n = _upsert_pdf(pdf, collection, update)
        if n == -1:   skip += 1
        elif n > 0:   ok   += 1
        else:         fail += 1
    logger.info("Done — added: %d  skipped: %d  failed: %d", ok, skip, fail)


def op_delete(filenames: list[str]) -> None:
    """Remove all chunks for the given filenames from file_documents."""
    _, collection = _open_collection()

    total = 0
    for name in filenames:
        n = _delete_file_chunks(collection, name)
        if n:
            logger.info("  [✓] Deleted %d chunks for '%s'", n, name)
            total += n
        else:
            logger.warning("  [!] '%s' not found in collection", name)
    logger.info("Done — %d chunk(s) removed total", total)


# ── CLI ────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Admin tool — manage the file_documents ChromaDB collection (local).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Wipe and recreate a fresh empty collection")

    p_add = sub.add_parser("add", help="Process all PDFs in upload_files/ and upsert")
    p_add.add_argument("-u", "--update", action="store_true",
                       help="Re-ingest files that already exist (default: skip)")

    p_del = sub.add_parser("delete", help="Remove file(s) from the collection by filename")
    p_del.add_argument("files", nargs="+", metavar="FILENAME",
                       help="Filename(s) to delete (e.g. report.pdf)")

    args = parser.parse_args()
    if args.command == "init":
        op_init()
    elif args.command == "add":
        op_add(args.update)
    elif args.command == "delete":
        op_delete(args.files)


if __name__ == "__main__":
    main()
