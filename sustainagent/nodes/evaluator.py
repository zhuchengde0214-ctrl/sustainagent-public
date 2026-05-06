"""
Evaluator Node — Decide whether execution results satisfy the user query.

Fast path: single-step plan with no errors -> "satisfied" (no LLM call).
LLM path:  multi-step plans or error cases -> Bedrock Claude evaluation.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Literal

import boto3
from langgraph.types import Command

from sustainagent.state import AppState

_MODEL_ID = "us.anthropic.claude-sonnet-4-6"
_MAX_TOKENS = 256

_EVAL_SYSTEM = """\
You are a quality evaluator. Given the user's original query and the execution \
results from one or more skills, determine if the query has been fully answered.

Respond with ONLY a JSON object (no other text):
{"result": "satisfied" | "needs_more", "reason": "..."}

"satisfied" = the results fully address the user's query.
"needs_more" = important aspects of the query remain unanswered.
"""


def _call_bedrock(system: str, user: str) -> str:
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": _MAX_TOKENS,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    resp = client.invoke_model(
        modelId=_MODEL_ID,
        body=json.dumps(body),
        contentType="application/json",
    )
    result = json.loads(resp["body"].read())
    return result["content"][0]["text"]


def _parse_eval(raw: str) -> dict[str, str] | None:
    try:
        parsed = json.loads(raw.strip())
        if isinstance(parsed, dict) and "result" in parsed:
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict) and "result" in parsed:
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
    return None


def evaluator_node(
    state: AppState,
) -> Command[Literal["memory_write_node", "planner_node"]]:
    """
    Evaluate whether the execution results satisfy the original query.

    Reads:  execution_plan, step_results, user_query, loop_count, max_loops
    Writes: evaluation_result, evaluation_reason, execution_trace
    """
    plan = state.get("execution_plan") or []
    step_results = state.get("step_results") or []
    query = state.get("user_query", "")
    loop_count = state.get("loop_count", 0)
    max_loops = state.get("max_loops", 3)
    trace = list(state.get("execution_trace") or [])

    # Fast path: skip LLM evaluation when the answer is obvious
    has_errors = any(not sr.get("success", True) for sr in step_results[-len(plan):]) if plan else False

    fast_path_reason: str | None = None
    if not plan:
        fast_path_reason = "empty plan"
    elif loop_count >= max_loops:
        fast_path_reason = "max loops reached"
    elif not has_errors:
        # First-loop success — single OR multi-step, all succeeded -> no need for LLM
        fast_path_reason = (
            "single-step success" if len(plan) == 1
            else f"all {len(plan)} steps succeeded"
        )

    if fast_path_reason is not None:
        trace.append({
            "node": "evaluator_node",
            "decision": "satisfied (fast path)",
            "reason": fast_path_reason,
            "loop_count": loop_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        return Command(
            update={
                "evaluation_result": "satisfied",
                "evaluation_reason": fast_path_reason,
                "execution_trace": trace,
            },
            goto="memory_write_node",
        )

    # LLM evaluation for multi-step plans or error cases
    recent_results = step_results[-len(plan):]
    results_text = json.dumps(recent_results, ensure_ascii=False, default=str)
    user_msg = (
        f'Original query: "{query}"\n\n'
        f"Execution plan: {json.dumps(plan, ensure_ascii=False)}\n\n"
        f"Step results:\n{results_text}"
    )

    eval_result = "satisfied"
    eval_reason = "LLM evaluation defaulted to satisfied"

    try:
        raw = _call_bedrock(_EVAL_SYSTEM, user_msg)
        parsed = _parse_eval(raw)
        if parsed:
            eval_result = parsed.get("result", "satisfied")
            eval_reason = parsed.get("reason", "")
    except Exception as err:
        eval_reason = f"Evaluation LLM error: {err}; defaulting to satisfied"

    replan = eval_result == "needs_more" and loop_count < max_loops
    trace.append({
        "node": "evaluator_node",
        "decision": eval_result,
        "reason": eval_reason,
        "loop_count": loop_count,
        "replan": replan,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    next_node = "planner_node" if replan else "memory_write_node"

    return Command(
        update={
            "evaluation_result": eval_result,
            "evaluation_reason": eval_reason,
            "execution_trace": trace,
        },
        goto=next_node,
    )
