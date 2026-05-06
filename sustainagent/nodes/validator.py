"""
Validator Node — Pure-Python constraint checks on the execution plan.

No LLM calls.  Enforces tool whitelist, max steps, duplicate prevention,
parameter validation, and empty-plan checks.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal

from langgraph.types import Command

from sustainagent.state import AppState
from sustainagent.skills.loader import load_skills
from sustainagent.skills.catalog import get_valid_skill_names

# Regex patterns for greetings / chitchat (should produce empty plans)
_GREETING_RE = re.compile(
    r"^(hi|hello|hey|good\s*(morning|afternoon|evening)|thanks?|bye|goodbye)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Constraint checks
# ---------------------------------------------------------------------------

def _check_whitelist(plan: list[dict], valid_names: set[str]) -> list[str]:
    errors = []
    for i, step in enumerate(plan):
        skill = step.get("skill", "")
        if skill not in valid_names:
            errors.append(
                f"Step {i}: skill '{skill}' is not in the allowed set. "
                f"Valid skills: {', '.join(sorted(valid_names))}"
            )
    return errors


def _check_max_steps(plan: list[dict], limit: int) -> list[str]:
    if len(plan) > limit:
        return [f"Plan has {len(plan)} steps but the limit is {limit}. Reduce the number of steps."]
    return []


def _check_consecutive_duplicates(plan: list[dict]) -> list[str]:
    errors = []
    for i in range(1, len(plan)):
        prev, cur = plan[i - 1], plan[i]
        if prev.get("skill") == cur.get("skill") and prev.get("params") == cur.get("params"):
            errors.append(
                f"Steps {i-1} and {i} are identical (skill='{cur['skill']}', same params). "
                f"Remove the duplicate or change the parameters."
            )
    return errors


def _check_params(plan: list[dict]) -> list[str]:
    """Warn (not block) if a skill's expected params are missing from the plan step."""
    skills = load_skills()
    errors = []
    for i, step in enumerate(plan):
        skill_name = step.get("skill", "")
        cfg = skills.get(skill_name)
        if cfg and cfg.param_map:
            provided = set((step.get("params") or {}).keys())
            expected = set(cfg.param_map.keys())
            # Only flag if the step provides some params but is missing important ones.
            # If params is empty {}, the executor will resolve from AppState directly.
            if provided and not provided.intersection(expected):
                errors.append(
                    f"Step {i} (skill='{skill_name}'): provided params {sorted(provided)} "
                    f"don't overlap with expected params {sorted(expected)}. "
                    f"Use the expected param names."
                )
    return errors


def _check_empty_plan(plan: list[dict], query: str) -> list[str]:
    if len(plan) == 0 and query:
        return [
            "Plan is empty. Use 'plain_chat' for general conversation, "
            "memory recall, greetings, or any query not covered by a specialised skill."
        ]
    return []


# ---------------------------------------------------------------------------
# Node function
# ---------------------------------------------------------------------------

def validator_node(
    state: AppState,
) -> Command[Literal["executor_loop_node", "planner_node"]]:
    """
    Validate the execution plan against constraints.

    Reads:  execution_plan, max_steps_per_plan, loop_count, max_loops, user_query
    Writes: validation_passed, validation_errors, execution_trace
    """
    plan = state.get("execution_plan") or []
    max_steps = state.get("max_steps_per_plan", 5)
    loop_count = state.get("loop_count", 0)
    max_loops = state.get("max_loops", 3)
    query = state.get("user_query", "")
    valid_names = get_valid_skill_names()

    # Collect all errors
    errors: list[str] = []
    errors.extend(_check_whitelist(plan, valid_names))
    errors.extend(_check_max_steps(plan, max_steps))
    errors.extend(_check_consecutive_duplicates(plan))
    errors.extend(_check_params(plan))
    errors.extend(_check_empty_plan(plan, query))
    
    # Loop guard: force-pass when retrying is pointless
    forced = False
    force_reason = ""
    prev_errors = state.get("validation_errors") or []

    if errors and loop_count >= max_loops:
        # Hard ceiling reached
        forced = True
        force_reason = f"max loops reached ({loop_count}/{max_loops})"
    elif errors and prev_errors and sorted(errors) == sorted(prev_errors):
        # Same errors as last round — planner couldn't fix them, no point retrying
        forced = True
        force_reason = "repeated identical errors, skipping further retries"

    if forced:
        errors = []  # clear to let it pass

    passed = len(errors) == 0

    # Trace
    trace_entry = {
        "node": "validator_node",
        "decision": "pass" if passed else "fail",
        "errors": errors,
        "forced_pass": forced,
        "force_reason": force_reason,
        "loop_count": loop_count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    trace = list(state.get("execution_trace") or [])
    trace.append(trace_entry)

    next_node: str = "executor_loop_node" if passed else "planner_node"

    return Command(
        update={
            "validation_passed": passed,
            "validation_errors": errors,
            "execution_trace": trace,
        },
        goto=next_node,
    )
