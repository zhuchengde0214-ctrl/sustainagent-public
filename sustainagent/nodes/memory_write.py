"""
Memory Write Node - Persist execution results to session memory.

Placed AFTER branch executors to:
1. Store final answer + intent + parameters in history
2. Update context vars (current product, boundary, etc.)
3. Compress history if it grows too large
"""
from typing import Any, Literal
from langgraph.types import Command
from sustainagent.memory.session import SessionMemory
from sustainagent.state import AppState


class MemoryWriter:
    """Write execution results back to session memory as flexible documents."""

    def write_result(
        self,
        session: SessionMemory,
        query: str,
        response: str,
        route: str,
        entities: dict[str, Any],
        execution_trace: list[dict] | None = None,
        execution_plan: list[dict] | None = None,
        evaluation_result: str = "",
    ) -> dict[str, Any]:
        """
        Persist a full execution cycle to memory.

        Writes:
          - turn document  (Q&A pair)
          - fact documents (current_product, current_boundary, ...)
          - entity documents (products/materials mentioned)
          - trace document (pipeline execution trace)
        """
        # 1. Conversation turn
        session.add_turn(query, response, {"intent": route, "entities": entities})

        # 2. Facts from entities
        for key in ("product", "boundary", "region"):
            if key in entities:
                session.add_fact(f"current_{key}", entities[key], source="entity_extraction")

        session.add_fact("last_intent", route, source="router")

        # 3. Entity documents
        if "product" in entities:
            session.add_entity(
                name=entities["product"],
                category="product",
                attributes={k: v for k, v in entities.items() if k != "product"},
            )

        # 4. Execution trace
        if execution_trace:
            session.add_trace(
                trace=execution_trace,
                plan=execution_plan or [],
                result=evaluation_result,
            )

        docs_written = 1  # turn
        docs_written += sum(1 for k in ("product", "boundary", "region") if k in entities)
        docs_written += 1  # last_intent fact
        docs_written += 1 if "product" in entities else 0  # entity
        docs_written += 1 if execution_trace else 0  # trace

        return {
            "stored": True,
            "turn_num": len(session.history),
            "docs_written": docs_written,
        }

    def get_session_summary(self, session: SessionMemory) -> dict[str, Any]:
        """Generate brief session state summary."""
        return {
            "session_id": session.session_id,
            "total_turns": len(session.history),
            "facts": session.get_facts(),
            "entity_count": len(session.get_entities()),
            "trace_count": len(session.get_traces()),
        }


def memory_write_node(
    state: AppState,
    session_memory: SessionMemory | None = None
) -> Command[Literal["END"]]:
    """
    Write execution result to session memory before finalizing.

    Reads from AppState: user_query, final_answer, route, entities, session_id.
    Writes to AppState:  memory_write_summary, memory_session_state.
    """
    query = state.get("original_query") or state["user_query"]
    response = state["final_answer"]
    route = state["route"]
    entities = state.get("entities", {})
    session_id = state.get("session_id", "default")

    session = session_memory or SessionMemory(session_id=session_id)

    writer = MemoryWriter()

    # Write full execution cycle to memory
    write_summary = writer.write_result(
        session,
        query=query,
        response=response,
        route=route,
        entities=entities,
        execution_trace=state.get("execution_trace"),
        execution_plan=state.get("execution_plan"),
        evaluation_result=state.get("evaluation_result", ""),
    )

    # Get updated session summary
    session_summary = writer.get_session_summary(session)

    return Command(
        update={
            "memory_write_summary": write_summary,
            "memory_session_state": session_summary,
        },
        goto="END"
    )
