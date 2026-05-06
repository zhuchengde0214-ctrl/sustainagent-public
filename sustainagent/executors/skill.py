"""
Skill Executor — Generic executor driven by SkillConfig from .md files.

Dispatch modes: mcp_tool (HTTP via MCPClient) or py_call (direct Python import).
"""
import importlib
from typing import Any

from sustainagent.mcp.client import MCPClient
from sustainagent.skills.loader import SkillConfig
from sustainagent.state import AppState
from .base import BaseExecutor


def _import_callable(dotted_path: str):
    module_path, _, attr = dotted_path.rpartition(".")
    if not module_path:
        raise ImportError(f"py_call must be a dotted path with at least one '.': {dotted_path!r}")
    module = importlib.import_module(module_path)
    return getattr(module, attr)


def _resolve(state: dict, dotted_path: str) -> Any:
    value: Any = state
    for part in dotted_path.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    return value


class SkillExecutor(BaseExecutor):
    """Generic executor for skills declared in Markdown front-matter."""

    def __init__(self, config: SkillConfig):
        super().__init__()
        self.config = config

    def execute(self, state: AppState) -> dict[str, Any]:
        mode = self.config.dispatch_mode()
        if mode == "py_call":
            return self._execute_py_call(state)
        elif mode == "mcp_tool":
            return self._execute_mcp(state)
        else:
            return {"final_answer": f"[{self.config.name}] skill has neither mcp_tool nor py_call set.",
                    "error": "misconfigured skill"}

    def _execute_py_call(self, state: AppState) -> dict[str, Any]:
        cfg = self.config
        try:
            obj = _import_callable(cfg.py_call)
        except (ImportError, AttributeError) as err:
            if cfg.fallback_llm:
                return self._llm_fallback(state, original_err=err)
            return {"final_answer": f"[{cfg.name}] py_call import failed: {err}", "error": str(err)}

        try:
            if isinstance(obj, type) and issubclass(obj, BaseExecutor):
                return obj().execute(state)
            params = {param: _resolve(state, state_path) for param, state_path in cfg.param_map.items()}
            raw_result = obj(**params)
            result = raw_result if isinstance(raw_result, dict) else {"answer": str(raw_result)}
            return self._apply_result_map(result)
        except Exception as err:
            if cfg.fallback_llm:
                return self._llm_fallback(state, original_err=err)
            return {"final_answer": f"[{cfg.name}] py_call execution failed: {err}", "error": str(err)}

    def _execute_mcp(self, state: AppState) -> dict[str, Any]:
        cfg = self.config
        params = {mcp_param: _resolve(state, state_path) for mcp_param, state_path in cfg.param_map.items()}
        try:
            mcp_result = MCPClient().call_tool(cfg.mcp_tool, params)
        except Exception as err:
            if cfg.fallback_llm:
                return self._llm_fallback(state, original_err=err)
            return {"final_answer": f"[{cfg.name}] MCP tool '{cfg.mcp_tool}' failed: {err}", "error": str(err)}
        return self._apply_result_map(mcp_result)

    def _apply_result_map(self, raw: dict[str, Any]) -> dict[str, Any]:
        update: dict[str, Any] = {}
        for appstate_field, result_key in self.config.result_map.items():
            if result_key == "__self__":
                update[appstate_field] = raw
            elif result_key in raw:
                update[appstate_field] = raw[result_key]
        if "final_answer" not in update:
            update["final_answer"] = raw.get("answer", str(raw))
        return update

    def _llm_fallback(self, state: AppState, *, original_err: Exception) -> dict[str, Any]:
        query = state.get("user_query", "")
        memory_context = state.get("memory_context") or {}
        recent_context = memory_context.get("recent_context", "")
        retrieved_docs = state.get("retrieved_docs") or []
        system = self.config.system_prompt or "You are a helpful assistant. Answer the user's question accurately."
        parts: list[str] = []
        if recent_context:
            parts.append(f"Conversation context:\n{recent_context}")
        if retrieved_docs:
            snippets = [
                f"--- {rd.get('filename', '?')} p.{rd.get('page', '?')} (score {rd.get('score', 0):.2f}) ---\n{rd.get('content', '')[:1500]}"
                for rd in retrieved_docs[:5]
            ]
            parts.append("Relevant document excerpts:\n" + "\n\n".join(snippets))
        parts.append(f"Question: {query}")
        user = "\n\n".join(parts)
        try:
            chunks: list[str] = []
            for token in self._llm_chat_stream(system, user):
                print(token, end="", flush=True)
                chunks.append(token)
            print()
            answer = "".join(chunks)
        except Exception as llm_err:
            answer = (f"[{self.config.name}] Both MCP and LLM fallback failed.\n"
                      f"MCP error: {original_err}\nLLM error: {llm_err}")
        return {"final_answer": answer}
