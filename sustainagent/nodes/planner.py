"""
Planner Node — LLM-based autonomous skill planner.

Replaces the one-shot IntentClassifier router with an LLM that generates
a multi-step execution plan.  Falls back to IntentClassifier when the LLM
response cannot be parsed.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

import boto3
from langgraph.types import Command

from sustainagent.state import AppState
from sustainagent.skills.catalog import build_catalog

# ---------------------------------------------------------------------------
# Bedrock config
# ---------------------------------------------------------------------------
_MODEL_ID = "us.anthropic.claude-sonnet-4-6"
_MAX_TOKENS = 1024

_SYSTEM_PROMPT = """\
You are the planning engine for SustainAgent, a sustainability-focused AI assistant.

Given a user query and conversation context, decide which skill(s) to invoke and in what order.

AVAILABLE SKILLS:
{catalog}

RULES:
- Output a JSON array of steps: [{{"skill": "<name>", "params": {{}}, "reason": "..."}}]
- Each "skill" MUST be one of the skill names listed above (exact match).
- "params" should contain key-value pairs that the skill needs (refer to PARAMS above).
  For skills that accept full AppState, leave params as {{}}.
- "reason" explains WHY this skill is needed for the user's query.
- For simple queries, a single step is fine.
- For compound queries (e.g. "explain X then calculate Y"), use multiple steps in order.
- If the query is a greeting, chitchat, or cannot be answered by any skill, return an empty array: []
- Output ONLY the JSON array, no other text.
"""


def _call_bedrock(system: str, user: str) -> str:
    """Single-turn Bedrock Claude call."""
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": _MAX_TOKENS,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    response = client.invoke_model(
        modelId=_MODEL_ID,
        body=json.dumps(body),
        contentType="application/json",
    )
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


def _parse_plan(raw: str) -> list[dict[str, Any]] | None:
    """Try to parse the LLM response as a JSON list of plan steps."""
    # Try direct parse
    try:
        parsed = json.loads(raw.strip())
        if isinstance(parsed, list):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass

    # Try extracting [...] block via regex
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass

    return None


def _fallback_single_step(state: AppState) -> list[dict[str, Any]]:
    """
    Degraded path: use IntentClassifier to produce a single-step plan.
    Imported lazily to avoid circular imports.
    """
    from sustainagent.classifier.intent import IntentClassifier

    classifier = IntentClassifier()
    query = state.get("user_query", "")
    route, confidence, _, reason = classifier.classify(query)

    if route == "unknown" or confidence < 0.5:
        return []

    return [{"skill": route, "params": {}, "reason": f"fallback classifier: {reason}"}]


# ---------------------------------------------------------------------------
# Node function
# ---------------------------------------------------------------------------

def planner_node(
    state: AppState,
) -> Command[Literal["validator_node"]]:
    """
    Generate an execution plan by asking the LLM which skills to invoke.

    Reads:  user_query, memory_context, step_results (if re-planning),
            validation_errors (if re-planning)
    Writes: execution_plan, loop_count, current_step_index, execution_trace
    """
    query = state.get("user_query", "").strip()
    memory_ctx = state.get("memory_context") or {}
    recent_context = memory_ctx.get("recent_context", "")
    prev_results = state.get("step_results") or []
    prev_errors = state.get("validation_errors") or []
    loop_count = state.get("loop_count", 0)

    # Build the LLM prompt
    catalog = build_catalog()
    system = _SYSTEM_PROMPT.format(catalog=catalog)

    retrieved_docs = state.get("retrieved_docs") or []

    user_parts = [f'User query: "{query}"']
    if retrieved_docs:
        doc_snippets = []
        for rd in retrieved_docs[:5]:
            label = f"{rd.get('filename', '?')} p.{rd.get('page', '?')} (score {rd.get('score', 0):.2f})"
            doc_snippets.append(f"--- {label} ---\n{rd.get('content', '')[:1500]}")
        user_parts.append("Relevant document excerpts (from parsed PDFs):\n" + "\n\n".join(doc_snippets))
    if recent_context:
        user_parts.append(f"Conversation context:\n{recent_context}")
    if prev_results:
        user_parts.append(f"Previous execution results (re-planning):\n{json.dumps(prev_results, ensure_ascii=False, default=str)}")
    if prev_errors:
        user_parts.append(f"Validation errors to fix:\n" + "\n".join(f"- {e}" for e in prev_errors))

    user_msg = "\n\n".join(user_parts)

    # Call LLM
    try:
        raw_response = _call_bedrock(system, user_msg)
        plan = _parse_plan(raw_response)
    except Exception:
        plan = None

    # Fallback to IntentClassifier if LLM fails
    if plan is None:
        plan = _fallback_single_step(state)

    # Normalize plan entries
    normalized: list[dict[str, Any]] = []
    for step in plan:
        normalized.append({
            "skill": str(step.get("skill", "unknown")),
            "params": step.get("params") or {},
            "reason": str(step.get("reason", "")),
        })

    # Build trace entry
    trace_entry = {
        "node": "planner_node",
        "decision": f"plan with {len(normalized)} step(s)",
        "skills": [s["skill"] for s in normalized],
        "reasons": [s["reason"] for s in normalized],
        "loop_count": loop_count + 1,  # after increment
        "is_replan": loop_count > 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    trace = list(state.get("execution_trace") or [])
    trace.append(trace_entry)

    return Command(
        update={
            "execution_plan": normalized,
            "current_step_index": 0,
            "loop_count": loop_count + 1,
            "execution_trace": trace,
            "validation_errors": [],  # clear previous errors
        },
        goto="validator_node",
    )
