"""Pydantic models for API request / response."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ── Chat ─────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    query: str
    session_id: str = "default"
    max_loops: int = 2
    max_steps_per_plan: int = 5


class TraceEntry(BaseModel):
    node: str = ""
    decision: str = ""
    reason: str = ""
    skills: list[str] = []
    reasons: list[str] = []
    errors: list[str] = []
    loop_count: int | None = None
    is_replan: bool = False
    forced_pass: bool = False
    force_reason: str = ""
    replan: bool = False
    timestamp: str = ""


class StepResult(BaseModel):
    skill: str = ""
    success: bool = False
    step_index: int = 0
    result: dict[str, Any] = {}


# SSE event types: "node", "answer", "done", "error"


# ── Sessions ─────────────────────────────────────────────────────

class SessionOut(BaseModel):
    session_id: str
    title: str = "New Chat"
    message_count: int = 0


class SessionCreate(BaseModel):
    session_id: str | None = None


class MessageOut(BaseModel):
    role: str
    content: str
    metadata: dict[str, Any] = {}
    timestamp: str = ""


# ── Documents ────────────────────────────────────────────────────

class DocumentOut(BaseModel):
    filename: str
    pages: str | int = "?"
    chunks: str | int = "?"
