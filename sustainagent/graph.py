"""
Graph Builder — Compile the LangGraph StateGraph for SustainAgent.

Topology:
  START -> context_buildup -> planner -> validator -+-[pass]-> executor_loop -> evaluator -+-[satisfied]-> memory_write -> END
                                ^                   +-[fail]-> planner (re-plan)           +-[needs_more]-> planner
"""
from __future__ import annotations

from langgraph.graph import StateGraph

from .state import AppState
from .memory.session import SessionMemory


def build_graph(session_memory: SessionMemory | None = None):
    """
    Build and compile the SustainAgent state graph.

    Parameters
    ----------
    session_memory:
        Shared SessionMemory instance injected into memory nodes.
        If None, each invocation creates a fresh session.

    Returns
    -------
    Compiled LangGraph that accepts ``{"user_query": str, "session_id": str, ...}``
    and returns the final AppState.
    """
    # Lazy imports to avoid circular dependencies
    from .nodes.context import context_buildup_node
    from .nodes.memory_write import memory_write_node
    from .nodes.planner import planner_node
    from .nodes.validator import validator_node
    from .nodes.executor_loop import executor_loop_node
    from .nodes.evaluator import evaluator_node

    # Wrap stateful nodes to inject session_memory via closure
    def _context_buildup(state: AppState):
        return context_buildup_node(state, session_memory)

    def _memory_write(state: AppState):
        return memory_write_node(state, session_memory)

    # Build the graph
    graph = StateGraph(AppState)

    graph.add_node("context_buildup_node", _context_buildup)
    graph.add_node("planner_node", planner_node)
    graph.add_node("validator_node", validator_node)
    graph.add_node("executor_loop_node", executor_loop_node)
    graph.add_node("evaluator_node", evaluator_node)
    graph.add_node("memory_write_node", _memory_write)

    graph.set_entry_point("context_buildup_node")

    # All routing is driven by Command(goto=...) inside each node,
    # so no explicit add_edge / add_conditional_edges needed.

    return graph.compile()
