"""
AppState — Shared state schema for the SustainAgent LangGraph pipeline.

Every node reads from and writes to this TypedDict. Fields are grouped by
responsibility (input, memory, routing, execution, evaluation, output).
"""
from typing import TypedDict, Literal, Optional, Dict, Any, List

RouteType = Literal[
    "kb_rag",
    "file_retrieval",
    "lca_pcr",
    "customer_growth",
    "skill_writer",
    "unknown",
    "clarify",
    "finalize",
]


class AppState(TypedDict, total=False):
    # Raw input
    user_query: str
    original_query: str
    session_id: str

    # Memory layer state
    enriched_query: str
    memory_context: Dict[str, Any]
    resolved_referents: Dict[str, Any]
    session_context: Dict[str, Any]
    memory_write_summary: Dict[str, Any]
    memory_session_state: Dict[str, Any]

    # Router layer state
    route: RouteType
    confidence: float
    intent_reason: str
    missing_fields: List[str]

    # Extracted execution parameters
    entities: Dict[str, Any]
    filters: Dict[str, Any]
    requested_output: str

    # File / KB related
    retrieved_docs: List[Dict[str, Any]]
    retrieved_files: List[Dict[str, Any]]

    # Calculation related
    calc_inputs: Dict[str, Any]
    calc_result: Dict[str, Any]

    # Customer growth related
    growth_inputs: Dict[str, Any]
    growth_result: Dict[str, Any]

    # Skill writer output
    new_skill_name: str
    new_skill_path: str

    # Control
    needs_clarification: bool
    error: Optional[str]

    # Planner
    execution_plan: List[Dict[str, Any]]
    current_step_index: int
    step_results: List[Dict[str, Any]]

    # Trace (explainability)
    execution_trace: List[Dict[str, Any]]

    # Loop control
    loop_count: int
    max_loops: int
    max_steps_per_plan: int

    # Evaluator
    evaluation_result: str
    evaluation_reason: str

    # Validator
    validation_passed: bool
    validation_errors: List[str]

    # Final output
    final_answer: str
