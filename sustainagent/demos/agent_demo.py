#!/usr/bin/env python3
"""
Agent Demo — Interactive REPL using the compiled LangGraph StateGraph.

Usage:
    python -m sustainagent.demos.agent_demo

Commands:
    history  — show session history
    trace    — show last execution trace
    clear    — reset session
    quit     — exit
"""
from __future__ import annotations

import json
import sys

from sustainagent.memory.session import SessionMemory
from sustainagent.graph import build_graph

BANNER = """
+==============================================================+
|  SustainAgent — Autonomous Planning Mode                     |
|  LLM plans skills -> Validator constrains -> Executor runs   |
|  Type 'quit' to exit, 'trace' to see reasoning              |
+==============================================================+
"""


def _print_trace(trace: list[dict]) -> None:
    """Pretty-print the execution trace."""
    if not trace:
        print("  (no trace)")
        return
    for i, entry in enumerate(trace):
        node = entry.get("node", "?")
        decision = entry.get("decision", "?")
        ts = entry.get("timestamp", "")[:19]
        print(f"  [{i}] {node:25s} | {decision}")
        # Show extra details
        if entry.get("skills"):
            print(f"      skills: {entry['skills']}")
        if entry.get("reasons"):
            for r in entry["reasons"]:
                if r:
                    print(f"      reason: {r}")
        if entry.get("errors"):
            for e in entry["errors"]:
                print(f"      error: {e}")
        if entry.get("reason") and "reason" not in ("skills", "errors"):
            reason = entry["reason"]
            if reason and reason not in entry.get("reasons", []):
                print(f"      reason: {reason}")


_NODE_LABELS = {
    "context_buildup_node": "Context Build-up",
    "planner_node":         "Planner",
    "validator_node":       "Validator",
    "executor_loop_node":   "Executor",
    "evaluator_node":       "Evaluator",
    "memory_write_node":    "Memory Write",
}


def run_agent():
    session_id = "agent_demo"
    session = SessionMemory(session_id=session_id)
    graph = build_graph(session_memory=session)

    print(BANNER)

    last_trace: list[dict] = []

    while True:
        try:
            raw = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not raw:
            continue

        cmd = raw.lower()
        if cmd in ("quit", "exit", "q"):
            print("Bye!")
            break
        if cmd == "history":
            if not session.history:
                print("  (empty)")
            for turn in session.history:
                print(f"  Q: {turn['query']}")
                print(f"  A: {turn['response'][:120]}...")
                print()
            continue
        if cmd == "trace":
            _print_trace(last_trace)
            continue
        if cmd == "clear":
            session.clear()
            print("  Session cleared.")
            continue

        # Stream the graph node-by-node
        input_state = {
            "user_query": raw,
            "session_id": session_id,
            "max_loops": 3,
            "max_steps_per_plan": 5,
            "loop_count": 0,
            "step_results": [],
            "execution_trace": [],
            "execution_plan": [],
        }

        result = {}
        try:
            for event in graph.stream(input_state, stream_mode="updates"):
                for node_name, update in event.items():
                    label = _NODE_LABELS.get(node_name, node_name)

                    # Show node progress
                    if node_name == "planner_node":
                        plan = update.get("execution_plan") or []
                        skills = [s.get("skill", "?") for s in plan]
                        print(f"  [{label}] plan: {' -> '.join(skills) if skills else '(empty)'}")
                    elif node_name == "validator_node":
                        passed = update.get("validation_passed", False)
                        errors = update.get("validation_errors") or []
                        status = "pass" if passed else f"fail ({len(errors)} errors)"
                        print(f"  [{label}] {status}")
                    elif node_name == "executor_loop_node":
                        # MCP call logs are already printed by MCPClient
                        step_results = update.get("step_results") or []
                        for sr in step_results[len(result.get("step_results") or []):]:
                            icon = "ok" if sr.get("success") else "err"
                            print(f"  [{label}] {sr.get('skill', '?')} -> {icon}")
                    elif node_name == "evaluator_node":
                        ev = update.get("evaluation_result", "?")
                        reason = update.get("evaluation_reason", "")
                        print(f"  [{label}] {ev}" + (f" ({reason})" if reason else ""))
                    elif node_name == "context_buildup_node":
                        print(f"  [{label}] context loaded")
                    elif node_name == "memory_write_node":
                        print(f"  [{label}] session saved")

                    # Accumulate final state
                    result.update(update)

        except Exception as err:
            print(f"\n[ERROR] {err}\n")
            continue

        # Display final answer
        answer = result.get("final_answer", "(no answer)")
        print(f"\nAgent: {answer}\n")

        # Store trace for inspection
        last_trace = result.get("execution_trace") or []


if __name__ == "__main__":
    run_agent()
