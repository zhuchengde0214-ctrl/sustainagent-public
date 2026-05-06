"""
SustainAgent FastAPI Backend

Run (from repo root):
    uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from sustainagent.graph import build_graph
from sustainagent.memory.session import SessionMemory

from .dependencies import (
    DATA_INPUT_DIR,
    DATA_OUTPUT_DIR,
    DATA_DIR,
    get_chat_store,
    get_upload_store,
)
from .schemas import (
    ChatRequest,
    DocumentOut,
    MessageOut,
    SessionCreate,
    SessionOut,
)

logger = logging.getLogger(__name__)

app = FastAPI(title="SustainAgent API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helpers ──────────────────────────────────────────────────────

_NODE_LABELS = {
    "context_buildup_node": ("context", "Context Build-up"),
    "planner_node": ("planner", "Planner"),
    "validator_node": ("validator", "Validator"),
    "executor_loop_node": ("executor", "Executor"),
    "evaluator_node": ("evaluator", "Evaluator"),
    "memory_write_node": ("memory", "Memory Write"),
}


def _sse_event(event: str, data: Any) -> str:
    """Format a Server-Sent Event."""
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


# ── Chat (SSE streaming) ────────────────────────────────────────

@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Stream graph execution as Server-Sent Events."""

    def event_stream():
        chat_store = get_chat_store()
        session_memory = SessionMemory(session_id=req.session_id)
        graph = build_graph(session_memory=session_memory)

        # Persist user message
        chat_store.add_message(req.session_id, "user", req.query)

        # Auto-title from first message
        session_info = chat_store.get_session(req.session_id)
        if session_info and session_info.get("title") == "New Chat":
            title = req.query[:40] + ("\u2026" if len(req.query) > 40 else "")
            chat_store.update_session_title(req.session_id, title)

        input_state = {
            "user_query": req.query,
            "session_id": req.session_id,
            "max_loops": req.max_loops,
            "max_steps_per_plan": req.max_steps_per_plan,
            "loop_count": 0,
            "step_results": [],
            "execution_trace": [],
            "execution_plan": [],
        }

        result: dict = {}
        try:
            for event in graph.stream(input_state, stream_mode="updates"):
                for node_name, update in event.items():
                    key, label = _NODE_LABELS.get(node_name, (node_name, node_name))

                    # Build node summary for frontend
                    node_data: dict[str, Any] = {
                        "node": node_name,
                        "key": key,
                        "label": label,
                    }

                    if node_name == "planner_node":
                        plan = update.get("execution_plan") or []
                        node_data["plan"] = plan
                        node_data["loop_count"] = update.get("loop_count", 0)

                    elif node_name == "validator_node":
                        node_data["passed"] = update.get("validation_passed", False)
                        node_data["errors"] = update.get("validation_errors") or []
                        # Check forced pass from trace
                        cur_trace = update.get("execution_trace") or []
                        vt = [t for t in cur_trace if t.get("node") == "validator_node"]
                        if vt:
                            node_data["forced_pass"] = vt[-1].get("forced_pass", False)
                            node_data["force_reason"] = vt[-1].get("force_reason", "")

                    elif node_name == "executor_loop_node":
                        step_results = update.get("step_results") or []
                        prev_len = len(result.get("step_results") or [])
                        node_data["steps"] = [
                            {"skill": sr.get("skill", "?"), "success": sr.get("success", False)}
                            for sr in step_results[prev_len:]
                        ]

                    elif node_name == "evaluator_node":
                        node_data["result"] = update.get("evaluation_result", "?")
                        node_data["reason"] = update.get("evaluation_reason", "")
                        cur_trace = update.get("execution_trace") or []
                        et = [t for t in cur_trace if t.get("node") == "evaluator_node"]
                        if et:
                            node_data["replan"] = et[-1].get("replan", False)

                    elif node_name == "context_buildup_node":
                        node_data["doc_count"] = len(update.get("retrieved_docs") or [])

                    yield _sse_event("node", node_data)
                    result.update(update)

            # Final answer
            answer = result.get("final_answer", "(no answer)")
            trace = result.get("execution_trace") or []

            yield _sse_event("answer", {"content": answer})
            yield _sse_event("trace", trace)
            yield _sse_event("done", {"status": "ok"})

            # Persist assistant message
            chat_store.add_message(
                req.session_id, "assistant", answer,
                metadata={"trace": trace},
            )

        except Exception as err:
            logger.exception("Chat stream error")
            yield _sse_event("error", {"message": str(err)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Sessions ─────────────────────────────────────────────────────

@app.get("/api/sessions", response_model=list[SessionOut])
async def list_sessions():
    store = get_chat_store()
    sessions = store.list_sessions()
    return [
        SessionOut(
            session_id=s["session_id"],
            title=s.get("title", "New Chat"),
            message_count=store.count_messages(s["session_id"]),
        )
        for s in sessions
    ]


@app.post("/api/sessions", response_model=SessionOut)
async def create_session(req: SessionCreate):
    store = get_chat_store()
    sid = req.session_id or f"s_{int(time.time())}"
    store.create_session(sid)
    return SessionOut(session_id=sid, title="New Chat", message_count=0)


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    store = get_chat_store()
    store.delete_session(session_id)
    SessionMemory(session_id=session_id).clear()
    return {"status": "deleted", "session_id": session_id}


@app.get("/api/sessions/{session_id}/messages", response_model=list[MessageOut])
async def get_messages(session_id: str):
    store = get_chat_store()
    messages = store.get_messages(session_id)
    return [
        MessageOut(
            role=m["role"],
            content=m["content"],
            metadata=m.get("metadata", {}),
            timestamp=m.get("timestamp", ""),
        )
        for m in messages
    ]


# ── Documents ────────────────────────────────────────────────────

@app.get("/api/documents", response_model=list[DocumentOut])
async def list_documents():
    store = get_upload_store()
    docs = store.list_documents()
    return [
        DocumentOut(
            filename=d["filename"],
            pages=d.get("pages", "?"),
            chunks=d.get("chunks", "?"),
        )
        for d in docs
    ]


@app.post("/api/documents/upload")
async def upload_document(file: UploadFile):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    save_path = DATA_INPUT_DIR / file.filename
    content = await file.read()
    save_path.write_bytes(content)

    # Run parsing pipeline
    try:
        proc = subprocess.run(
            [sys.executable, "run_pipeline.py", str(save_path)],
            cwd=str(DATA_DIR),
            capture_output=True,
            text=True,
            timeout=600,
        )

        pdf_stem = save_path.stem
        output_md = DATA_OUTPUT_DIR / pdf_stem / f"{pdf_stem}.md"

        if proc.returncode == 0 and output_md.exists():
            store = get_upload_store()
            md_content = output_md.read_text(encoding="utf-8")
            n_chunks = store.upsert_document(
                filename=file.filename,
                input_path=str(save_path),
                output_path=str(output_md),
                output_dir=str(DATA_OUTPUT_DIR / pdf_stem),
                markdown_content=md_content,
            )
            return {"status": "ok", "filename": file.filename, "chunks": n_chunks}
        else:
            error_msg = (proc.stderr or proc.stdout or "Unknown error")[:500]
            raise HTTPException(500, f"Pipeline failed: {error_msg}")

    except subprocess.TimeoutExpired:
        raise HTTPException(500, "Pipeline timed out (10 min limit)")


@app.delete("/api/documents/{filename}")
async def delete_document(filename: str):
    store = get_upload_store()
    store.delete_document(filename)
    return {"status": "deleted", "filename": filename}


# ── Health ───────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "sustainagent"}
