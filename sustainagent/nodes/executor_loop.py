"""
Executor Loop Node — Iterate through the execution plan and run each skill.

All skills are resolved from Markdown configs (SKILL_CONFIGS) loaded at
import time via the skills registry.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from langgraph.types import Command

from sustainagent.state import AppState
from sustainagent.skills.registry import SKILL_CONFIGS
from sustainagent.executors.skill import SkillExecutor


def _resolve_executor(skill_name: str):
    """Resolve a skill name to an executor instance. Returns None if not found."""
    if skill_name in SKILL_CONFIGS:
        return SkillExecutor(SKILL_CONFIGS[skill_name])
    return None


def _merge_params_into_state(state: AppState, params: dict[str, Any]) -> AppState:
    """
    Create a shallow copy of state with plan-step params overlaid.

    If the planner provided explicit param values (e.g. product="Makrolon"),
    inject them into the state so the executor can pick them up.
    """
    merged: dict[str, Any] = dict(state)

    # Map common param names into AppState fields
    entities = dict(merged.get("entities") or {})
    for key, val in params.items():
        if key in ("product", "boundary", "region"):
            entities[key] = val
        elif key == "query":
            merged["user_query"] = val
        elif key == "filters":
            merged["filters"] = val
        else:
            entities[key] = val
    merged["entities"] = entities

    return merged  # type: ignore[return-value]


def executor_loop_node(
    state: AppState,
) -> Command[Literal["evaluator_node"]]:
    """
    Execute every step in execution_plan sequentially.

    Reads:  execution_plan, user_query, entities, memory_context, ...
    Writes: step_results, final_answer, route, execution_trace
    """
    plan = state.get("execution_plan") or []
    step_results: list[dict[str, Any]] = list(state.get("step_results") or [])
    trace = list(state.get("execution_trace") or [])

    loop_count = state.get("loop_count", 0)

    # Handle empty plan (greeting / chitchat)
    if not plan:
        trace.append({
            "node": "executor_loop_node",
            "decision": "empty plan — no execution",
            "loop_count": loop_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        return Command(
            update={
                "step_results": step_results,
                "final_answer": "I'm not sure how to help with that. Please try rephrasing your question.",
                "route": "unknown",
                "execution_trace": trace,
            },
            goto="evaluator_node",
        )

    # Execute each step
    last_answer = ""
    all_updates: dict[str, Any] = {}

    for idx, step in enumerate(plan):
        skill_name = step.get("skill", "unknown")
        params = step.get("params") or {}

        executor = _resolve_executor(skill_name)
        if executor is None:
            result = {
                "final_answer": f"No executor found for skill '{skill_name}'.",
                "error": f"Unknown skill: {skill_name}",
            }
            success = False
        else:
            try:
                exec_state = _merge_params_into_state(state, params)
                result = executor.execute(exec_state)
                success = "error" not in result
            except Exception as err:
                result = {
                    "final_answer": f"Executor error ({skill_name}): {err}",
                    "error": str(err),
                }
                success = False

        step_results.append({
            "skill": skill_name,
            "result": result,
            "success": success,
            "step_index": idx,
        })

        trace.append({
            "node": "executor_loop_node",
            "decision": f"step {idx}: {skill_name} -> {'ok' if success else 'error'}",
            "reason": step.get("reason", ""),
            "loop_count": loop_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        # Accumulate state updates from executors
        all_updates.update(result)
        last_answer = result.get("final_answer", last_answer)

    # For multi-step plans, synthesize a combined answer
    if len(plan) > 1:
        answers = []
        for sr in step_results[-len(plan):]:
            ans = sr["result"].get("final_answer", "")
            if ans:
                answers.append(f"[{sr['skill']}] {ans}")
        if answers:
            last_answer = "\n\n".join(answers)

    # Set route to the first skill for memory_write_node compatibility
    primary_route = plan[0].get("skill", "unknown")

    # Merge all executor outputs + our fields
    all_updates.update({
        "step_results": step_results,
        "final_answer": last_answer,
        "route": primary_route,
        "execution_trace": trace,
    })

    return Command(
        update=all_updates,
        goto="evaluator_node",
    )
