"""Aggregate — 把 judged.json 聚合成 metrics.csv + report.md。

用法：
    python -m evals.aggregate evals/results/<ts>/judged.json
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def _pass_turn(turn: dict) -> bool:
    """一条 turn 是否通过：所有规则项 pass 且 LLM 平均分 >= 3.5."""
    if "error" in turn:
        return False
    rc = turn.get("rule_checks") or {}
    if not rc.get("route_ok", False):
        return False
    mi = rc.get("must_include") or {}
    if mi.get("total", 0) and mi.get("hits", 0) < mi.get("total", 0):
        return False
    if rc.get("must_not_include_violations"):
        return False
    if not rc.get("referent_ok", True):
        return False
    if not rc.get("empty_plan_ok", True):
        return False
    if not rc.get("replan_ok", True):
        return False
    if not rc.get("within_loop_budget", True):
        return False
    # latency 暂不 block，只报告
    scores = turn.get("llm_scores") or {}
    if not scores or scores.get("error"):
        return False
    avg = (scores.get("accuracy", 0) + scores.get("completeness", 0) + scores.get("format", 0)) / 3
    return avg >= 3.5


def _avg(xs):
    return round(statistics.mean(xs), 2) if xs else 0.0


def _pct(num, denom):
    if not denom:
        return "0.0%"
    return f"{100 * num / denom:.1f}%"


def aggregate(judged_path: Path) -> tuple[Path, Path]:
    results = json.loads(judged_path.read_text(encoding="utf-8"))

    # Flatten turns
    rows: list[dict] = []
    for case in results:
        cat = case.get("category", "unknown")
        for turn in case.get("turns") or []:
            rc = turn.get("rule_checks") or {}
            scores = turn.get("llm_scores") or {}
            avg_score = (
                (scores.get("accuracy", 0) + scores.get("completeness", 0) + scores.get("format", 0)) / 3
                if scores and not scores.get("error")
                else 0.0
            )
            rows.append({
                "case_id": case["id"],
                "category": cat,
                "turn_index": turn.get("turn_index", 0),
                "query": turn.get("query", "")[:60],
                "expected_skills": ",".join(turn.get("expected_skills") or []),
                "actual_skills": ",".join(turn.get("actual_skills") or []),
                "route_ok": rc.get("route_ok", False),
                "must_include_hit_rate": (
                    f"{(rc.get('must_include') or {}).get('hits', 0)}/{(rc.get('must_include') or {}).get('total', 0)}"
                ),
                "must_not_include_violations": len(rc.get("must_not_include_violations") or []),
                "referent_ok": rc.get("referent_ok", True),
                "loop_count": turn.get("loop_count", 0),
                "replan": turn.get("replan", False),
                "within_loop_budget": rc.get("within_loop_budget", True),
                "latency_ms": turn.get("latency_ms", 0),
                "within_latency_budget": rc.get("within_latency_budget", True),
                "accuracy": scores.get("accuracy", 0),
                "completeness": scores.get("completeness", 0),
                "format": scores.get("format", 0),
                "avg_score": round(avg_score, 2),
                "pass": _pass_turn(turn),
                "reasoning": (scores.get("reasoning", "") or "")[:120],
            })

    # Write CSV
    csv_path = judged_path.parent / "metrics.csv"
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    # Build markdown report
    report_lines: list[str] = []
    total = len(rows)
    passed = sum(1 for r in rows if r["pass"])
    report_lines.append(f"# Baseline Eval Report\n")
    report_lines.append(f"- Total turns: **{total}**")
    report_lines.append(f"- Passed: **{passed}**  (pass rate: **{_pct(passed, total)}**)")
    report_lines.append("")

    # Per category
    report_lines.append("## Per category\n")
    report_lines.append("| Category | N | Pass | Pass Rate | Avg Score | Route Acc | Avg Latency (ms) | Replan Rate |")
    report_lines.append("|---|---|---|---|---|---|---|---|")
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_cat[r["category"]].append(r)
    for cat, rs in sorted(by_cat.items()):
        n = len(rs)
        p = sum(1 for r in rs if r["pass"])
        route = sum(1 for r in rs if r["route_ok"])
        replan = sum(1 for r in rs if r["replan"])
        lat = [r["latency_ms"] for r in rs if r["latency_ms"]]
        sc = [r["avg_score"] for r in rs if r["avg_score"]]
        report_lines.append(
            f"| {cat} | {n} | {p} | {_pct(p, n)} | {_avg(sc)} | {_pct(route, n)} | {_avg(lat)} | {_pct(replan, n)} |"
        )

    # Latency distribution
    lats = sorted([r["latency_ms"] for r in rows if r["latency_ms"]])
    if lats:
        report_lines.append("\n## Latency distribution (ms)\n")
        n = len(lats)
        p50 = lats[n // 2]
        p95 = lats[min(n - 1, int(n * 0.95))]
        p99 = lats[min(n - 1, int(n * 0.99))]
        report_lines.append(f"- p50: **{p50}**")
        report_lines.append(f"- p95: **{p95}**")
        report_lines.append(f"- p99: **{p99}**")
        report_lines.append(f"- max: **{max(lats)}**")

    # Failure modes
    failures = [r for r in rows if not r["pass"]]
    if failures:
        report_lines.append(f"\n## Failures ({len(failures)})\n")
        # 归因
        fail_reasons: dict[str, int] = defaultdict(int)
        for r in failures:
            if not r["route_ok"]:
                fail_reasons["route wrong"] += 1
            if "/" in r["must_include_hit_rate"]:
                h, t = r["must_include_hit_rate"].split("/")
                if t != "0" and h != t:
                    fail_reasons["missing must_include"] += 1
            if r["must_not_include_violations"]:
                fail_reasons["must_not_include violated"] += 1
            if not r["referent_ok"]:
                fail_reasons["referent resolution failed"] += 1
            if not r["within_loop_budget"]:
                fail_reasons["over loop budget"] += 1
            if r["avg_score"] and r["avg_score"] < 3.5:
                fail_reasons["low LLM score (<3.5)"] += 1
            if r["avg_score"] == 0:
                fail_reasons["judge error / no score"] += 1
        report_lines.append("### Failure mode counts\n")
        for k, v in sorted(fail_reasons.items(), key=lambda x: -x[1]):
            report_lines.append(f"- {k}: {v}")

        report_lines.append("\n### Failed turns detail\n")
        report_lines.append("| Case | Turn | Category | Query | Route? | Score | Issue |")
        report_lines.append("|---|---|---|---|---|---|---|")
        for r in failures[:30]:
            issue = r["reasoning"][:60] if r["reasoning"] else ""
            if not r["route_ok"]:
                issue = f"expected={r['expected_skills']}, got={r['actual_skills']}"
            report_lines.append(
                f"| {r['case_id']} | {r['turn_index']} | {r['category']} | {r['query']} | "
                f"{'Y' if r['route_ok'] else 'N'} | {r['avg_score']} | {issue} |"
            )

    report_path = judged_path.parent / "report.md"
    report_path.write_text("\n".join(report_lines), encoding="utf-8")

    return csv_path, report_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("judged_path", help="path to judged.json")
    args = parser.parse_args()

    judged_path = Path(args.judged_path)
    if not judged_path.exists():
        print(f"Not found: {judged_path}", file=sys.stderr)
        sys.exit(1)

    csv_path, report_path = aggregate(judged_path)
    print(f"Wrote {csv_path}")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
