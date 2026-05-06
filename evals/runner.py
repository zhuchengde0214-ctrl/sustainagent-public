"""Eval runner — 跑 eval cases，收集 agent 执行结果。

用法：
    python -m evals.runner                          # 跑所有 cases
    python -m evals.runner --category kb_rag        # 只跑某一类
    python -m evals.runner --id kb_rag_001          # 只跑某一条
    python -m evals.runner --dry-run                # 只打印不跑

输出：
    evals/results/<timestamp>/raw.json              # 每 case 的原始执行结果
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sustainagent.graph import build_graph
from sustainagent.memory.session import SessionMemory

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("evals.runner")

_CASES_DIR = Path(__file__).parent / "cases"
_RESULTS_DIR = Path(__file__).parent / "results"


# ── Case loading ────────────────────────────────────────────────

@dataclass
class TurnSpec:
    query: str
    expected_skills: list[str] = field(default_factory=list)
    must_include: list[str] = field(default_factory=list)
    must_not_include: list[str] = field(default_factory=list)
    must_resolve_referent: str = ""
    judge_criteria: list[str] = field(default_factory=list)
    expect_empty_plan: bool = False
    expect_replan: bool = False


@dataclass
class CaseSpec:
    id: str
    category: str
    session_id: str
    description: str = ""
    turns: list[TurnSpec] = field(default_factory=list)
    max_loop_count: int = 3
    max_latency_ms: int = 30000


def _as_turn(d: dict) -> TurnSpec:
    return TurnSpec(
        query=d.get("query", ""),
        expected_skills=list(d.get("expected_skills") or []),
        must_include=list(d.get("must_include") or []),
        must_not_include=list(d.get("must_not_include") or []),
        must_resolve_referent=d.get("must_resolve_referent", "") or "",
        judge_criteria=list(d.get("judge_criteria") or []),
        expect_empty_plan=bool(d.get("expect_empty_plan", False)),
        expect_replan=bool(d.get("expect_replan", False)),
    )


def _load_case(d: dict) -> CaseSpec:
    """把 YAML dict 转成 CaseSpec。支持单轮（有 query）和多轮（有 turns）。"""
    case_id = d["id"]
    category = d["category"]
    session_id = d.get("session_id") or f"eval_{case_id}_{uuid.uuid4().hex[:6]}"
    description = d.get("description", "")
    max_loop_count = d.get("max_loop_count", 3)
    max_latency_ms = d.get("max_latency_ms", 30000)

    if "turns" in d:
        turns = [_as_turn(t) for t in d["turns"]]
    else:
        turns = [_as_turn(d)]

    return CaseSpec(
        id=case_id, category=category, session_id=session_id,
        description=description, turns=turns,
        max_loop_count=max_loop_count, max_latency_ms=max_latency_ms,
    )


def load_all_cases(cases_dir: Path = _CASES_DIR) -> list[CaseSpec]:
    cases: list[CaseSpec] = []
    for yml in sorted(cases_dir.glob("*.yaml")):
        with yml.open(encoding="utf-8") as f:
            raw = yaml.safe_load(f) or []
        if not isinstance(raw, list):
            logger.warning("File %s does not contain a YAML list, skipping.", yml)
            continue
        for item in raw:
            try:
                cases.append(_load_case(item))
            except Exception as e:
                logger.error("Failed to load case in %s: %s", yml, e)
    return cases


# ── Graph execution ─────────────────────────────────────────────

def _run_turn(
    graph, session_memory: SessionMemory,
    query: str, max_loops: int, max_steps: int,
) -> dict:
    """跑单轮 agent 图，返回完整 state + 延迟."""
    input_state = {
        "user_query": query,
        "session_id": session_memory.session_id,
        "max_loops": max_loops,
        "max_steps_per_plan": max_steps,
        "loop_count": 0,
        "step_results": [],
        "execution_trace": [],
        "execution_plan": [],
    }
    t0 = time.time()
    final_state = graph.invoke(input_state)
    latency_ms = int((time.time() - t0) * 1000)
    return {"final_state": final_state, "latency_ms": latency_ms}


# ── Metric extraction ───────────────────────────────────────────

def _extract_actual_skills(final_state: dict) -> list[str]:
    """从 execution_plan 里取最后一轮（replan 后的）skill 序列."""
    plan = final_state.get("execution_plan") or []
    return [s.get("skill", "") for s in plan]


def _extract_replan(execution_trace: list[dict]) -> bool:
    """trace 里是否出现过 replan."""
    for t in execution_trace:
        if t.get("node") == "planner_node" and t.get("is_replan"):
            return True
        if t.get("node") == "evaluator_node" and t.get("replan"):
            return True
    return False


def _extract_enriched_query(final_state: dict) -> str:
    return final_state.get("enriched_query") or final_state.get("user_query") or ""


def _check_must_include(answer: str, must_include: list[str]) -> dict:
    """大小写不敏感子串匹配."""
    if not must_include:
        return {"hits": 0, "total": 0, "missing": []}
    answer_lower = answer.lower()
    missing = [s for s in must_include if s.lower() not in answer_lower]
    return {
        "hits": len(must_include) - len(missing),
        "total": len(must_include),
        "missing": missing,
    }


def _check_must_not_include(answer: str, must_not_include: list[str]) -> list[str]:
    if not must_not_include:
        return []
    answer_lower = answer.lower()
    return [s for s in must_not_include if s.lower() in answer_lower]


def _skills_match(expected: list[str], actual: list[str]) -> bool:
    """expected 是 skill 名列表或列表中某一个出现即可的列表.

    目前简单实现：actual 完全等于 expected（考虑顺序）或 actual 等于
    expected 的子集且顺序一致时算匹配。
    如果 expected 里只有一个元素，actual 长度可以 >= 1 且包含该元素。
    """
    if not expected:
        return True
    if actual == expected:
        return True
    # 单 skill 期望：actual 第一步匹配即可
    if len(expected) == 1 and actual and actual[0] == expected[0]:
        return True
    # 多 skill 期望：actual 前 N 步匹配即可
    if len(actual) >= len(expected) and actual[: len(expected)] == expected:
        return True
    return False


def _any_skill_match(expected_any: list[str], actual: list[str]) -> bool:
    """expected_skills 里任意一个被选中即算对（用于 plain_chat / lca_pcr 二选一的 case）."""
    if not actual:
        return False
    return actual[0] in expected_any


# ── Per-case runner ─────────────────────────────────────────────

def run_case(case: CaseSpec, max_loops: int = 2, max_steps: int = 5) -> dict:
    """跑一条 case（单轮或多轮），返回每轮的结果."""
    session_memory = SessionMemory(session_id=case.session_id)
    # 清除之前跑 eval 可能残留的记忆
    session_memory.clear()
    # 重新创建以确保干净
    session_memory = SessionMemory(session_id=case.session_id)

    graph = build_graph(session_memory=session_memory)
    turn_results: list[dict] = []

    for i, turn in enumerate(case.turns):
        logger.info("  Turn %d/%d: %s", i + 1, len(case.turns), turn.query[:80])
        try:
            exec_result = _run_turn(graph, session_memory, turn.query, max_loops, max_steps)
        except Exception as e:
            logger.exception("  Turn %d failed", i + 1)
            turn_results.append({
                "turn_index": i,
                "query": turn.query,
                "error": str(e),
            })
            break

        final_state = exec_result["final_state"]
        latency_ms = exec_result["latency_ms"]

        actual_skills = _extract_actual_skills(final_state)
        final_answer = final_state.get("final_answer") or ""
        enriched_query = _extract_enriched_query(final_state)
        trace = final_state.get("execution_trace") or []
        replan = _extract_replan(trace)
        loop_count = final_state.get("loop_count", 0)

        # 路由判断：expected_skills 长度 == 1 时用 any_skill_match（兼容 [plain_chat, lca_pcr] 这种任选）
        if len(turn.expected_skills) >= 2 and turn.expected_skills[0] != turn.expected_skills[1]:
            # 看起来像"任一"的期望？这里简单处理：如果 case 文件里写了多个完全不同的 skill
            # 且它们都不是组合 plan 的典型（比如 [plain_chat, lca_pcr]），当作任一匹配
            # 否则当作顺序匹配
            # 我们在 case 文件里用了 [plain_chat, lca_pcr] 表示二选一
            # 这里简单判断：如果 len >= 2 且长度不等于 actual 长度，用 any
            if len(actual_skills) != len(turn.expected_skills):
                route_ok = _any_skill_match(turn.expected_skills, actual_skills)
            else:
                route_ok = _skills_match(turn.expected_skills, actual_skills)
        else:
            route_ok = _skills_match(turn.expected_skills, actual_skills) if turn.expected_skills else True

        must_include_result = _check_must_include(final_answer, turn.must_include)
        must_not_include_violations = _check_must_not_include(final_answer, turn.must_not_include)

        referent_ok = True
        if turn.must_resolve_referent:
            referent_ok = turn.must_resolve_referent.lower() in enriched_query.lower()

        empty_plan_ok = True
        if turn.expect_empty_plan:
            empty_plan_ok = len(actual_skills) == 0
        else:
            # 非 greeting 下应该有 plan 或走 plain_chat
            pass

        replan_ok = True
        if turn.expect_replan is not None:
            replan_ok = (replan == turn.expect_replan)

        within_loop = loop_count <= case.max_loop_count
        within_latency = latency_ms <= case.max_latency_ms

        # 收集本 turn 的 trace 里 planner 产出的最后一个 plan 作为实际 plan
        actual_plan = final_state.get("execution_plan") or []

        turn_results.append({
            "turn_index": i,
            "query": turn.query,
            "enriched_query": enriched_query,
            "expected_skills": turn.expected_skills,
            "actual_skills": actual_skills,
            "actual_plan": actual_plan,
            "final_answer": final_answer,
            "loop_count": loop_count,
            "latency_ms": latency_ms,
            "replan": replan,
            "rule_checks": {
                "route_ok": route_ok,
                "must_include": must_include_result,
                "must_not_include_violations": must_not_include_violations,
                "referent_ok": referent_ok,
                "empty_plan_ok": empty_plan_ok,
                "replan_ok": replan_ok,
                "within_loop_budget": within_loop,
                "within_latency_budget": within_latency,
            },
            "judge_criteria": turn.judge_criteria,
            "trace_summary": [
                {"node": t.get("node"), "decision": t.get("decision", "")[:100]}
                for t in trace
            ],
        })

    return {
        "id": case.id,
        "category": case.category,
        "description": case.description,
        "turns": turn_results,
    }


# ── Entry ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", help="only run cases in this category")
    parser.add_argument("--id", help="only run the case with this id")
    parser.add_argument("--dry-run", action="store_true", help="just list cases, do not run")
    parser.add_argument("--max-loops", type=int, default=2)
    parser.add_argument("--max-steps", type=int, default=5)
    parser.add_argument("--output-dir", help="override output directory (default: evals/results/<timestamp>)")
    args = parser.parse_args()

    cases = load_all_cases()
    if args.category:
        cases = [c for c in cases if c.category == args.category]
    if args.id:
        cases = [c for c in cases if c.id == args.id]

    if args.dry_run:
        print(f"Would run {len(cases)} cases:")
        for c in cases:
            print(f"  - [{c.category}] {c.id}: {c.description}")
        return

    if not cases:
        print("No cases match the filter.")
        return

    # Output dir
    if args.output_dir:
        out_dir = Path(args.output_dir)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = _RESULTS_DIR / ts
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output dir: {out_dir}")

    results: list[dict] = []
    for i, c in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {c.id}  ({c.category})")
        try:
            r = run_case(c, max_loops=args.max_loops, max_steps=args.max_steps)
        except Exception as e:
            logger.exception("Case %s failed", c.id)
            r = {"id": c.id, "category": c.category, "error": str(e)}
        results.append(r)

    # Write raw results
    raw_path = out_dir / "raw.json"
    raw_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"\nWrote raw results to {raw_path}")
    print(f"Ran {len(results)} cases.")


if __name__ == "__main__":
    main()
