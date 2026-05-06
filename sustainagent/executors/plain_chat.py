"""
Plain Chat Executor — General-purpose conversational AI with memory context.
"""
from __future__ import annotations

import json

import boto3

from .base import BaseExecutor
from sustainagent.state import AppState

_MODEL_ID = "us.anthropic.claude-sonnet-4-6"
_MAX_TOKENS = 1024

_SYSTEM_PROMPT = """\
You are SustainAgent, a helpful AI assistant specialised in sustainability.
You have access to the conversation history retrieved from this session.

Use the provided memory context to answer naturally. If the user asks what
you discussed before, summarise accurately from the history. If there is no
relevant history, say so honestly — do not make things up.

Respond in the same language the user uses.
"""


def _format_memory_context(memory_context: dict) -> str:
    parts: list[str] = []
    recent = memory_context.get("recent_context", "")
    if recent:
        parts.append(f"=== Recent conversation (last 3 turns) ===\n{recent}")
    retrieved = memory_context.get("retrieved_turns", [])
    if retrieved:
        snippets = [f"  Q: {t.get('query', '')}\n  A: {t.get('response', '')}" for t in retrieved]
        parts.append("=== Relevant turns from this session ===\n" + "\n\n".join(snippets))
    cross = memory_context.get("cross_session_turns", [])
    if cross:
        snippets = [
            f"  [session {t.get('session_id', '?')}] Q: {t.get('query', '')}\n  A: {t.get('response', '')}"
            for t in cross
        ]
        parts.append("=== Relevant turns from previous sessions ===\n" + "\n\n".join(snippets))
    facts = memory_context.get("facts", {})
    if facts:
        parts.append(f"=== Known facts ===\n" + "\n".join(f"  {k}: {v}" for k, v in facts.items()))
    entities = memory_context.get("entities", [])
    if entities:
        entity_lines = "\n".join(
            f"  {e.get('name', '?')} ({e.get('category', '?')}): "
            f"{json.dumps(e.get('attributes', {}), ensure_ascii=False)}"
            for e in entities
        )
        parts.append(f"=== Known entities ===\n{entity_lines}")
    return "\n\n".join(parts)


class PlainChatExecutor(BaseExecutor):

    def execute(self, state: AppState) -> dict:
        query = state.get("user_query", "").strip()
        memory_context = state.get("memory_context") or {}
        retrieved_docs = state.get("retrieved_docs") or []
        memory_block = _format_memory_context(memory_context)
        parts: list[str] = []
        if memory_block:
            parts.append(memory_block)
        if retrieved_docs:
            snippets = [
                f"--- {rd.get('filename', '?')} p.{rd.get('page', '?')} (score {rd.get('score', 0):.2f}) ---\n{rd.get('content', '')[:1500]}"
                for rd in retrieved_docs[:5]
            ]
            parts.append("=== Relevant document excerpts ===\n" + "\n\n".join(snippets))
        parts.append(f"=== Current question ===\n{query}")
        user_msg = "\n\n".join(parts)
        try:
            client = boto3.client("bedrock-runtime", region_name="us-east-1")
            body = {
                "anthropic_version": "bedrock-2023-05-31", "max_tokens": _MAX_TOKENS,
                "system": _SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_msg}],
            }
            response = client.invoke_model(
                modelId=_MODEL_ID, body=json.dumps(body), contentType="application/json",
            )
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"]
        except Exception as err:
            answer = f"I encountered an error while processing your request: {err}"
        return {"final_answer": answer}
